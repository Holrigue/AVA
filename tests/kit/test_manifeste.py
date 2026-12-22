"""Test de la trousse : kit/ui/kit/installation.json (ce que l'interface installe toute seule) est cohérent et complet.

Règle du projet : une Ava installée par la trousse a les mêmes fonctions que l'installation d'origine. Ce test vérifie :
  1. chaque fonction listée existe (scripts/fonctions ou scripts/filtres), au bon type, et ses valves existent vraiment ;
  2. les préréglages : identifiants uniques, modèle de base connu, accès, conditions (« si ») connues ;
  3. les jetons {{…}} : seulement ceux que l'installateur écrit dans machine.json (ou ceux d'Open WebUI) ;
  4. chaque préréglage ou relais que l'interface appelle par son nom est installé par la trousse ;
  5. les fonctions pures de l'interface (jetons, permissions) donnent le bon résultat (avec Node, s'il est là) ;
  6. dans le dépôt d'origine : le fichier est à jour avec ses sources (scripts/trousse_manifeste.py --verifier).
Rien n'est installé ni envoyé.

Usage : python -X utf8 tests/kit/test_manifeste.py
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFESTE = ROOT / "kit" / "ui" / "kit" / "installation.json"
INSTALLATEUR = ROOT / "kit" / "installer-ava.ps1"
UI = next(p for p in (ROOT / "ui").glob("*-ui.js"))
OWUI = {"CURRENT_DATE", "CURRENT_TIME", "CURRENT_WEEKDAY", "CONTEXT"}  # jetons d'Open WebUI, laissés tels quels
CALCULES = {"BASE_AUTODEFENSE"}  # rempli par l'interface (base de fiches créée sur place)
resultats = []


def ok(nom, cond, detail=""):
    resultats.append(bool(cond))
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({detail})" if detail and not cond else ""))


def cles_machine():
    """Clés de machine.json, lues dans le bloc config de l'installateur."""
    ps1 = INSTALLATEUR.read_text(encoding="utf-8-sig")
    m = re.search(r"\$machine = \[ordered\]@\{(.*?)\n\}", ps1, re.S)
    return set(re.findall(r"\b([A-Z_]+) = ", m.group(1))) if m else set()


def valves(code):
    m = re.search(r"class Valves\(BaseModel\):\n(.*?)\n\n", code, re.S)
    return set(re.findall(r"^\s{8}(\w+)\s*:", m.group(1), re.M)) if m else set()


