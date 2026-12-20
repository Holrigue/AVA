#!/usr/bin/env python3
"""Tests de « Ava t'explique » dans l'interface réelle, connectée (ordinateur et cellulaire, 3 profils d'âge).

Lancer : "%LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe" tests/ui/test_ava_explique.py [ronde ...]
Rondes : bureau, mobile, reglages, mobile2 (par défaut : toutes). Captures et rapport : %LOCALAPPDATA%\\Ava\\tests-ui\\<date>\\.
Comptes : test-adulte / test-ado / test-enfant (scripts/owui_comptes_test.py). Leurs conversations de test restent dans
leurs comptes (aucun lien avec ceux de la famille).
"""
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from harness import BASE, new_page, send  # noqa: E402

OUT = Path(os.environ["LOCALAPPDATA"]) / "Ava" / "tests-ui" / datetime.now().strftime("%Y-%m-%d_%H%M")
OUT.mkdir(parents=True, exist_ok=True)
Q_API = "Je veux que mon app de recettes propose des soupers avec ce qui reste dans le frigo. Tu peux brancher ça avec une API de recettes?"
Q_JEU = "Fais-moi un petit jeu en HTML où un chat attrape des poissons qui tombent."
Q_GIT = "C'est quoi Git et comment je sauvegarde mon projet dessus?"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"test": name, "ok": bool(ok), "detail": detail})
    print(("  OK   " if ok else "  ÉCHEC ") + name + (f" — {detail}" if detail else ""))
    return ok


def wait_done(pg, timeout=300):
    """Fin de la génération : plus de bouton d'arrêt et le texte du dernier message ne bouge plus."""
    t0, last, stable = time.time(), None, 0
    while time.time() - t0 < timeout:
        time.sleep(1.5)
        gen = pg.evaluate("!!document.querySelector('#stop-response-button, button[aria-label=\"Stop\"], button[aria-label=\"Arrêter\"]')")
        txt = pg.evaluate("(() => { const a=[...document.querySelectorAll('.chat-assistant')].pop(); return a ? a.innerText.length : 0; })()")
        stable = stable + 1 if (txt == last and txt > 0 and not gen) else 0
        last = txt
        if stable >= 2:
            return round(time.time() - t0, 1)
    return None


def explanation(pg, mobile, timeout=180):
    sel = ".ava-ex-card .ex-body" if mobile else "#ava-ex .ex-body"
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = pg.evaluate(f"""(() => {{ const b=[...document.querySelectorAll('{sel}')].pop(); if(!b) return null;
            return {{ text: b.innerText, h4: b.querySelectorAll('h4').length, wait: !!b.querySelector('.ex-wait'),
              retry: !!b.querySelector('.ex-retry'), tech: !!b.querySelector('.ex-tech'), mission: !!b.querySelector('.ex-mission'),
              reflex: !!b.querySelector('.ex-reflex'), chips: b.querySelectorAll('.ex-chips span').length }}; }})()""")
        if st and (st["h4"] or st["retry"]):
            st["secs"] = round(time.time() - t0, 1)
            return st
        time.sleep(1)
    return None


def scenario(browser, slug, question, mobile, tag, storage=None):
    print(f"\n== {tag} : {slug} · {'cellulaire' if mobile else 'ordinateur'} ==")
    pg = new_page(browser, slug, mobile=mobile, extra_storage=storage)
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto(BASE + "/?model=ava-famille-code")
    pg.wait_for_selector("#chat-input", timeout=60000)
    time.sleep(1.5)
    send(pg, question)
    ans = wait_done(pg)
    check(f"{tag} : réponse reçue", ans is not None, f"{ans} s")
    ex = explanation(pg, mobile)
    ok = check(f"{tag} : explication affichée", ex and ex["h4"] > 0, f"{ex and ex['secs']} s après la réponse")
    shot = OUT / f"{tag}.png"
    pg.screenshot(path=str(shot), full_page=False)
    if ok and mobile:  # capture centrée sur la carte
        pg.locator(".ava-ex-card").last.scroll_into_view_if_needed()
        time.sleep(0.5)
        pg.screenshot(path=str(OUT / f"{tag}-carte.png"))
    check(f"{tag} : aucune erreur JavaScript", not errs, "; ".join(errs[:3]))
    rec = {"tag": tag, "slug": slug, "mobile": mobile, "question": question, "answer_s": ans, "explication": ex, "url": pg.url}
    return pg, rec


def profile_checks(tag, slug, pg, ex, mobile):
    if not ex:
        return
    root = ".ava-ex-card" if mobile else "#ava-ex"
    has_toggle = pg.evaluate(f"!!document.querySelector('{root} .ex-tog')")
    if slug == "test-adulte":
        check(f"{tag} : interrupteur « Toujours m'expliquer » présent (adulte)", has_toggle)
    else:
        check(f"{tag} : pas d'interrupteur pour {slug} (le parent décide)", not has_toggle)
    if slug == "test-ado":
        check(f"{tag} : encadré « Pour vrai » (ado)", ex["tech"])
    if slug != "test-adulte":
        check(f"{tag} : défi / mission ({slug})", ex["mission"])
    if slug == "test-enfant":
        t = ex["text"].lower()
        check(f"{tag} : enfant renvoyé vers un parent si clé/compte", ("parent" in t or "papa" in t or "maman" in t or "adulte" in t) or "clé" not in t,
              "mentionne un parent" if "parent" in t or "papa" in t or "maman" in t else "pas de clé évoquée")


