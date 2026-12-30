"""Suggestions sous une réponse : un clic met la phrase au complet dans la zone de texte, sans l'envoyer.

Une conversation fabriquée (aucun appel au modèle) est ouverte dans le vrai navigateur, avec un compte d'adulte et un
compte d'enfant, à l'ordinateur et au cellulaire. Tout envoi au modèle est intercepté et compté, jamais transmis.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_suggestions_suite.py
"""
import re
import sys
import time
import uuid

import harness as h
import requests
from playwright.sync_api import sync_playwright

ok_n = ko_n = 0
SUITES = ["Peux-tu me donner un exemple concret avec trois étapes faciles à suivre à la maison, s'il te plaît, sans matériel spécial ?",
          "Explique-moi la deuxième étape plus simplement."]


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:260]})" if detail != "" and not cond else ""), flush=True)


def conversation(jeton, suites=SUITES):
    u, a, t = str(uuid.uuid4()), str(uuid.uuid4()), int(time.time())
    msgs = [{"id": u, "parentId": None, "childrenIds": [a], "role": "user", "content": "Une question d'essai", "timestamp": t, "models": ["ava-famille"]},
            {"id": a, "parentId": u, "childrenIds": [], "role": "assistant", "content": "Une réponse d'essai.", "timestamp": t,
             "model": "ava-famille", "done": True, "followUps": suites}]
    chat = {"title": "Essai des suggestions", "models": ["ava-famille"], "messages": msgs, "history": {"messages": {m["id"]: m for m in msgs}, "currentId": a}}
    r = requests.post(h.BASE + "/api/v1/chats/new", headers={"Authorization": "Bearer " + jeton}, json={"chat": chat}, timeout=30)
    r.raise_for_status()
    return r.json()["id"], u, a


def reglages(jeton, ui=None):
    """Réglages d'interface enregistrés par la personne (bruts, sans valeurs par défaut) ; avec ui : les remplace."""
    e = {"Authorization": "Bearer " + jeton}
    if ui is not None:
        requests.post(h.BASE + "/api/v1/users/user/settings/update", headers=e, json={"ui": ui}, timeout=30).raise_for_status()
    return ((requests.get(h.BASE + "/api/v1/users/user/settings?raw=true", headers=e, timeout=30).json() or {}).get("ui")) or {}


def choix_personnel(b, slug="test-adulte"):
    """Une personne qui préfère l'envoi direct garde son choix (réglage remis comme avant à la fin)."""
    jeton = h.token(slug)
    avant = reglages(jeton)
    cid, cid_u, rep = conversation(jeton)
    pg = h.new_page(b, slug)
    envois = []
    pg.route(re.compile(r"/api/chat/completions"), lambda r: (envois.append(1), r.abort()))
    try:
        ok("choix personnel enregistré : envoi direct", reglages(jeton, {**avant, "insertFollowUpPrompt": False}).get("insertFollowUpPrompt") is False)
        pg.goto(h.BASE + f"/c/{cid}", wait_until="domcontentloaded")
        pg.locator(f"#message-{rep} button", has_text=SUITES[0][:30]).first.click(timeout=60000)
        pg.wait_for_timeout(1500)
        ok("choix personnel respecté : la suggestion part tout de suite", len(envois) == 1, len(envois))
    finally:
        pg.context.close()
        reglages(jeton, avant)
        if "insertFollowUpPrompt" not in avant and "insertFollowUpPrompt" in reglages(jeton):
            reglages(jeton, {**avant, "insertFollowUpPrompt": True})  # le serveur fusionne : on remet au moins le comportement d'Ava
        ok("réglage du compte d'essai remis", reglages(jeton).get("insertFollowUpPrompt") in (None, True), reglages(jeton))
        requests.delete(h.BASE + f"/api/v1/chats/{cid}", headers={"Authorization": "Bearer " + jeton}, timeout=30)


RATEES = ["Je peux te fournir les instructions détaillées pour accéder au code si tu veux.", "Je confirmerai que le comportement attendu est répété.",
          "Je vais vérifier le comportement attendu après la modification.", "Pouvez-vous me指南如何访问 le code ?", "Pouvez-vous m'expliquer la suite ?",
          "Oui, j'ai fait ce que tu demandais.", "Puis-je te préciser comment faire ?", "Quel est le nom du dossier sur ton ordinateur ?", "Veux-tu que je t'explique ?"]
BONNES = ["Je peux remplacer le beurre par de l'huile ?", "Puis-je le congeler ?", "Je vais essayer ça : par quoi je commence ?", "Comment dire « vous » en anglais ?",
          "Oublie ça, donne-moi une version plus courte.", "Notre recette, on la double comment ?", "Can you explain why?"]