def main():
    I = json.loads(MANIFESTE.read_text(encoding="utf-8"))
    texte = MANIFESTE.read_text(encoding="utf-8")
    machine = cles_machine()
    ok("installateur : machine.json a des clés", len(machine) >= 10, str(sorted(machine)))

    # 1. Fonctions
    for f in I["fonctions"]:
        src = next((p for d in ("fonctions", "filtres") for p in [ROOT / "scripts" / d / f["fichier"]] if p.exists()), None)
        ok(f"fonction {f['id']} : fichier {f['fichier']} présent", src is not None)
        if not src:
            continue
        code = src.read_text(encoding="utf-8")
        ok(f"fonction {f['id']} : identifiant = nom du fichier", Path(f["fichier"]).stem == f["id"])
        genre = "Filter" if src.parent.name == "filtres" else "Pipe"
        ok(f"fonction {f['id']} : classe {genre}", re.search(rf"^class {genre}\b", code, re.M))
        inconnues = sorted(set(f.get("valves", {})) - valves(code))
        ok(f"fonction {f['id']} : valves connues", not inconnues, ", ".join(inconnues))
        ok(f"fonction {f['id']} : « si » connu", not f.get("si") or f["si"] in machine, f.get("si"))
    ids_fonctions = {f["id"] for f in I["fonctions"]}

    # 2. Préréglages
    ids = [m["id"] for m in I["modeles"]]
    ok("préréglages : identifiants uniques", len(ids) == len(set(ids)))
    for m in I["modeles"]:
        b = m.get("base_model_id")
        ok(f"préréglage {m['id']} : modèle de base connu", b is None or re.fullmatch(r"\{\{[A-Z_]+\}\}", b) or b in ids, str(b))
        ok(f"préréglage {m['id']} : accès « tous »", m.get("acces") == "tous")
        ok(f"préréglage {m['id']} : « si » connu", not m.get("si") or m["si"] in machine, m.get("si"))
        if b is not None:
            ok(f"préréglage {m['id']} : consigne ou réglages", m.get("params"))

    sans = [m["id"] for m in I["modeles"] if not m["meta"].get("hidden") and not m["meta"].get("suggestion_prompts")]
    ok("préréglages visibles : suggestions d'accueil d'Ava (pas celles d'Open WebUI)", not sans and I["config"].get("suggestions"), ", ".join(sans))

    coupees = [x["content"] for l in [I["config"].get("suggestions") or [], *[m["meta"].get("suggestion_prompts") or [] for m in I["modeles"]]] for x in l
               if not re.search(r"[.?!]$", x["content"])]
    ok("suggestions : phrases complètes (un clic les envoie tout de suite)", not coupees, " | ".join(coupees))

    # 3. Jetons
    jetons = set(re.findall(r"\{\{([A-Z_]+)\}\}", texte))
    inconnus = sorted(jetons - machine - OWUI - CALCULES)
    ok("jetons : tous écrits par l'installateur (machine.json)", not inconnus, ", ".join(inconnus))

    # 4. Ce que l'interface appelle par son nom
    js = UI.read_text(encoding="utf-8")
    appeles = set(re.findall(r"'((?:ava|ava)-famille(?:-web|-code)?|ava-autodefense|ava-taches|ava_recherche)'", js))
    manquants = sorted(a for a in appeles if a not in ids and a not in ids_fonctions)
    ok(f"l'interface n'appelle que des préréglages installés ({len(appeles)})", appeles and not manquants, ", ".join(manquants))
    for nom in ("ava_sources.py", "ava_famille.py"):
        ok(f"interface : {nom} servi par la trousse (installé par l'interface)", (ROOT / "scripts" / "fonctions" / nom).exists())

    # 5. Fonctions pures de l'interface
    node = shutil.which("node")
    bloc = re.search(r"// trousse:debut[^\n]*\n(.*?)\n\s*// trousse:fin", js, re.S)
    ok("interface : bloc trousse:debut … trousse:fin", bloc)
    if node and bloc:
        essai = bloc.group(1) + r"""
const M = { MODELE: 'qwen3:8b', CTX_WEB: 16384, THINK_WEB: false, TEMPERATURE_WEB: null, WEB_ACTIF: true, VISION_ACTIVE: false };
const r = trRemplir({ a: '{{MODELE}}', b: 'modèle {{MODELE}} ok', c: '{{CTX_WEB}}', d: '{{THINK_WEB}}', e: '{{TEMPERATURE_WEB}}',
  f: '{{CURRENT_DATE}}', g: ['{{MODELE}}', '{{TEMPERATURE_WEB}}'], h: { i: '{{WEB_ACTIF}}' } }, M);
const R = { tout_faux: ['workspace', 'sharing'], chat_faux: ['controls'], chat_vrai: ['tts'], features_seulement: ['notes'] };
const p = trPermissions({ workspace: { models: true, knowledge: true }, sharing: { public_models: true }, chat: { controls: true, tts: false, file_upload: false },
  features: { notes: false, web_search: true, memories: false, channels: true } }, R);
console.log(JSON.stringify({ r, p }));
"""
        out = subprocess.run([node, "-e", essai], capture_output=True, text=True, encoding="utf-8")
        try:
            d = json.loads(out.stdout)
        except ValueError:
            d = {}
            print(out.stderr[-400:])
        r, p = d.get("r", {}), d.get("p", {})
        ok("jetons : valeur typée (texte, nombre, faux), texte complété, clé retirée si null",
           r.get("a") == "qwen3:8b" and r.get("b") == "modèle qwen3:8b ok" and r.get("c") == 16384 and r.get("d") is False
           and "e" not in r and r.get("g") == ["qwen3:8b"] and r.get("h") == {"i": True}, str(r))
        ok("jetons : ceux d'Open WebUI restent intacts", r.get("f") == "{{CURRENT_DATE}}")
        ok("permissions : profil famille (espace de travail, partage, contrôles coupés ; fonctions choisies seulement)",
           p.get("workspace", {}).get("models") is False and p.get("sharing", {}).get("public_models") is False
           and p.get("chat", {}).get("controls") is False and p.get("chat", {}).get("tts") is True
           and p.get("features", {}).get("notes") is True and p.get("features", {}).get("channels") is False, str(p))
        ok("permissions : celles de « Ma famille » jamais touchées (web, mémoire, fichiers, documents)",
           p.get("workspace", {}).get("knowledge") is True and p.get("chat", {}).get("file_upload") is False
           and p.get("features", {}).get("web_search") is True and p.get("features", {}).get("memories") is False, str(p))
    elif not node:
        print("  (Node absent : fonctions pures de l'interface non essayées)")

    # 6. À jour avec ses sources (dépôt d'origine seulement)
    gen = ROOT / "scripts" / "trousse_manifeste.py"
    if gen.exists():
        r = subprocess.run([sys.executable, "-X", "utf8", str(gen), "--verifier"], capture_output=True, text=True, encoding="utf-8")
        ok("installation.json à jour avec les sources de l'installation d'origine", r.returncode == 0, (r.stdout + r.stderr)[-300:])

    n = len(resultats)
    print(f"\n{sum(resultats)} vérifications réussies, {n - sum(resultats)} échec(s)")
    sys.exit(0 if all(resultats) else 1)


if __name__ == "__main__":
    main()
