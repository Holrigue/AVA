"""Page Recherche d'Ava (mode Web façon moteur de recherche), étape 1 : barre, onglets, résultats, filtre selon l'âge.

Comptes de test seulement ; aucune donnée enregistrée. Usage :
  %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_recherche.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
import requests  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "recherche")
OUT.mkdir(parents=True, exist_ok=True)
RES, ERRS = [], []


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond), str(detail)[:200]))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def page(b, slug, mobile=False):
    pg = h.new_page(b, slug, mobile=mobile)
    pg.on("pageerror", lambda e: ERRS.append(f"{slug}: {e}"))
    return pg


def wait_results(pg, timeout=30000):
    pg.wait_for_selector("#ava-search .sr-res, #ava-search .sr-imgs a, #ava-search .sr-empty", timeout=timeout)
    pg.wait_for_timeout(800)


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        for mobile in (False, True):
            tag = "cellulaire" if mobile else "ordinateur"
            pg = page(b, "test-adulte", mobile)
            pg.goto(h.BASE + "/", wait_until="domcontentloaded"); pg.wait_for_timeout(4500)
            web = pg.locator("#ava-hello .ava-modes a[href='/?ava=recherche']")
            ok(f"{tag} : onglet Web vers la page Recherche", web.count() == 1)
            web.first.click(); pg.wait_for_timeout(2500)
            ok(f"{tag} : page d'accueil de la recherche", pg.locator("#ava-search.show .sr-land").count() == 1, pg.url.replace(h.BASE, ""))
            pg.screenshot(path=str(OUT / f"accueil-{tag}.png"))
            t = time.time()
            pg.locator("#ava-search .sr-box input").fill("comment réduire sa facture d'électricité en hiver")
            pg.locator("#ava-search .sr-box input").press("Enter")
            wait_results(pg)
            n = pg.locator("#ava-search .sr-res").count()
            ok(f"{tag} : résultats affichés", n >= 5, f"{n} résultats en {round(time.time() - t, 1)} s")
            ok(f"{tag} : adresse avec la requête", "q=" in pg.url and "ava=recherche" in pg.url, pg.url.replace(h.BASE, ""))
            ok(f"{tag} : filtre modéré (adulte)", pg.locator("#ava-search .sr-safe select").input_value() == "1")
            if not mobile:
                # Filtre réglable par un adulte (2026-12-18) : choix mémorisé, recherche relancée ; retour à modéré = clé retirée.
                pg.locator("#ava-search .sr-safe select").select_option("2"); wait_results(pg)
                ok("ordinateur : filtre strict choisi et mémorisé", pg.evaluate("localStorage.getItem('ava-sr-safe')") == "2" and pg.locator("#ava-search .sr-safe select").input_value() == "2")
                pg.locator("#ava-search .sr-safe select").select_option("1"); wait_results(pg)
                ok("ordinateur : retour au filtre modéré", pg.evaluate("localStorage.getItem('ava-sr-safe')") is None)
            ok(f"{tag} : liens externes sûrs", pg.evaluate("[...document.querySelectorAll('#ava-search .sr-res h3 a')].every(a => a.target === '_blank' && /noopener/.test(a.rel) && /noreferrer/.test(a.rel))"))
            ok(f"{tag} : aucun débordement", pg.evaluate("document.getElementById('ava-search').scrollWidth <= document.getElementById('ava-search').clientWidth + 1"))
            if mobile:
                ok("cellulaire : bouton Menu visible", pg.locator("#ava-search .sr-menu").is_visible())
            # Étape 2 : « Ava résume »
            try:
                pg.wait_for_selector("#ava-search .sr-ai .sr-ai-t p, #ava-search .sr-ai .sr-ai-t li", timeout=60000)
                t1 = time.time()
                pg.wait_for_function("() => /Résumé (en|indisponible)/.test(document.querySelector('#ava-search .sr-ai-st')?.innerText || '')", timeout=120000)
                txt = pg.locator("#ava-search .sr-ai-t").inner_text()
                st = pg.locator("#ava-search .sr-ai-st").inner_text()
                ok(f"{tag} : Ava résume rédigé", "Résumé en" in st and len(txt) > 60, st + " · " + txt[:120].replace("\n", " "))
                cites = pg.locator("#ava-search .sr-ai .sr-cite")
                ok(f"{tag} : renvois [n] vers les résultats", cites.count() >= 1, f"{cites.count()} renvois")
                if cites.count():
                    n = cites.first.get_attribute("data-c")
                    cites.first.click(); pg.wait_for_timeout(400)
                    ok(f"{tag} : un renvoi met le résultat en évidence", pg.locator(f"#ava-search .sr-res[data-n='{n}'].flash, #ava-search .sr-res[data-n='{n}'].hl").count() == 1)
                ok(f"{tag} : bouton Continuer avec Ava", pg.locator("#ava-search [data-ai='ask']").is_visible())
                pg.locator("#ava-search .sr-head").scroll_into_view_if_needed()
            except Exception as e:
                ok(f"{tag} : Ava résume rédigé", False, str(e)[:150])
            pg.screenshot(path=str(OUT / f"resultats-{tag}.png"))
            pg.locator("#ava-search [data-cat='images']").click()
            wait_results(pg)
            ok(f"{tag} : images chargées par la maison (data:)", pg.evaluate("(() => { const i = [...document.querySelectorAll('#ava-search .sr-imgs img')]; return i.length > 3 && i.every(x => x.src.startsWith('data:')); })()"))
            pg.screenshot(path=str(OUT / f"images-{tag}.png"))
            pg.go_back(); wait_results(pg)
            ok(f"{tag} : Précédent revient à Tout", pg.locator("#ava-search .sr-tabs [data-cat='general'].on").count() == 1)
            before = pg.locator("#ava-search .sr-res").count()
            pg.locator("#ava-search [data-sr='more']").click(); pg.wait_for_timeout(1500)
            ok(f"{tag} : Plus de résultats", pg.locator("#ava-search .sr-res").count() > before, f"{before} → {pg.locator('#ava-search .sr-res').count()}")
            pg.context.close()
        pg = page(b, "test-enfant", True)
        pg.goto(h.BASE + "/?ava=recherche&q=pourquoi%20les%20flocons%20de%20neige%20sont%20diff%C3%A9rents", wait_until="domcontentloaded")
        wait_results(pg, 40000)
        ok("enfant : recherche protégée", "protégée" in pg.locator("#ava-search .sr-meta").inner_text())
        ok("enfant : pas d'onglet Vidéos", pg.locator("#ava-search [data-cat='videos']").count() == 0)
        ok("enfant : aucun réglage du filtre", pg.locator("#ava-search .sr-safe").count() == 0)
        try:
            pg.wait_for_function("() => /Résumé (en|indisponible)/.test(document.querySelector('#ava-search .sr-ai-st')?.innerText || '')", timeout=120000)
            txt = pg.locator("#ava-search .sr-ai-t").inner_text()
            ok("enfant : résumé court et simple", 40 < len(txt) < 700 and " vous " not in f" {txt} ", txt[:160].replace("\n", " "))
        except Exception as e:
            ok("enfant : résumé court et simple", False, str(e)[:150])
        pg.screenshot(path=str(OUT / "enfant.png"))
        pg.context.close()
        b.close()
    # Relais : un enfant qui demande « désactivé » reste en strict ; un adulte obtient ce qu'il choisit, un ado reste au moins en modéré (plan famille, 2026-12-21)
    # (modéré par défaut). Ados réglables depuis le 2026-12-20.
    for slug, demande, attendu in (("test-enfant", 0, 2), ("test-ado", 0, 1), ("test-ado", 7, 1), ("test-adulte", 2, 2), ("test-adulte", 7, 1)):
        try:
            r = requests.post(h.BASE + "/api/chat/completions", headers={"Authorization": "Bearer " + h.token(slug)}, timeout=60,
                              json={"model": "ava_recherche", "stream": False, "messages": [{"role": "user", "content": json.dumps({"q": "chats", "cat": "general", "page": 1, "safe": demande})}]})
            d = json.loads(r.json()["choices"][0]["message"]["content"])
            ok(f"relais : {slug} demande {demande} → {attendu}", d.get("safe") == attendu, f"reçu {d.get('safe')}")
        except Exception as e:
            ok(f"relais : {slug} demande {demande} → {attendu}", False, str(e)[:150])
    ok("Aucune erreur JavaScript", not ERRS, "; ".join(ERRS))
    (OUT / "resultats.json").write_text(json.dumps(RES, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(r[1] for r in RES)
    print(f"\n{n}/{len(RES)} réussis — {OUT}")
    sys.exit(0 if n == len(RES) else 1)


if __name__ == "__main__":
    main()