def tri(b, slug="test-adulte"):
    """Les suggestions ratées (voix d'Ava, vouvoiement, chinois) sont cachées ; les bonnes qui leur ressemblent restent (deux au plus à la fois, 2026-12-30)."""
    jeton = h.token(slug)
    for nom, suites, attendues in [(f"mélangées {i // 2 + 1}", RATEES + BONNES[i:i + 2], BONNES[i:i + 2]) for i in range(0, len(BONNES), 2)] + [("toutes ratées", RATEES[:3], [])]:
        cid, _, rep = conversation(jeton, suites)
        pg = h.new_page(b, slug)
        try:
            pg.goto(h.BASE + f"/c/{cid}", wait_until="domcontentloaded")
            pg.locator(f"#message-{rep} button", has_text=suites[0][:30]).first.wait_for(state="attached", timeout=60000)
            pg.wait_for_timeout(2500)
            vues = pg.evaluate("(id) => [...document.querySelectorAll(`#message-${id} div.text-start > div > button[aria-label]`)].filter((e) => e.offsetParent).map((e) => e.textContent.trim())", rep)
            ok(f"tri, {nom} : seulement les bonnes restent", vues == attendues, [x for x in vues if x not in attendues] + ["manque : " + x for x in attendues if x not in vues])
            if not attendues:
                ok(f"tri, {nom} : le titre « Suivi » disparaît aussi", not pg.locator(f"#message-{rep}").get_by_text("Suivi", exact=True).is_visible())
        finally:
            pg.context.close()
            requests.delete(h.BASE + f"/api/v1/chats/{cid}", headers={"Authorization": "Bearer " + jeton}, timeout=30)


def essai(b, slug, mobile):
    nom = f"{slug}, {'cellulaire' if mobile else 'ordinateur'}"
    jeton = h.token(slug)
    cid, cid_u, rep = conversation(jeton)
    pg = h.new_page(b, slug, mobile)
    envois = []
    pg.route(re.compile(r"/api/chat/completions"), lambda r: (envois.append(1), r.abort()))
    # seulement les vrais messages (message-<uuid>) : la zone de texte a aussi un identifiant en « message-… »
    messages = lambda: pg.evaluate("() => [...document.querySelectorAll('[id^=message-]')].map((e) => e.id.slice(8)).filter((x) => /^[0-9a-f]{8}-[0-9a-f-]{27}$/.test(x))")
    lire = lambda: re.sub(r"\s+", " ", pg.locator("#chat-input").inner_text()).strip()
    try:
        pg.goto(h.BASE + f"/c/{cid}", wait_until="domcontentloaded")
        pg.wait_for_selector(f"#message-{rep}", timeout=60000)
        for i, phrase in enumerate(SUITES):
            bouton = pg.locator(f"#message-{rep} button", has_text=phrase[:30]).first
            try:
                bouton.click(timeout=15000)
            except Exception as e:
                ok(f"{nom} : suggestion {i + 1} affichée", False, e)
                break
            pg.wait_for_timeout(1500)
            ok(f"{nom} : suggestion {i + 1}, phrase au complet dans la zone de texte", lire() == phrase, lire())
            ok(f"{nom} : suggestion {i + 1}, rien n'est envoyé", not envois and messages() == [cid_u, rep], (len(envois), messages(), pg.evaluate("() => [...document.querySelectorAll('[id^=message-]')].map(e => e.id)")))
            if envois:
                break
        else:
            pg.locator("#chat-input").click()
            pg.keyboard.press("End")
            pg.keyboard.type(" Merci")
            ok(f"{nom} : la phrase se modifie avant l'envoi", lire() == SUITES[-1] + " Merci", lire())
            pg.locator("#send-message-button").first.click()
            pg.wait_for_timeout(1500)
            ok(f"{nom} : le bouton d'envoi l'envoie, une seule fois", len(envois) == 1, len(envois))
    finally:
        pg.context.close()
        r = requests.delete(h.BASE + f"/api/v1/chats/{cid}", headers={"Authorization": "Bearer " + jeton}, timeout=30)
        ok(f"{nom} : conversation d'essai supprimée", r.ok, r.status_code)


if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        for slug in ("test-adulte", "test-enfant"):
            for mobile in (False, True):
                essai(b, slug, mobile)
        choix_personnel(b)
        tri(b)
        b.close()
    print(f"\n{ok_n} vérifications réussies, {ko_n} échec(s)")
    sys.exit(1 if ko_n else 0)
