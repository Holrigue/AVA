"""Captures et GIF de démonstration d'Ava pour le README (comptes de test seulement, aucune donnée personnelle).

Filme chaque fonction avec Playwright (Edge installé), puis convertit les vidéos en GIF avec ffmpeg.
Les conversations et notes créées pour la démo sont supprimées à la fin. Usage :
  %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/demo_captures.py [scene ...]
Sortie : docs/demo/ (PNG + GIF).
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
import requests  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "demo"
TMP = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "demo")
OUT.mkdir(parents=True, exist_ok=True)
TMP.mkdir(parents=True, exist_ok=True)
FFMPEG = shutil.which("ffmpeg") or r"C:\ffmpeg\bin\ffmpeg.exe"


def api(slug, method, path, **kw):
    return requests.request(method, h.BASE + "/api/v1" + path, headers={"Authorization": "Bearer " + h.token(slug)}, timeout=30, **kw)


def ids(slug, kind):
    r = api(slug, "GET", "/chats/?page=1" if kind == "chats" else "/notes/")
    data = r.json() if r.ok else []
    data = data.get("items", data) if isinstance(data, dict) else data
    return {x["id"] for x in data}


def context(b, slug, mobile=False, video=None, extra=None):
    opts = dict(h.MOBILE if mobile else h.DESKTOP)
    if video:
        vp = opts["viewport"]
        opts.update(record_video_dir=str(TMP / video), record_video_size=vp)
    if mobile:
        opts["device_scale_factor"] = 2
    ctx = b.new_context(**opts, locale="fr-CA", color_scheme="dark")
    store = {"token": h.token(slug), "theme": "dark", "locale": "fr-CA", "ava-visite-off": "1", **(extra or {})}
    ctx.add_init_script("(() => { const s = %s; for (const k in s) localStorage.setItem(k, s[k]); })()" % json.dumps(store))
    return ctx


def gif(video_dir, name, width, speed=1.0, start=0.0, fps=12):
    vids = sorted((TMP / video_dir).glob("*.webm"), key=lambda p: p.stat().st_size, reverse=True)
    if not vids:
        print("   pas de vidéo pour", name); return
    src, dst = vids[0], OUT / f"{name}.gif"
    vf = (f"setpts=PTS/{speed},fps={fps},scale={width}:-1:flags=lanczos,split[a][b];"
          "[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-ss", str(start), "-i", str(src), "-vf", vf, "-loop", "0", str(dst)], check=True)
    print(f"   {dst.name} : {dst.stat().st_size // 1024} Ko")


def shot(pg, name):
    pg.mouse.move(2, 300)  # pas d'infobulle sur la capture
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(OUT / f"{name}.png"))
    print(f"   {name}.png")


def home(pg, path="/", wait=4500):
    pg.goto(h.BASE + path, wait_until="domcontentloaded")
    pg.wait_for_timeout(wait)


def type_slow(loc, text, delay=45):
    loc.click()
    loc.press_sequentially(text, delay=delay)


# ---------- scènes ----------

def s_accueil(b):
    ctx = context(b, "test-adulte"); pg = ctx.new_page()
    home(pg); shot(pg, "accueil-ordinateur")
    home(pg, "/?ava=travail"); shot(pg, "travail")
    ctx.close()
    ctx = context(b, "test-enfant", mobile=True); pg = ctx.new_page()
    home(pg); shot(pg, "enfant-cellulaire")
    ctx.close()


def s_conversation(b):
    ctx = context(b, "test-adulte", video="conv"); pg = ctx.new_page()
    home(pg, wait=3500)
    type_slow(pg.locator("#chat-input"), "Explique-moi la photosynthèse en trois phrases simples.")
    pg.wait_for_timeout(400)
    pg.locator("#send-message-button").first.click()
    pg.mouse.move(2, 300)
    h.wait_answer(pg)
    pg.wait_for_timeout(2500)
    shot(pg, "conversation")
    ctx.close()
    gif("conv", "conversation", 960, speed=1.6, start=2.5)


def s_recherche(b):
    ctx = context(b, "test-adulte", video="rech"); pg = ctx.new_page()
    home(pg, "/?ava=recherche", wait=3500)
    inp = pg.locator("#ava-search .sr-box input")
    type_slow(inp, "comment réduire sa facture d'électricité en hiver")
    inp.press("Enter")
    pg.wait_for_selector("#ava-search .sr-res", timeout=30000)
    pg.wait_for_timeout(9000)  # « Ava résume » s'écrit en direct
    try:  # la petite leçon du guide du numérique
        pg.wait_for_function("() => { const g = document.querySelector('#ava-search .sr-guide'); return g && !g.classList.contains('wait'); }", timeout=40000)
        pg.wait_for_timeout(1500)
    except Exception:
        print("   guide du numérique encore en préparation")
    shot(pg, "recherche")
    tab = pg.locator("#ava-search .sr-tabs button, #ava-search .sr-tabs a").filter(has_text="Images")
    if tab.count():
        tab.first.click(); pg.wait_for_timeout(4500)
        shot(pg, "recherche-images")
    ctx.close()
    gif("rech", "recherche", 960, speed=1.4, start=2.5)


def s_notes(b):
    ctx = context(b, "test-adulte", video="notes"); pg = ctx.new_page()
    home(pg, "/?ava=notes", wait=3500)
    shot(pg, "notes-carnet")
    new = pg.locator("#ava-notes button, #ava-notes a").filter(has_text="Nouvelle")
    if new.count():
        new.first.click(); pg.wait_for_timeout(1500)
        ed = pg.locator("#ava-notes [contenteditable='true']").last
        type_slow(ed, "Épicerie de la semaine : lait, pommes, pain, fromage, œufs, bananes", delay=35)
        pg.wait_for_timeout(2500)
        shot(pg, "notes")
    ctx.close()
    gif("notes", "notes", 960, speed=1.3, start=2.5)


def s_explique(b):
    ctx = context(b, "test-ado"); pg = ctx.new_page()
    home(pg, wait=3500)
    code = pg.locator("#ava-hello .ava-modes a").filter(has_text="Code")
    if code.count():
        code.first.click(); pg.wait_for_timeout(2000)
    h.send(pg, "Écris une petite fonction Python qui dit si un nombre est pair.")
    h.wait_answer(pg)
    try:
        pg.wait_for_function("() => { const b = document.querySelector('#ava-ex .ex-body'); return b && b.textContent.length > 150 && !/prépare son explication/.test(b.textContent); }", timeout=120000)
        pg.wait_for_timeout(4000)
    except Exception:
        print("   explication non affichée")
    shot(pg, "ava-explique")
    ctx.close()


def s_cellulaire(b):
    ctx = context(b, "test-adulte", mobile=True, video="mob"); pg = ctx.new_page()
    home(pg, wait=4000)
    pg.wait_for_timeout(1200)
    shot(pg, "accueil-cellulaire")
    menu = pg.locator("#sidebar-toggle-button, #ava-mnav").first
    menu.tap(); pg.wait_for_timeout(1800)
    shot(pg, "menu-cellulaire")
    pg.keyboard.press("Escape"); pg.wait_for_timeout(600)
    if pg.locator("html.ava-drawer-open").count():
        menu.tap(); pg.wait_for_timeout(800)
    home(pg, "/?ava=recherche", wait=2500)
    inp = pg.locator("#ava-search .sr-box input")
    type_slow(inp, "météo Montréal fin de semaine")
    inp.press("Enter")
    pg.wait_for_selector("#ava-search .sr-res", timeout=30000)
    pg.wait_for_timeout(6000)
    ctx.close()
    gif("mob", "cellulaire", 360, speed=1.4, start=2.0)


SCENES = {"accueil": s_accueil, "conversation": s_conversation, "recherche": s_recherche,
          "notes": s_notes, "explique": s_explique, "cellulaire": s_cellulaire}


def main():
    wanted = sys.argv[1:] or list(SCENES)
    before = {s: (ids(s, "chats"), ids(s, "notes")) for s in ("test-adulte", "test-ado", "test-enfant")}
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="msedge")
            for name in wanted:
                print("==", name)
                try:
                    SCENES[name](b)
                except Exception as e:  # une scène ratée n'arrête pas les autres
                    print("   ÉCHEC", name, str(e)[:200])
            b.close()
    finally:
        for s, (c0, n0) in before.items():
            for cid in ids(s, "chats") - c0:
                api(s, "DELETE", f"/chats/{cid}")
            for nid in ids(s, "notes") - n0:
                api(s, "DELETE", f"/notes/{nid}/delete")
        print("Nettoyage fait. Sortie :", OUT)


if __name__ == "__main__":
    main()
