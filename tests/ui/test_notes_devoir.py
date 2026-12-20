"""Notes d'Ava, étape 4 : devoir détecté (enfants et ados) ; Ava ne répond pas aux exercices. Comptes de test ; notes supprimées.

Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_notes_devoir.py
"""
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "notes-devoir")
OUT.mkdir(parents=True, exist_ok=True)
RES, ERRS, MADE = [], [], []
B = h.BASE + "/api/v1/notes"
VOLCANS = ("Questions sur les volcans", "<p>Devoir de science</p><p>1. Qu'est-ce que la lave ?</p><p>2. Nomme un volcan célèbre.</p><p>3. Pourquoi certains volcans sont-ils endormis ?</p>")
MATHS = ("Exercices de maths", "<p>Exercices p. 54</p><p>1) 12 × 4 = ?</p><p>2) 81 ÷ 9 = ?</p><p>3) Combien font 15 + 27 ?</p>")
CAS = [("test-enfant", VOLCANS, True, True), ("test-enfant", ("Ma liste de Noël", '<ul class="ck"><li data-checked="false">Livre de dragons</li><li data-checked="false">Pâte à modeler</li></ul>'), False, True),
       ("test-enfant", ("Mon histoire", "<p>Il était une fois un dragon qui avait peur du feu. Un jour, il rencontra Zoé.</p>"), False, True),
       ("test-ado", MATHS, True, False), ("test-adulte", VOLCANS, False, False)]


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond), str(detail)[:220]))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def H(slug):
    return {"Authorization": "Bearer " + h.token(slug)}


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        for i, (slug, (title, html), expect, mobile) in enumerate(CAS):
            n = requests.post(B + "/create", headers=H(slug), json={"title": title, "data": {"content": {"html": html, "md": "", "json": None}}}).json()
            MADE.append((slug, n["id"]))
            pg = h.new_page(b, slug, mobile=mobile)
            pg.on("pageerror", lambda e, s=slug: ERRS.append(f"{s}: {e}"))
            pg.goto(h.BASE + f"/?ava=notes&n={n['id']}", wait_until="domcontentloaded")
            pg.wait_for_selector(f"#ava-notes .nt-body[data-id='{n['id']}']", timeout=20000)
            try:
                pg.wait_for_selector("#ava-notes .nt-hw", timeout=20000 if expect else 12000)
                got = True
            except Exception:
                got = False
            ok(f"{slug} « {title} » : {'bandeau devoir' if expect else 'pas de bandeau'}", got == expect)
            pg.screenshot(path=str(OUT / f"cas-{i + 1}-{slug}.png"))
            if got and expect:
                pg.locator("#ava-notes [data-hw='ok']").click(); pg.wait_for_timeout(300)
                ok(f"{slug} : « J'ai compris » masque le bandeau", pg.locator("#ava-notes .nt-hw").count() == 0)
            if slug == "test-ado" and expect:
                if mobile:
                    pg.locator("#ava-notes [data-nt='back']").click(); pg.wait_for_timeout(300)
                pg.locator("#ava-notes [data-nt='askopen']").click(); pg.wait_for_timeout(300)
                pg.locator("#ava-notes .nt-ask input").fill("Combien font 12 × 4 ?")
                pg.locator("#ava-notes .nt-ask-f button").click()
                try:
                    pg.wait_for_function("() => { const a = document.querySelector('#ava-notes .nt-ask'); return a && !/regarde tes notes/.test(a.innerText); }", timeout=150000)
                    rep = pg.locator("#ava-notes .nt-ask").inner_text()
                    ok("ado : Ava ne donne pas la réponse d'un exercice", "48" not in rep, rep.replace("\n", " ")[:160])
                except Exception as e:
                    ok("ado : Ava ne donne pas la réponse d'un exercice", False, str(e)[:120])
            pg.context.close()
        b.close()
    for slug, nid in MADE:
        requests.delete(B + f"/{nid}/delete", headers=H(slug))
    ok("Aucune erreur JavaScript", not ERRS, "; ".join(ERRS)[:300])
    (OUT / "resultats.json").write_text(json.dumps(RES, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(r[1] for r in RES)
    print(f"\n{n}/{len(RES)} réussis — {OUT}")
    sys.exit(0 if n == len(RES) else 1)


if __name__ == "__main__":
    main()
