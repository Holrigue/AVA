"""Notes d'Ava, étape 3 : Ava organise (titre et étiquettes, mettre en forme SANS changer un mot, trier, résumé, demander à Ava).

Comptes de test seulement ; notes supprimées à la fin. La garantie « aucun mot changé » est vérifiée sur la note enregistrée.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_notes_ava.py
"""
import json
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "notes-ava")
OUT.mkdir(parents=True, exist_ok=True)
RES, ERRS, MADE = [], [], []
B = h.BASE + "/api/v1/notes"


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond), str(detail)[:220]))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def H(slug):
    return {"Authorization": "Bearer " + h.token(slug)}


def words(t):
    return " ".join(re.findall(r"[^\W_]+", (t or "").lower()))


def make(slug, title, html, md):
    n = requests.post(B + "/create", headers=H(slug), json={"title": title, "data": {"content": {"html": html, "md": md, "json": None}}}).json()
    MADE.append((slug, n["id"]))
    return n["id"]


def open_note(b, slug, nid):
    pg = h.new_page(b, slug)
    pg.on("pageerror", lambda e: ERRS.append(f"{slug}: {e}"))
    pg.goto(h.BASE + f"/?ava=notes&n={nid}", wait_until="domcontentloaded")
    pg.wait_for_selector(f"#ava-notes .nt-body[data-id='{nid}']", timeout=20000); pg.wait_for_timeout(800)
    return pg


def ava(pg, action):
    pg.locator("#ava-notes [data-nt='av']").first.click(); pg.wait_for_timeout(300)
    pg.locator(f"#ava-notes .nt-av-pop [data-av='{action}']").click()