def ronde_bureau(b, log):
    for slug in ["test-adulte", "test-ado", "test-enfant"]:
        pg, rec = scenario(b, slug, Q_API, False, f"bureau-{slug}")
        profile_checks(rec["tag"], slug, pg, rec["explication"], False)
        log.append(rec)
        pg.context.close()


def ronde_mobile(b, log):
    for slug in ["test-enfant", "test-ado", "test-adulte"]:
        pg, rec = scenario(b, slug, Q_JEU, True, f"mobile-{slug}")
        profile_checks(rec["tag"], slug, pg, rec["explication"], True)
        # Le panneau latéral ne doit jamais apparaître sur cellulaire
        check(f"{rec['tag']} : pas de panneau latéral sur cellulaire", not pg.evaluate("!!document.getElementById('ava-ex')"))
        # Replier / rouvrir la carte
        if rec["explication"]:
            pg.locator(".ava-ex-card summary").last.click()
            time.sleep(0.4)
            check(f"{rec['tag']} : la carte se replie", not pg.evaluate("[...document.querySelectorAll('.ava-ex-card')].pop().open"))
        log.append(rec)
        pg.context.close()


def ronde_reglages(b, log):
    # Adulte, ordinateur : niveaux, fermeture, interrupteur désactivé
    pg, rec = scenario(b, "test-adulte", Q_GIT, False, "reglages-adulte")
    log.append(rec)
    if rec["explication"]:
        before = rec["explication"]["text"]
        pg.click("#ava-ex [data-lv='simple']")
        ex2 = None
        t0 = time.time()
        while time.time() - t0 < 180:
            time.sleep(1)
            st = pg.evaluate("(() => { const b=document.querySelector('#ava-ex .ex-body'); return b ? {t:b.innerText, w:!!b.querySelector('.ex-wait')} : null; })()")
            if st and not st["w"] and st["t"] != before:
                ex2 = st["t"]
                break
        check("reglages : « Plus simple » régénère une explication", ex2 is not None, f"{len(before)} → {len(ex2 or '')} caractères")
        log.append({"tag": "reglages-adulte-simple", "texte": ex2})
        pg.screenshot(path=str(OUT / "reglages-adulte-simple.png"))
        pg.click("#ava-ex .ex-x")
        time.sleep(0.6)
        check("reglages : ✕ ferme le panneau", not pg.evaluate("!!document.getElementById('ava-ex')"))
        check("reglages : la pastille reste sous la réponse", pg.evaluate("!!document.querySelector('.ava-ex-chip')"))
        pg.locator(".ava-ex-chip").last.click()
        time.sleep(0.6)
        check("reglages : la pastille rouvre le panneau", pg.evaluate("!!document.getElementById('ava-ex')"))
        # Désactiver « Toujours m'expliquer » puis poser une autre question : pas d'explication automatique
        pg.click("#ava-ex .ex-tog .sw")
        time.sleep(0.5)
        check("reglages : préférence enregistrée (off)", pg.evaluate("localStorage.getItem('ava-explique') === 'off'"))
        send(pg, "Et comment je fais un commit avec un message clair?")
        wait_done(pg)
        time.sleep(8)
        n_auto = pg.evaluate("(() => { const s=[...document.querySelectorAll('.ava-ex-slot')].pop(); return s ? s.innerText : ''; })()")
        check("reglages : désactivé → seulement le bouton à la demande", "Ava t'explique" in n_auto and not pg.evaluate("!!document.querySelector('.ava-ex-slot:last-of-type .ex-body')"), n_auto[:60])
        pg.locator(".ava-ex-chip").last.click()
        ex3 = explanation(pg, False)
        check("reglages : le bouton à la demande génère l'explication", ex3 and ex3["h4"] > 0, f"{ex3 and ex3['secs']} s")
        pg.screenshot(path=str(OUT / "reglages-adulte-demande.png"))
        # Recharger la page : l'explication vient du cache, sans nouvelle demande
        n_req = []
        pg.on("request", lambda r: "/api/chat/completions" in r.url and n_req.append(r.url))
        pg.evaluate("localStorage.removeItem('ava-explique')")
        pg.reload()
        pg.wait_for_selector("#messages-container", timeout=60000)
        time.sleep(6)
        check("reglages : rechargement → explication en cache, aucune nouvelle demande", not n_req and pg.evaluate("!!document.querySelector('#ava-ex .ex-body h4')"), f"{len(n_req)} demande(s)")
    pg.context.close()


def ronde_mobile2(b, log):
    pg, rec = scenario(b, "test-ado", Q_GIT, True, "mobile2-ado-git")
    profile_checks(rec["tag"], "test-ado", pg, rec["explication"], True)
    log.append(rec)
    pg.context.close()
    pg, rec = scenario(b, "test-enfant", Q_API, False, "bureau2-enfant-api")
    profile_checks(rec["tag"], "test-enfant", pg, rec["explication"], False)
    log.append(rec)
    pg.context.close()


def main():
    rondes = sys.argv[1:] or ["bureau", "mobile", "reglages", "mobile2"]
    log = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        for r in rondes:
            globals()["ronde_" + r](b, log)
        b.close()
    ok = sum(r["ok"] for r in RESULTS)
    (OUT / "rapport.json").write_text(json.dumps({"resultats": RESULTS, "scenarios": log}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{ok}/{len(RESULTS)} vérifications réussies · captures et rapport : {OUT}")


if __name__ == "__main__":
    main()
