#!/usr/bin/env python3
"""Importe un dossier de documents dans une base de « Mes sources » (corpus de cours, articles, papiers de la maison).

Tout se passe sur l'ordinateur : les fichiers vont seulement à l'Open WebUI local (http://127.0.0.1:3000), qui les
découpe et les indexe avec le modèle de recherche local. Reprend là où il s'était arrêté : un fichier déjà dans la
base (même nom) est sauté.
Usage : python scripts/ava_sources_import.py <dossier> --base "Nom de la base" [--description "…"] [--sous-dossiers]
"""
import sys
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:3000"
H = {"Authorization": "Bearer " + (Path.home() / ".ava" / "owui-api-key").read_text().strip()}
TYPES = {".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".md", ".html", ".htm", ".csv", ".rtf", ".odt", ".epub", ".json"}


def arg(nom, defaut=None):
    return sys.argv[sys.argv.index(nom) + 1] if nom in sys.argv else defaut


def base_id(nom, description):
    r = requests.get(f"{BASE}/api/v1/knowledge/", headers=H, timeout=60).json()
    for kb in (r.get("items", r) if isinstance(r, dict) else r):
        if kb.get("name") == nom:
            return kb["id"], False
    r = requests.post(f"{BASE}/api/v1/knowledge/create", headers=H, timeout=60,
                      json={"name": nom, "description": description or f"Importé le {time.strftime('%Y-%m-%d')}"})
    r.raise_for_status()
    return r.json()["id"], True


def deja_la(kid):
    noms = set()
    for chemin in (f"/api/v1/knowledge/{kid}", f"/api/v1/knowledge/{kid}/files"):
        r = requests.get(f"{BASE}{chemin}", headers=H, timeout=60)
        if not r.ok:
            continue
        d = r.json()
        fichiers = d.get("files") or d.get("items") or [] if isinstance(d, dict) else d
        for f in fichiers or []:
            n = (f.get("meta") or {}).get("name") or f.get("filename") or f.get("name")
            if n:
                noms.add(n)
    return noms


def main():
    if len(sys.argv) < 2 or "--base" not in sys.argv:
        print(__doc__)
        sys.exit(2)
    dossier = Path(sys.argv[1])
    if not dossier.is_dir():
        sys.exit(f"Dossier introuvable : {dossier}")
    motif = "**/*" if "--sous-dossiers" in sys.argv else "*"
    fichiers = sorted(p for p in dossier.glob(motif) if p.is_file() and p.suffix.lower() in TYPES)
    cfg = requests.get(f"{BASE}/api/v1/retrieval/config", headers=H, timeout=60).json()
    max_mo = cfg.get("FILE_MAX_SIZE") or 0
    permis = {e.lower().lstrip(".") for e in cfg.get("ALLOWED_FILE_EXTENSIONS") or []}
    if permis:
        refuses = sorted({f.suffix.lower().lstrip(".") for f in fichiers} - permis)
        if refuses:
            print(f"Types non permis dans cette installation : {', '.join(refuses)} (l'adulte peut les ajouter dans "
                  f"Administration > Réglages > Documents). Ces fichiers sont sautés.")
        fichiers = [f for f in fichiers if f.suffix.lower().lstrip(".") in permis]
    kid, cree = base_id(arg("--base"), arg("--description"))
    print(f"Base « {arg('--base')} » {'créée' if cree else 'existante'} ; {len(fichiers)} fichier(s) à importer")
    presents = deja_la(kid)
    bons, sautes, ratés = 0, 0, []
    for i, f in enumerate(fichiers, 1):
        if f.name in presents:
            sautes += 1
            continue
        if max_mo and f.stat().st_size > int(max_mo) * 1024 * 1024:
            ratés.append((f.name, f"plus de {max_mo} Mo (limite réglable par l'adulte dans Documents)"))
            continue
        try:
            with f.open("rb") as fh:
                r = requests.post(f"{BASE}/api/v1/files/", headers=H, timeout=900,
                                  params={"process": "true", "process_in_background": "false"}, files={"file": (f.name, fh)})
            r.raise_for_status()
            fid = r.json()["id"]
            r = requests.post(f"{BASE}/api/v1/knowledge/{kid}/file/add", headers=H, timeout=900, json={"file_id": fid})
            r.raise_for_status()
            bons += 1
            print(f"  [{i}/{len(fichiers)}] {f.name}")
        except Exception as e:
            detail = getattr(getattr(e, "response", None), "text", "") or str(e)
            ratés.append((f.name, detail[:160]))
            print(f"  [{i}/{len(fichiers)}] {f.name} : ÉCHEC")
    print(f"\nImportés : {bons} ; déjà là : {sautes} ; échecs : {len(ratés)}")
    for n, d in ratés:
        print(f"  - {n} : {d}")
    print("Pour interroger : modèle « Ava – Mes sources », puis « # » et le nom de la base.")


if __name__ == "__main__":
    main()
