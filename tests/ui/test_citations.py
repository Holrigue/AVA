"""Citations au format [n] dans l'interface (filtre d'encadrement 1.4.0, outlet « citations_propres »).

Un compte de test demande à Ava de recopier une phrase qui contient 【5】 et [^2]. On vérifie le texte affiché,
puis le message enregistré (après rechargement de la page) et le texte brut côté serveur. La conversation de
test est supprimée à la fin. Usage :
  %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_citations.py
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

PHRASE = "Le taux est de 2,75 % 【5】, selon la Banque du Canada [^2]."
QUESTION = f"Recopie exactement cette phrase, sans rien changer ni ajouter : {PHRASE}"
RES, ERRS = [], []


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond)))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def dernier(pg):
    return pg.evaluate("(() => { const a=[...document.querySelectorAll('.chat-assistant')].pop(); return a ? a.innerText : ''; })()")


def attendre(pg, timeout=240):
    t0, last, stable = time.time(), None, 0
    while time.time() - t0 < timeout:
        time.sleep(1.5)
        gen = pg.evaluate("!!document.querySelector('#stop-response-button, button[aria-label=\"Stop\"], button[aria-label=\"Arrêter\"]')")
        txt = dernier(pg)
        stable = stable + 1 if (txt == last and txt and not gen) else 0
        last = txt
        if stable >= 3:
            return txt
    return last or ""


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    pg = h.new_page(b, "test-adulte")
    pg.on("pageerror", lambda e: ERRS.append(str(e)))
    pg.goto(h.BASE + "/?model=ava-famille")
    pg.wait_for_selector("#chat-input", timeout=60000)
    h.send(pg, QUESTION)
    txt = attendre(pg)
    print("   affiché :", txt[:160].replace("\n", " "))
    ok("réponse reçue", "2,75" in txt, "")
    ok("aucun 【5】 affiché", "【" not in txt)
    ok("aucun [^2] affiché", "[^" not in txt and "^2" not in txt)
    m = re.search(r"/c/([0-9a-f-]{36})", pg.url)
    cid = m.group(1) if m else None
    ok("conversation enregistrée", cid, pg.url)
    if cid:
        time.sleep(2)
        chat = pg.evaluate("""async (id) => (await fetch('/api/v1/chats/' + id, { headers: { Authorization: 'Bearer ' + localStorage.token } })).json()""", cid)
        msgs = (chat.get("chat") or {}).get("messages") or list(((chat.get("chat") or {}).get("history") or {}).get("messages", {}).values())
        rep = [x for x in msgs if x.get("role") == "assistant"]
        brut = (rep[-1].get("content") or "") if rep else ""
        print("   enregistré :", brut[:160].replace("\n", " "))
        ok("enregistré : format [5]", "[5]" in brut and "【" not in brut, "")
        ok("enregistré : format [2]", "[2]" in brut and "[^" not in brut, "")
        pg.reload()
        pg.wait_for_selector(".chat-assistant", timeout=60000)
        time.sleep(3)
        apres = dernier(pg)
        ok("après rechargement : une seule réponse, sans 【 ni [^", apres.count("2,75") == 1 and "【" not in apres and "[^" not in apres,
           apres[:120].replace("\n", " "))
        pg.evaluate("""async (id) => fetch('/api/v1/chats/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + localStorage.token } })""", cid)
    pg.context.close()
    b.close()

ok("aucune erreur JavaScript", not ERRS, "; ".join(ERRS)[:300])
n = sum(c for _, c in RES)
print(f"{n}/{len(RES)} réussis")
sys.exit(0 if n == len(RES) else 1)
