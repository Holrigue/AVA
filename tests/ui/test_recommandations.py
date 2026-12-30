"""Vérifie les recommandations de l'audit du 2026-12-16 appliquées à l'habillage (comptes de test seulement).

- Travail (R5, M1) : l'accueil /?ava=travail ; une conversation envoyée de là est rangée dans le dossier Travail, s'ouvre en /c/…,
  sans vue à onglets, et le bouton Menu reste visible sur cellulaire. Ado et enfant : pas de Travail.
- R7 ordre du rail ; R8 tutoiement ; R9 Réglages enfant ; R12 version de l'habillage ; M3 téléphone à l'horizontale ;
  M6 zoom permis ; aucune erreur JavaScript.
Les conversations créées par le test sont supprimées à la fin.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_recommandations.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "recommandations")
OUT.mkdir(parents=True, exist_ok=True)
RES, ERRS, CREATED = [], [], []


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond), detail))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def page(b, slug, mobile=False, size=None):
    pg = h.new_page(b, slug, mobile=mobile)
    if size:
        pg.set_viewport_size(size)
    pg.on("pageerror", lambda e: ERRS.append(f"{slug}: {e}"))
    return pg


def go(pg, path, wait=4500):
    pg.goto(h.BASE + path, wait_until="domcontentloaded")
    pg.wait_for_timeout(wait)


def api(pg, path, method="GET"):
    return pg.evaluate("""async ([p, m]) => { const r = await fetch('/api/v1' + p, { method: m, headers: { Authorization: 'Bearer ' + localStorage.token } });
      return r.ok ? r.json() : null; }""", [path, method])


MENU_JS = """() => [...document.querySelectorAll('#ava-mnav, #sidebar-toggle-button, #ava-tabs-menu')].some(e => { if (e.closest('#sidebar')) return false;
  const r = e.getBoundingClientRect(); if (r.width < 1) return false; const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return !!t && (t === e || e.contains(t) || !!t.closest('[data-sonner-toast], [data-sonner-toaster]')); })"""


def travail(b, mobile):
    tag = "cellulaire" if mobile else "ordinateur"
    pg = page(b, "test-adulte", mobile=mobile)
    go(pg, "/?ava=travail", 6000)
    pg.wait_for_selector("#ava-hello .ava-modes a.on[href='/?ava=travail']", timeout=15000)
    ok(f"Travail {tag} : reste sur l'accueil", pg.url.endswith("/?ava=travail"), pg.url.replace(h.BASE, ""))
    ok(f"Travail {tag} : titre « Travail »", pg.locator("#ava-hello .ava-hello-t", has_text="Travail").count() == 1)
    ok(f"Travail {tag} : onglet Travail actif", pg.locator("#ava-hello .ava-modes a.on[href='/?ava=travail']").count() == 1)
    pg.screenshot(path=str(OUT / f"travail-accueil-{tag}.png"))
    pg.wait_for_timeout(1500)
    h.send(pg, "Réponds seulement : bonjour.")
    try:
        pg.wait_for_url("**/c/**", timeout=60000)
    except Exception:
        pass
    pg.wait_for_timeout(2500)
    cid = pg.url.split("/c/")[-1].split("?")[0] if "/c/" in pg.url else None
    ok(f"Travail {tag} : conversation ouverte en /c/…", bool(cid), pg.url.replace(h.BASE, ""))
    tabs = pg.locator(".panel-tab-strip").count()
    ok(f"Travail {tag} : pas de vue à onglets de dossier", not (mobile and tabs and pg.locator(".panel-tab-strip").first.is_visible()))
    if mobile:
        ok("Travail cellulaire : bouton Menu visible", pg.evaluate(MENU_JS))
    try:
        pg.wait_for_selector("#stop-response-button", state="detached", timeout=180000)
    except Exception:
        pass
    pg.wait_for_timeout(2000)
    pg.screenshot(path=str(OUT / f"travail-conversation-{tag}.png"))
    if cid:
        CREATED.append(("test-adulte", cid))
        for _ in range(15):
            c = api(pg, f"/chats/{cid}")
            if ((c or {}).get("title") or "") not in ("", "New Chat", "Nouvelle conversation"):
                break
            pg.wait_for_timeout(2000)
        folders = api(pg, "/folders/") or []
        work = [f["id"] for f in folders if (f.get("name") or "").strip().lower() == "travail"]
        ok(f"Travail {tag} : conversation rangée dans le dossier Travail", c and c.get("folder_id") in work, str(c and c.get("folder_id")))
        title = (c or {}).get("title") or (c or {}).get("chat", {}).get("title", "")
        ok(f"Travail {tag} : titre généré", title and title not in ("Nouvelle conversation", "New Chat"), title)
    pg.context.close()


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        # Ordinateur : rail, tutoiement, version, zoom
        pg = page(b, "test-adulte")
        go(pg, "/")
        order = pg.evaluate("""() => [...document.querySelectorAll('#ava-rail a.item[data-i]')].filter(a => getComputedStyle(a).display !== 'none')
          .sort((a, b) => (+getComputedStyle(a).order) - (+getComputedStyle(b).order)).map(a => a.getAttribute('aria-label'))""")
        ok("R7 : ordre du rail Ava, Web, Code, Travail", order[:4] == ["Nouvelle conversation (Ava)", "Web", "Ava – Code", "Travail"], str(order[:4]))
        ok("R12 : habillage versionné par empreinte", pg.evaluate("[...document.scripts].some(s => /ava-ui\\.js\\?v=[0-9a-f]{12}$/.test(s.src))"))
        ok("R8 : aucun « vous aider »", "vous aider" not in pg.evaluate("document.body.innerText"))
        pg.context.close()
        travail(b, mobile=False)
        travail(b, mobile=True)
        # Ado et enfant : pas de Travail
        for slug in ("test-ado", "test-enfant"):
            pg = page(b, slug, mobile=True)
            go(pg, "/?ava=travail", 6000)
            ok(f"{slug} : pas de mode Travail", pg.locator("#ava-hello .ava-modes a[href='/?ava=travail']").count() == 0 and not pg.url.endswith("ava=travail"), pg.url.replace(h.BASE, ""))
            pg.context.close()
        # Enfant : Réglages épurés
        pg = page(b, "test-enfant")
        go(pg, "/settings/preferences", 5000)
        txt = pg.evaluate("document.body.innerText")
        ok("R9 : enfant sans « Retour haptique »", "Retour haptique" not in txt)
        ok("R9 : enfant sans onglet Clavier", pg.evaluate("![...document.querySelectorAll('[role=tab]')].some(t => t.innerText.trim() === 'Clavier' && t.getBoundingClientRect().width > 0)"))
        pg.context.close()
        # Cellulaire : zoom permis ; téléphone à l'horizontale
        pg = page(b, "test-adulte", mobile=True)
        go(pg, "/")
        ok("M6 : zoom à deux doigts permis", "maximum-scale" not in pg.evaluate("document.querySelector('meta[name=viewport]').content"))
        # Pièce jointe retirée avant l'envoi (2026-12-19) : bouton visible sans survol, et il fonctionne au doigt
        pj = OUT / "piece-jointe.txt"
        pj.write_text("test", encoding="utf-8")
        pg.locator("input[type=file]").first.set_input_files(str(pj))
        pg.wait_for_timeout(3000)
        rm = pg.locator('button[aria-label="Retirer le fichier"]')
        ok("Pièce jointe : bouton Retirer visible sur cellulaire", rm.count() == 1 and rm.first.evaluate("b => getComputedStyle(b).opacity") == "1")
        if rm.count():
            rm.first.tap()
            pg.wait_for_timeout(800)
        ok("Pièce jointe : retirée au toucher", pg.locator('button[aria-label="Retirer le fichier"]').count() == 0)
        pg.set_viewport_size({"width": 844, "height": 390})
        pg.wait_for_timeout(2500)
        ok("M3 : horizontale sans rail d'ordinateur", not pg.locator("#ava-rail .rail-logo").is_visible())
        ok("M3 : horizontale avec un bouton Menu", pg.evaluate(MENU_JS))
        pg.screenshot(path=str(OUT / "paysage.png"))
        pg.set_viewport_size({"width": 844, "height": 214})  # clavier virtuel ouvert (55 % de la hauteur)
        pg.wait_for_timeout(1500)
        vis = pg.evaluate("() => { const e = document.querySelector('#chat-input'); if (!e) return false; const r = e.getBoundingClientRect(); return r.height > 0 && r.top >= 0 && r.bottom <= innerHeight; }")
        ok("M3 : horizontale, clavier ouvert : zone de texte visible", vis)
        ok("M3 : un seul bouton Menu", pg.evaluate("[...document.querySelectorAll('#ava-mnav, #sidebar-toggle-button, #ava-tabs-menu')].filter(e => !e.closest('#sidebar') && e.getBoundingClientRect().width > 0).length") == 1)
        pg.screenshot(path=str(OUT / "paysage-clavier.png"))
        # nettoyage
        for slug, cid in CREATED:
            pg.evaluate("""async (id) => fetch('/api/v1/chats/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + localStorage.token } })""", cid)
        pg.context.close()
        b.close()
    ok("Aucune erreur JavaScript", not ERRS, "; ".join(ERRS)[:300])
    (OUT / "resultats.json").write_text(json.dumps({"res": RES, "errs": ERRS}, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(1 for r in RES if r[1])
    print(f"\n{n}/{len(RES)} réussis — {OUT}")
    sys.exit(0 if n == len(RES) else 1)


if __name__ == "__main__":
    main()
