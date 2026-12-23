#!/usr/bin/env python3
"""Pause pendant les jeux, de bout en bout : faux Steam, faux jeu, vraie Ava, vrai Ollama éteint puis rallumé.

Le vrai Steam n'est jamais touché : le guetteur reçoit une fausse clé (HKCU\\Software\\AvaTest\\Steam), un autre nom (journal,
état) et un « jeu » qui est une copie de ping.exe rangée comme un jeu Steam. Aucun banc : quelques questions très courtes.
Pendant l'essai (environ 4 minutes), Ava est en pause par moments. Refuse de démarrer si un vrai jeu est ouvert ou si un
modèle est chargé (quelqu'un utilise Ava).

Usage : python tests/pause/test_pause_jeux.py [--base http://127.0.0.1:3000] [--compte fichier.json] [--script ava-pause-jeux.ps1]
        --compte : {"email": ..., "password": ...} ou un dictionnaire de tels comptes (le premier membre est pris)
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parents[2]
CLE = r"Software\AvaTest\Steam"
OLLAMA = "http://127.0.0.1:11434"
CACHE = subprocess.CREATE_NO_WINDOW
ETAT = Path(os.environ["LOCALAPPDATA"]) / "Ava" / "pause-jeux-test.json"
JOURNAL = ETAT.with_suffix(".log")
ok = ko = 0
sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://127.0.0.1:3000")
ap.add_argument("--compte", default=str(Path.home() / ".ava" / "comptes-test.json"))
ap.add_argument("--script", default=str(RACINE / "scripts" / "ava-pause-jeux.ps1"))
ap.add_argument("--modele", default="ava-famille")
ap.add_argument("--gros", default="qwen3:14b", help="modèle que la page d'accueil précharge")
a = ap.parse_args()


def verifie(nom, vrai, note=""):
    global ok, ko
    ok, ko = ok + bool(vrai), ko + (not vrai)
    print("OK   " if vrai else "ÉCHEC", nom, note, flush=True)


def attendre(cond, secondes):
    t = time.time()
    while time.time() - t < secondes:
        if cond():
            return round(time.time() - t, 1)
        time.sleep(0.4)
    return None


def annonce(numero):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLE) as k:
        winreg.SetValueEx(k, "RunningAppID", 0, winreg.REG_DWORD, numero)


def version():
    try:
        return requests.get(OLLAMA + "/api/version", timeout=2).json()
    except (requests.RequestException, ValueError):
        return {}


def en_pause():
    return version().get("ava_pause") is True


def moteur():
    return bool(version()) and not en_pause()


def programmes():
    r = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace", creationflags=CACHE).stdout.lower()
    return [n for n in ("ollama.exe", "llama-server.exe") if f'"{n}"' in r]


def charges():
    return [m["name"] for m in requests.get(OLLAMA + "/api/ps", timeout=10).json().get("models") or []] if version() else []


def carte():
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, creationflags=CACHE)
    return int(r.stdout.split()[0])


try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
        if winreg.QueryValueEx(k, "RunningAppID")[0]:
            sys.exit("Un jeu Steam est ouvert : essai remis à plus tard.")
except OSError:
    pass
if charges():
    sys.exit("Un modèle est chargé, quelqu'un utilise peut-être Ava : essai remis à plus tard.")
compte = json.loads(Path(a.compte).read_text(encoding="utf-8"))
compte = compte if "email" in compte else next(iter(compte.values()))
jeton = requests.post(a.base + "/api/v1/auths/signin", json={"email": compte["email"], "password": compte["password"]}, timeout=30).json()["token"]
H = {"Authorization": "Bearer " + jeton}


def demander(modele, contenu):
    return requests.post(a.base + "/api/chat/completions", headers=H, timeout=180,
                         json={"model": modele, "stream": False, "messages": [{"role": "user", "content": contenu}]})


def recharger():
    """Ce que fait la page d'Ava à l'ouverture : la liste des modèles, puis le préchauffage du gros modèle."""
    noms = [m["id"] for m in requests.get(a.base + "/api/models", headers=H, timeout=60).json()["data"]]
    return noms, requests.post(a.base + "/ollama/api/generate", headers=H, json={"model": a.gros, "stream": False}, timeout=120)


def surveillance():
    """Script de surveillance de l'installation d'origine, s'il existe : il relance Ollama quand il ne répond pas."""
    s = RACINE / "scripts" / "ava-start.ps1"
    if s.exists():
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(s)], creationflags=CACHE, timeout=240)
    return s.exists()


tmp = Path(tempfile.mkdtemp(prefix="ava-pause-"))
jeu = tmp / "steamapps" / "common" / "JeuTest"
jeu.mkdir(parents=True)
for exe in ("JeuTest.exe", "CrashReportClient.exe"):
    shutil.copy(Path(os.environ["WINDIR"]) / "System32" / "ping.exe", jeu / exe)
(tmp / "steamapps" / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n "0"\n {\n  "path"  "Z:\\\\absent"\n }\n "1"\n {\n  "path"  "%s"\n }\n}' % str(tmp).replace("\\", "\\\\"))
(tmp / "steamapps" / "appmanifest_999001.acf").write_text('"AppState"\n{\n "appid" "999001"\n "installdir"  "JeuTest"\n}')
annonce(0)
with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLE) as k:
    winreg.SetValueEx(k, "SteamPath", 0, winreg.REG_SZ, str(tmp).replace("\\", "/"))
with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLE + r"\ActiveProcess") as k:
    winreg.SetValueEx(k, "pid", 0, winreg.REG_DWORD, os.getpid())
JOURNAL.unlink(missing_ok=True)
ETAT.unlink(missing_ok=True)
lances = []


