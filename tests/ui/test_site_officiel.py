"""« Ça change souvent, vérifie sur le site officiel » (filtre « Ava vérifie » 1.2.0, étape après la réponse).

Un compte de test pose une question de prix ou de taux ; on vérifie que la réponse affichée, puis la réponse enregistrée
(après rechargement), se termine par le rappel avec l'adresse d'une page officielle, une seule fois. Un cas témoin
(question sans prix) ne doit rien recevoir. Les conversations de test sont supprimées à la fin. Une recherche web par cas :
au moins 65 s entre deux cas. Usage :
  %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_site_officiel.py [web|conversation|temoin ...]
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

CAS = {
    "web": ("ava-famille-web", "Combien coûte un passeport canadien pour un adulte ?", r"https://(www\.)?canada\.ca/\S*passeport"),
    "conversation": ("ava-famille", "Quel est le taux directeur de la Banque du Canada ?", r"https://(www\.)?(banqueducanada|bankofcanada)\.ca/\S*"),
    "temoin": ("ava-famille", "Combien de pattes a une araignée ?", None),
}
RAPPEL = "ça change souvent"
RES, ERRS = [], []


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond)))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def dernier(pg):
    return pg.evaluate("(() => { const a=[...document.querySelectorAll('.chat-assistant')].pop(); return a ? a.innerText : ''; })()")


def attendre(pg, timeout=300):
    t0, last, stable = time.time(), None, 0
    while time.time() - t0 < timeout:
        time.sleep(1.5)
        gen = pg.evaluate("!!document.querySelector('#stop-response-button, button[aria-label=\"Stop\"], button[aria-label=\"Arrêter\"]')")
        txt = dernier(pg)
        stable = stable + 1 if (txt == last and txt and not gen) else 0
        last = txt
        if stable >= 4:
            return txt
    return last or ""


def un_cas(b, nom):
    modele, question, motif = CAS[nom]
    pg = h.new_page(b, "test-adulte")
    pg.on("pageerror", lambda e: ERRS.append(str(e)))
    pg.goto(h.BASE + "/?model=" + modele)
    pg.wait_for_selector("#chat-input", timeout=60000)
    time.sleep(3)  # la zone de saisie apparaît avant que la page soit prête : un envoi trop tôt se perdait (essai du 2026-12-22)
    h.send(pg, question)
    txt = attendre(pg)
    print(f"   [{nom}] affiché :", txt[-260:].replace("\n", " "))
    ok(f"{nom} : réponse reçue", len(txt) > 20)
    m = re.search(r"/c/([0-9a-f-]{36})", pg.url)
    cid = m.group(1) if m else None
    if motif:
        ok(f"{nom} : rappel affiché avec l'adresse officielle", RAPPEL in txt and re.search(motif, txt), "")
    else:
        ok(f"{nom} : aucun rappel (pas une question de prix)", RAPPEL not in txt)
    ok(f"{nom} : conversation enregistrée", cid, pg.url)
    if cid:
        time.sleep(2)
        chat = pg.evaluate("""async (id) => (await fetch('/api/v1/chats/' + id, { headers: { Authorization: 'Bearer ' + localStorage.token } })).json()""", cid)
        msgs = list(((chat.get("chat") or {}).get("history") or {}).get("messages", {}).values()) or (chat.get("chat") or {}).get("messages") or []
        rep = [x for x in msgs if x.get("role") == "assistant"]
        brut = (rep[-1].get("content") or "") if rep else ""
        if motif:
            ok(f"{nom} : enregistré avec le rappel", brut.count(RAPPEL) == 1 and re.search(motif, brut), brut[-200:].replace("\n", " "))
            pg.reload()
            pg.wait_for_selector(".chat-assistant", timeout=60000)
            time.sleep(4)
            apres = dernier(pg)
            ok(f"{nom} : après rechargement, rappel une seule fois", apres.count(RAPPEL) == 1, apres[-160:].replace("\n", " "))
        else:
            ok(f"{nom} : enregistré sans rappel", RAPPEL not in brut)
        pg.evaluate("""async (id) => fetch('/api/v1/chats/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + localStorage.token } })""", cid)
    pg.context.close()


noms = [a for a in sys.argv[1:] if a in CAS] or list(CAS)
with sync_playwright() as p:
    for i, nom in enumerate(noms):
        if i:
            time.sleep(65)  # recherches web espacées d'au moins 60 s
        # un navigateur neuf par cas : dans le même navigateur, le 2e envoi partait parfois avant que la page soit prête
        b = p.chromium.launch(channel="msedge", headless=True)
        un_cas(b, nom)
        b.close()

ok("aucune erreur JavaScript", not ERRS, "; ".join(ERRS)[:300])
n = sum(c for _, c in RES)
print(f"{n}/{len(RES)} réussis")
sys.exit(0 if n == len(RES) else 1)
