#!/usr/bin/env python3
"""Filtre « Ava – Pause » (scripts/filtres/ava_pause.py) devant une fausse doublure, un faux Ollama et rien du tout."""
import asyncio
import http.server
import importlib.util
import json
import sys
import threading
import time
import types
import urllib.request
from pathlib import Path

try:
    import aiohttp  # noqa: F401
except ImportError:  # hors du conteneur : même usage, avec la bibliothèque standard (le vrai est couvert par tests/pause)
    class _Reponse:
        def __init__(self, r):
            self.r = r

        async def json(self, content_type=None):
            return json.loads(self.r)

    class _Session:
        def __init__(self, timeout):
            self.s = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        def get(self, url):
            s = self.s

            class C:
                async def __aenter__(self):
                    return _Reponse(urllib.request.urlopen(url, timeout=s).read().decode())

                async def __aexit__(self, *a):
                    return False
            return C()
    sys.modules["aiohttp"] = types.SimpleNamespace(ClientSession=_Session, ClientTimeout=lambda total: total)

SRC = Path(__file__).resolve().parents[2] / "scripts" / "filtres" / "ava_pause.py"
spec = importlib.util.spec_from_file_location("ava_pause", SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
sys.stdout.reconfigure(encoding="utf-8")
ok = ko = 0


def verifie(nom, vrai, note=""):
    global ok, ko
    ok, ko = ok + bool(vrai), ko + (not vrai)
    print("OK   " if vrai else "ÉCHEC", nom, note)


def serveur(corps, attente=0):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(attente)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(corps.encode())

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_port}"


PAUSE, NORMAL = serveur('{"version":"0.40.0","ava_pause":true}'), serveur('{"version":"0.40.0"}')
CASSE, LENT, ABSENT = serveur("<html>"), serveur('{"ava_pause":true}', 5), "http://127.0.0.1:9"


def demande(url, modele="ava-essai", texte="Allo, comment vas-tu ?"):
    f = mod.Filter()
    f.valves = f.Valves(ollama_url=url)
    corps = {"model": modele, "messages": [{"role": "user", "content": texte}]}
    t = time.time()
    try:
        return asyncio.run(f.inlet(dict(corps))) == corps, "", time.time() - t
    except Exception as e:
        return False, str(e), time.time() - t


verifie("Ollama habituel : la demande passe inchangée", demande(NORMAL)[0])
verifie("Ollama absent : la demande passe (l'erreur habituelle s'affichera)", demande(ABSENT)[0])
verifie("réponse illisible : la demande passe", demande(CASSE)[0])
p, _, s = demande(LENT)
verifie("moteur trop lent : la demande passe après 2 s", p and s < 3, f"({s:.1f} s)")
p, m, _ = demande(PAUSE)
verifie("doublure : demande arrêtée, message en français", not p and m == mod.MESSAGE)
verifie("doublure : question en anglais, message en anglais", demande(PAUSE, texte="What is the capital of Canada?")[1] == mod.MESSAGE_EN)
verifie("doublure : question avec image", demande(PAUSE, texte=[{"type": "image_url"}, {"type": "text", "text": "What is this?"}])[1] == mod.MESSAGE_EN)
verifie("doublure : question vide, français par défaut", demande(PAUSE, texte="")[1] == mod.MESSAGE)
for x in ("gpt-oss:20b", "ava_sources", None):
    verifie(f"doublure : {x} arrêté aussi", not demande(PAUSE, x)[0])
for x in ("ava_famille", "ava_recherche"):
    verifie(f"doublure : {x} (sans IA) reste ouvert", demande(PAUSE, x)[0])
for t in (mod.MESSAGE, mod.MESSAGE_EN):
    verifie("message : 911, 9-8-8 et 811 présents", all(n in t for n in ("911", "9-8-8", "811")))
    verifie("message : la raison n'est pas dite", not any(x in t.lower() for x in ("jeu ", "jeux", "steam", "joue", "game", "play")))
verifie("passe avant tous les autres filtres", mod.Filter().valves.priority < 0)
print(f"\n{ok} réussis, {ko} échec(s)")
sys.exit(bool(ko))
