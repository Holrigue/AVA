#!/usr/bin/env python3
"""Copie le module de la politique familiale (ui/famille/politique.js) dans l'habillage (ui/ava-ui.js).

Pourquoi une copie : l'habillage est le seul fichier JavaScript servi par Open WebUI (monté par docker-compose, dans
l'installation de la maison comme dans le kit). Ajouter un fichier servi demanderait de changer docker-compose et de
recréer le conteneur. La source reste ui/famille/politique.js (testée par node tests/famille/simulation.js) ; la copie
vit entre deux marqueurs au début de ui/ava-ui.js.

Usage :
  python -X utf8 scripts/sync_famille.py              met la copie à jour
  python -X utf8 scripts/sync_famille.py --verifier   vérifie seulement (code 1 si la copie est en retard)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "ui" / "famille" / "politique.js"
CIBLE = ROOT / "ui" / "ava-ui.js"
DEBUT = "/* <ava-famille> copie de ui/famille/politique.js, mise à jour par scripts/sync_famille.py : ne pas modifier ici */\n"
FIN = "/* </ava-famille> */\n"


def bloc():
    return DEBUT + SOURCE.read_text(encoding="utf-8").rstrip("\n") + "\n" + FIN


def main():
    texte = CIBLE.read_text(encoding="utf-8")
    voulu = bloc()
    if DEBUT in texte and FIN in texte:
        avant, reste = texte.split(DEBUT, 1)
        actuel = DEBUT + reste.split(FIN, 1)[0] + FIN
        nouveau = avant + voulu + reste.split(FIN, 1)[1]
    else:  # première fois : juste avant le code de l'habillage
        i = texte.index("(function () {\n  if (window.__avaUi) return;")
        actuel, nouveau = "", texte[:i] + voulu + texte[i:]
    if "--verifier" in sys.argv:
        ok = actuel == voulu
        print("copie du module famille : à jour" if ok else "copie du module famille : EN RETARD (lancer scripts/sync_famille.py)")
        sys.exit(0 if ok else 1)
    if nouveau != texte:
        CIBLE.write_text(nouveau, encoding="utf-8")
        print("copie du module famille mise à jour dans ui/ava-ui.js")
    else:
        print("copie du module famille : déjà à jour")


if __name__ == "__main__":
    main()
