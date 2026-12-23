"""Test du kit « Ava » : l'étape de copie de l'installateur prépare bien tout ce que docker-compose.yml monte.

Défaut trouvé le 2026-12-21 : l'installateur ne copiait pas le dossier « branding », que docker-compose.yml monte
(fichier par fichier). Docker créait alors des dossiers vides à la place des fichiers, et l'interface refusait de
démarrer (« Are you trying to mount a directory onto a file »). Toute nouvelle installation échouait à l'étape 6.

Ce test :
  1. extrait le kit (ava-kit.zip) dans un dossier temporaire ;
  2. exécute DEUX FOIS le bloc « copie:debut … copie:fin » de l'installateur, avec Windows PowerShell
     (deuxième passage = une mise à jour : rien ne doit s'imbriquer, ui\\ui par exemple) ;
  3. vérifie que chaque source montée par docker-compose.yml existe, avec le bon type (fichier ou dossier) ;
  4. si Docker est disponible : démarre un conteneur jetable (--rm, sans réseau) avec exactement ces montages.
Rien n'est installé ; le dossier temporaire est effacé à la fin.

Usage : python -X utf8 tests/kit/test_installateur.py [--zip ui/kit/ava-kit.zip] [--installateur autre.ps1] [--sans-docker]
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMAGE = re.compile(r"^\s*image:\s*(\S+)", re.M)
MONTAGE = re.compile(r"^\s*-\s+\./(?P<src>[^:\s]+):(?P<dst>/[^:\s]+)(?::ro)?\s*$", re.M)
resultats = []


def ok(nom, cond, detail=""):
    resultats.append(bool(cond))
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({detail})" if detail and not cond else ""))


def bloc_copie(ps1):
    m = re.search(r"# copie:debut[^\n]*\n(.*?)\n# copie:fin", ps1, re.S)
    return m.group(1) if m else None


def bloc_config(ps1):
    m = re.search(r"# config:debut[^\n]*\n(.*?)\n# config:fin", ps1, re.S)
    return m.group(1) if m else ""


def essai_pause(ps1, tmp):
    """Questions de la pause pendant les jeux : clavier, Steam et tâche planifiée simulés ; rien n'est installé."""
    bloc = lambda n: (re.search(rf"# {n}:debut[^\n]*\n(.*?)\n# {n}:fin", ps1, re.S) or [None, ""])[1]
    fonctions = "\n".join(re.findall(r"^function Ask(?:Non)?\(.*$", ps1, re.M))
    dest = tmp / "pause"
    dest.mkdir()
    (dest / "ava-pause-jeux.ps1").write_text("param([switch]$Install, [switch]$Retirer)\nSet-Content \"$PSScriptRoot\\appel.txt\" "
                                             "$(if ($Install) { 'Install' } elseif ($Retirer) { 'Retirer' })", encoding="utf-8-sig")
    for nom, steam, deja, clavier, choix, appel in (
            ("sans Steam : aucune question, rien d'installé", 0, 0, None, "False", ""),
            ("Steam, Entrée : non par défaut", 1, 0, "", "False", ""),
            ("Steam, « o » : activée", 1, 0, "o", "True", "Install"),
            ("mise à jour, Entrée : reste activée", 1, 1, "", "True", "Install"),
            ("mise à jour, « n » : retirée", 1, 1, "n", "False", "Retirer")):
        (dest / "appel.txt").unlink(missing_ok=True)
        s = dest / "essai.ps1"
        s.write_text("$ErrorActionPreference = 'Stop'\n$script:q = 0\nfunction Say { }\n"
                     f"function Read-Host($t) {{ $script:q++; '{clavier or ''}' }}\n"
                     f"function Get-ScheduledTask {{ if ({deja}) {{ 'tache' }} }}\nfunction Test-Path($p) {{ [bool]{steam} }}\n"
                     f"$dest = '{dest}'\n{fonctions}\n{bloc('question-pause')}\n{bloc('tache-pause')}\nWrite-Output \"$pauseJeux $script:q\"\n", encoding="utf-8-sig")
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(s)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        fait = (dest / "appel.txt").read_text(encoding="utf-8-sig").strip() if (dest / "appel.txt").exists() else ""
        ok(f"pause pendant les jeux, {nom}", r.stdout.split() == [choix, "0" if clavier is None else "1"] and fait == appel, f"{r.stdout.strip()} / {fait} / {r.stderr[-200:]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=str(ROOT / "ui" / "kit" / "ava-kit.zip"))
    ap.add_argument("--installateur", help="installateur à essayer à la place de celui du kit (ex. une ancienne version)")
    ap.add_argument("--sans-docker", action="store_true")
    a = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="ava-kit-test-"))
    try:
        with zipfile.ZipFile(a.zip) as z:
            z.extractall(tmp / "zip")
        kit = next((tmp / "zip").glob("*/installer-ava.ps1")).parent
        ps1 = Path(a.installateur).read_text(encoding="utf-8-sig") if a.installateur else (kit / "installer-ava.ps1").read_text(encoding="utf-8-sig")
        print(f"Kit : {a.zip}\nInstallateur : {a.installateur or 'celui du kit'}")
        ok("le kit contient le relancement de l'interface après une mise à jour (--force-recreate)", "--force-recreate" in ps1)
        bloc = bloc_copie(ps1)
        if bloc is None:  # ancien installateur sans repères : on prend de la création du dossier jusqu'au Modelfile
            m = re.search(r"(New-Item -ItemType Directory -Force \$dest.*?WriteAllText\(\(Join-Path \$dest 'Modelfile\.ava'\)[^\n]*)", ps1, re.S)
            bloc = m.group(1) if m else ""
        ok("bloc de copie trouvé dans l'installateur", bool(bloc.strip()))
        dest = tmp / "Ava"
        script = tmp / "copie.ps1"
        config = bloc_config(ps1)
        # Choix d'un ordinateur avec recherche web, sans vision ni gros modèle Web
        script.write_text("$ErrorActionPreference = 'Stop'\nfunction Say { }\n"
                          f"$kit = '{kit}'\n$dest = '{dest}'\n$model = 'qwen3:8b'\n$ctx = 16384\n$prenom = 'Testeur'\n"
                          "$modelNom = 'Qwen3 8B'\n$taches = 'qwen3:1.7b'\n$webModel = $model\n$webCtx = $ctx\n$webThink = $false\n"
                          "$webTemp = $null\n$vision = ''\n$dictee = 'large-v3-turbo'\n$web = $true\n$pauseJeux = $false\n" + bloc + "\n" + config + "\n",
                          encoding="utf-8-sig")
        secrets = []
        for passage in (1, 2):
            r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            ok(f"copie, passage {passage} ({'installation' if passage == 1 else 'mise à jour'})", r.returncode == 0, (r.stderr or r.stdout)[-300:])
            sx = (dest / "searxng" / "settings.yml").read_text(encoding="utf-8") if (dest / "searxng" / "settings.yml").exists() else ""
            secrets.append((re.search(r'secret_key:\s*"([0-9a-f]{64})"', sx) or [None, None])[1])
        ok("bloc de configuration (machine.json, .env, SearXNG) trouvé dans l'installateur", bool(config.strip()))
        import json
        mj = json.loads((dest / "ui" / "kit" / "machine.json").read_text(encoding="utf-8-sig")) if (dest / "ui" / "kit" / "machine.json").exists() else {}
        jetons = set(re.findall(r"\{\{([A-Z_]+)\}\}", (kit / "ui" / "kit" / "installation.json").read_text(encoding="utf-8")))
        manquants_j = sorted(jetons - set(mj) - {"CURRENT_DATE", "CURRENT_TIME", "CURRENT_WEEKDAY", "CONTEXT", "BASE_AUTODEFENSE"})
        ok("machine.json donne une valeur à chaque jeton de installation.json", mj and not manquants_j, ", ".join(manquants_j) or "machine.json absent")
        ok("machine.json : recherche web acceptée, sans vision, modèle Web = modèle choisi",
           mj.get("WEB_ACTIF") is True and mj.get("SEARXNG") == "http://searxng:8080/search" and mj.get("VISION_ACTIVE") is False
           and mj.get("MODELE_WEB") == "qwen3:8b" and mj.get("THINK_WEB") is False and mj.get("TEMPERATURE_WEB") is None, str(mj)[:300])
        ok("pause pendant les jeux : désactivée par défaut (question « o/N », filtre non installé)",
           mj.get("PAUSE_JEUX") is False and re.search(r"AskNon '  Activer la pause pendant les jeux", ps1))
        ok("pause pendant les jeux : script copié dans le dossier d'Ava, prêt si on l'active plus tard", (dest / "ava-pause-jeux.ps1").is_file())
        if not a.installateur:
            essai_pause(ps1, tmp)
        env = (dest / ".env").read_text(encoding="utf-8") if (dest / ".env").exists() else ""
        ok(".env active le profil « web » de docker-compose", "COMPOSE_PROFILES=web" in env and "AVA_WEB=True" in env, env)
        ok("SearXNG : clé secrète générée sur place (64 caractères), gardée à la mise à jour", secrets[0] and secrets[0] == secrets[1], str(secrets))
        ok("SearXNG : aucun jeton {{…}} restant dans settings.yml", "{{" not in sx)

        compose = (dest / "docker-compose.yml").read_text(encoding="utf-8")
        montages = [(m["src"], m["dst"]) for m in MONTAGE.finditer(compose)]
        ok("docker-compose.yml monte des fichiers d'Ava", len(montages) >= 10, f"{len(montages)} montages")
        manquants = []
        for src, dst in montages:
            p, k = dest / src, kit / src
            attendu = "fichier" if k.is_file() else "dossier" if k.is_dir() else "absent du kit"
            reel = "fichier" if p.is_file() else "dossier" if p.is_dir() else "absent"
            if attendu == "absent du kit" or reel != attendu:
                manquants.append(f"./{src} : {reel}, attendu {attendu}")
        ok(f"les {len(montages)} sources montées existent avec le bon type", not manquants, " ; ".join(manquants[:6]))
        ok("pas de dossier imbriqué après la mise à jour (ui\\ui, branding\\branding)",
           not (dest / "ui" / "ui").exists() and not (dest / "branding" / "branding").exists())
        mf = (dest / "Modelfile.ava").read_text(encoding="utf-8") if (dest / "Modelfile.ava").exists() else ""
        ok("Modelfile.ava rempli (modèle, prénom, aucun {{…}} restant)", "qwen3:8b" in mf and "Testeur" in mf and "{{" not in mf)

        if not a.sans_docker and shutil.which("docker"):
            image = IMAGE.search(compose).group(1)
            present = subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0
            if not present:
                print(f"  (image {image} absente : essai Docker sauté, rien n'est téléchargé)")
            elif not manquants:
                cmd = ["docker", "run", "--rm", "--network", "none", "--entrypoint", "sh"]
                for src, dst in montages:
                    cmd += ["--mount", f"type=bind,src={(dest / src).resolve()},dst={dst},readonly"]
                # nom de l'habillage tiré du docker-compose : le kit public le renomme
                js = next((d for s, d in montages if d.endswith("-ui.js")), "/app/build/static/ava-ui.js")
                cmd += [image, "-c", f"test -s {js} && test -s /app/build/static/favicon.png && "
                                     "test -s /app/build/static/branding/ava-logo.svg && echo montages-ok"]
                r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
                ok("Docker accepte tous les montages (conteneur jetable, sans réseau)", "montages-ok" in r.stdout, (r.stderr or r.stdout)[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n = len(resultats)
    print(f"\n{sum(resultats)} vérifications réussies, {n - sum(resultats)} échec(s)")
    sys.exit(0 if all(resultats) else 1)


if __name__ == "__main__":
    main()