def lancer(exe):
    p = subprocess.Popen([str(jeu / exe), "-n", "900", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=CACHE)
    lances.append(p)
    return p


def guetteur():
    p = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", a.script,
                          "-CleSteam", "HKCU:\\" + CLE, "-Nom", "test"], stdout=subprocess.DEVNULL, creationflags=CACHE)
    lances.append(p)
    return p


try:
    g = guetteur()
    verifie("le guetteur démarre", attendre(lambda: JOURNAL.exists() and "démarré" in JOURNAL.read_text(encoding="utf-8"), 20) is not None)
    time.sleep(5)
    verifie("aucun jeu : Ollama reste en marche", moteur())
    liste = json.loads(json.loads(ETAT.read_text(encoding="utf-8"))["modeles"])["models"] if ETAT.exists() else []
    verifie("la liste des modèles est gardée d'avance (Ollama peut être absent au début du jeu)", len(liste) > 0, f"({len(liste)})")
    vide = carte()
    avant, _ = recharger()
    pleine = carte()
    verifie("préparation : le gros modèle est sur la carte graphique", pleine - vide > 1000, f"({vide} → {pleine} Mo)")

    j = lancer("JeuTest.exe"); annonce(999001); t0 = time.time()
    attendre(lambda: en_pause() and carte() < vide + 500, 50)
    verifie("jeu ouvert : Ollama éteint, carte graphique libérée", en_pause() and not programmes() and carte() < vide + 500,
            f"({round(time.time() - t0, 1)} s, {carte()} Mo, programmes : {programmes()})")
    pendant, r = recharger()
    verifie("pendant le jeu : la page s'ouvre, mêmes modes qu'avant", sorted(pendant) == sorted(avant), f"({len(pendant)}/{len(avant)})")
    verifie("pendant le jeu : ouvrir la page ne charge rien", r.status_code >= 400 and carte() < vide + 500, f"({r.status_code}, {carte()} Mo)")
    t1 = time.time(); r = demander(a.modele, "Allo, comment vas-tu ?")
    verifie("pendant le jeu, page rechargée : message de pause", r.status_code >= 400 and "petite pause" in r.text, f"({r.status_code}, {round(time.time() - t1, 1)} s) {'' if 'petite pause' in r.text else r.text[:120]}")
    r = demander(a.modele, "What is the capital of Canada?")
    verifie("pendant le jeu, question en anglais : message en anglais", "short break" in r.text)
    r = demander("ava_famille", json.dumps({"action": "moi"}))
    verifie("pendant le jeu : « Ma famille » répond encore", r.status_code == 200, f"({r.status_code})")
    if surveillance():
        verifie("pendant le jeu : la surveillance ne rallume pas Ollama", en_pause() and not programmes())
    time.sleep(20)
    verifie("la partie continue : toujours en pause", en_pause() and not programmes())

    lancer("CrashReportClient.exe"); j.kill()
    t = attendre(moteur, 90)
    verifie("jeu planté, fenêtre de rapport ouverte : Ollama rallumé", t is not None, f"({t} s)")
    t1 = time.time(); r = demander(a.modele, "Allo Ava, réponds seulement : bonjour.")
    verifie("première question après le jeu, sans recharger la page : Ava répond", r.status_code == 200, f"({r.status_code}, {round(time.time() - t1, 1)} s) {'' if r.ok else r.text[:120]}")
    time.sleep(10)
    verifie("la fenêtre de rapport ne la remet pas en pause", moteur())

    j = lancer("JeuTest.exe")
    t = attendre(en_pause, 50)
    verifie("jeu relancé : pause de nouveau", t is not None, f"({t} s)")
    j.kill(); annonce(0)
    t = attendre(moteur, 90)
    verifie("jeu fermé : Ollama rallumé", t is not None, f"({t} s)")

    j = lancer("JeuTest.exe"); annonce(999001)
    attendre(en_pause, 50)
    g.kill(); time.sleep(2)
    verifie("guetteur arrêté en plein jeu : la doublure s'efface avec lui", not version())
    g = guetteur()
    t = attendre(en_pause, 40)
    verifie("nouveau guetteur, jeu toujours ouvert : il reprend la pause", t is not None and not programmes(), f"({t} s)")
    n, _ = recharger()
    verifie("pause reprise : les modes d'Ava sont encore là", sorted(n) == sorted(avant), f"({len(n)}/{len(avant)})")
    g.kill(); j.kill(); annonce(0); time.sleep(1)
    g = guetteur()
    t = attendre(moteur, 60)
    verifie("nouveau guetteur, jeu déjà fermé : il termine la pause", t is not None, f"({t} s)")
    recharger()
    r = demander(a.modele, "Allo Ava, réponds seulement : bonjour.")
    verifie("à la fin : Ava répond", r.status_code == 200 and r.json()["choices"][0]["message"]["content"].strip(), f"({r.status_code})")
finally:
    annonce(0)
    for p in lances:
        if p.poll() is None:
            p.kill()
    time.sleep(1)
    if not version():  # essai interrompu en pleine pause : le guetteur termine la pause, puis s'arrête
        g = guetteur()
        attendre(moteur, 60)
        g.kill()
    for x in (CLE + r"\ActiveProcess", CLE, r"Software\AvaTest"):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, x)
        except OSError:
            pass
    for m in charges():  # modèles chargés par l'essai
        requests.post(OLLAMA + "/api/generate", json={"model": m, "keep_alive": 0}, timeout=15)
    ETAT.unlink(missing_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{ok} réussis, {ko} échec(s) ; Ollama en marche : {moteur()}")
sys.exit(bool(ko))