def main():
    reunion_html = "<p>à demander</p><p>projet de sciences date de remise et matériel. aide aux devoirs le mardi. sortie de février cout et autorisation</p><p>notes rencontre</p><p>Léa participe beaucoup, se décourage vite en maths. prochaine rencontre en mars, ressources par courriel</p>"
    nid = make("test-adulte", "Sans titre", reunion_html, "à demander\n\nprojet de sciences…")
    liste = make("test-adulte", "Courses", '<ul class="ck"><li data-checked="false">fromage</li><li data-checked="false">pommes</li><li data-checked="false">pâtes</li><li data-checked="false">lait</li><li data-checked="false">bananes</li></ul>', "- [ ] fromage")
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        pg = open_note(b, "test-adulte", nid)
        # 1. Titre et étiquettes
        ava(pg, "titre")
        try:
            pg.wait_for_selector("#ava-notes [data-sugt]", timeout=90000)
            sug = pg.locator("#ava-notes [data-sugt]").inner_text()
            pg.locator("#ava-notes [data-sugt]").click(); pg.wait_for_timeout(300)
            tag = pg.locator("#ava-notes [data-sugtag]").first
            tname = tag.get_attribute("data-sugtag") if tag.count() else None
            if tname:
                tag.click(); pg.wait_for_timeout(1200)
            pg.wait_for_timeout(1500)
            n = requests.get(B + f"/{nid}", headers=H("test-adulte")).json()
            tags = [t["name"] for t in requests.get(B + f"/{nid}/tags", headers=H("test-adulte")).json()]
            ok("Titre proposé puis accepté", n["title"] not in ("", "Sans titre"), f"{sug} → « {n['title']} »")
            ok("Étiquette proposée puis ajoutée", bool(tname) and tname in tags, tags)
        except Exception as e:
            ok("Titre et étiquettes", False, str(e)[:150])
        pg.screenshot(path=str(OUT / "titre-etiquettes.png"))
        # 2. Mettre en forme : aucun mot changé (vérifié sur la note enregistrée)
        avant = words(requests.get(B + f"/{nid}", headers=H("test-adulte")).json()["data"]["content"]["md"].replace("*", ""))
        ava(pg, "forme")
        try:
            pg.wait_for_function("() => document.querySelector('#ava-notes .nt-preview') || /mettre en forme sans changer|pas pu/.test(document.querySelector('#ava-notes .nt-meta')?.innerText || '')", timeout=150000)
            if pg.locator("#ava-notes .nt-preview").count():
                pg.screenshot(path=str(OUT / "mettre-en-forme-apercu.png"), full_page=True)
                vu = pg.locator("#ava-notes .nt-body").inner_html()
                ok("Mettre en forme : l'aperçu montre la nouvelle mise en page", any(x in vu for x in ("<h2", "<ul", "callout", "<h3", "<ol")), vu[:120])
                pg.locator("#ava-notes [data-nt='keep']").click(); pg.wait_for_timeout(2500)
                c = requests.get(B + f"/{nid}", headers=H("test-adulte")).json()["data"]["content"]
                apres = words(c["md"].replace("*", "").replace("[ ]", "").replace("[x]", ""))
                ok("Mettre en forme : aucun mot changé (vérifié)", apres == avant, "" if apres == avant else f"avant={avant[:80]} | après={apres[:80]}")
                ok("Mettre en forme : structure ajoutée", any(t in c["html"] for t in ("<h2", "<h3", "<ul", "<ol", "callout")), c["html"][:120])
            else:
                ok("Mettre en forme : refus propre si les mots changeaient (rien modifié)", words(requests.get(B + f"/{nid}", headers=H("test-adulte")).json()["data"]["content"]["md"].replace("*", "")) == avant,
                   pg.locator("#ava-notes .nt-meta").inner_text()[:120])
        except Exception as e:
            ok("Mettre en forme", False, str(e)[:150])
        # 3. Résumé et tâches (adulte), à côté de la note
        ava(pg, "resume")
        try:
            pg.wait_for_selector("#ava-notes .nt-aside", timeout=150000)
            ok("Résumé à côté de la note", len(pg.locator("#ava-notes .nt-aside").inner_text()) > 40, pg.locator("#ava-notes .nt-aside").inner_text()[:140].replace("\n", " "))
            c = requests.get(B + f"/{nid}", headers=H("test-adulte")).json()["data"]["content"]["md"]
            ok("Le résumé n'est pas écrit dans la note", "Résumé" not in c)
        except Exception as e:
            ok("Résumé à côté de la note", False, str(e)[:150])
        pg.screenshot(path=str(OUT / "resume.png"), full_page=True)
        pg.context.close()
        # 4. Trier une liste : mêmes éléments
        pg = open_note(b, "test-adulte", liste)
        ava(pg, "trier")
        try:
            pg.wait_for_function("() => /triée|pas pu trier/.test(document.querySelector('#ava-notes .nt-meta')?.innerText || '')", timeout=90000)
            pg.wait_for_timeout(1800)
            md = requests.get(B + f"/{liste}", headers=H("test-adulte")).json()["data"]["content"]["md"]
            items = sorted(re.findall(r"- \[ \] (.+)", md))
            ok("Trier : mêmes éléments", items == sorted(["fromage", "pommes", "pâtes", "lait", "bananes"]), md.replace("\n", " | "))
        except Exception as e:
            ok("Trier la liste", False, str(e)[:150])
        # 5. Demander à Ava sur mes notes (carnet)
        pg.locator("#ava-notes [data-nt='askopen']").click(); pg.wait_for_timeout(300)
        pg.locator("#ava-notes .nt-ask input").fill("Quand est la prochaine rencontre ?")
        pg.locator("#ava-notes .nt-ask-f button").click()
        try:
            pg.wait_for_function("() => { const a = document.querySelector('#ava-notes .nt-ask'); return a && !/regarde tes notes/.test(a.innerText); }", timeout=150000)
            txt = pg.locator("#ava-notes .nt-ask").inner_text()
            ok("Demander à Ava : réponse tirée des notes", "mars" in txt.lower(), txt.replace("\n", " ")[:160])
            ok("Demander à Ava : note citée", pg.locator(f"#ava-notes .nt-ask-n [data-id='{nid}']").count() == 1)
        except Exception as e:
            ok("Demander à Ava", False, str(e)[:150])
        pg.screenshot(path=str(OUT / "demander.png"))
        pg.context.close()
        # 6. Enfant : menu réduit (pas de questions sur les notes ni de résumé)
        kid = make("test-enfant", "Mon histoire", "<p>Il était une fois un dragon</p>", "Il était une fois un dragon")
        pg = open_note(b, "test-enfant", kid)
        pg.locator("#ava-notes [data-nt='av']").first.click(); pg.wait_for_timeout(300)
        acts = pg.evaluate("[...document.querySelectorAll('#ava-notes .nt-av-pop [data-av]')].map(b => b.dataset.av)")
        ok("Enfant : menu Ava réduit", "question" not in acts and "resume" not in acts and "forme" in acts, acts)
        ok("Enfant : rappel « c'est toi qui écris »", "toi qui écris" in pg.locator("#ava-notes .nt-av-pop").inner_text())
        pg.screenshot(path=str(OUT / "enfant-menu.png"))
        pg.context.close()
        b.close()
    for slug, i in MADE:
        requests.delete(B + f"/{i}/delete", headers=H(slug))
    ok("Aucune erreur JavaScript", not ERRS, "; ".join(ERRS)[:300])
    (OUT / "resultats.json").write_text(json.dumps(RES, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(r[1] for r in RES)
    print(f"\n{n}/{len(RES)} réussis — {OUT}")
    sys.exit(0 if n == len(RES) else 1)


if __name__ == "__main__":
    main()
