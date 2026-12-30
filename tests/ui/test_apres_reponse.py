"""Après une réponse : suggestions triées, boutons sous les réponses, et « Continuer avec Ava » depuis une recherche.

Aucun appel au modèle ni recherche réelle : conversations fabriquées, relais et résumé simulés. Comptes de test seulement ;
les conversations créées sont supprimées. Par défaut, la page reçoit les fichiers ui/ du dépôt ; « --en-place » vérifie ce
que le serveur sert vraiment.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_apres_reponse.py [--en-place] [suites|boutons|recherche ...]
"""
import json
import os
import sys
import time
import uuid
from pathlib import Path

import harness as h
import requests
from playwright.sync_api import sync_playwright

UI = Path(__file__).resolve().parents[2] / "ui"
PLACE = "--en-place" in sys.argv
PARTIES = [a for a in sys.argv[1:] if not a.startswith("--")] or ["suites", "boutons", "recherche"]
CAPT = Path(os.environ["LOCALAPPDATA"]) / "Ava" / "tests-ui" / "apres-reponse"
CAPT.mkdir(parents=True, exist_ok=True)
ok_n = ko_n = 0


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:400]})" if not cond else ""), flush=True)


def tete(slug):
    return {"Authorization": "Bearer " + h.token(slug)}


def servir(fichier, genre):
    return lambda r: r.fulfill(status=200, content_type=genre, body=(UI / fichier).read_text(encoding="utf-8"))


def page(b, slug="test-adulte", mobile=False, langue=None):
    pg = h.new_page(b, slug, mobile, {"locale": langue} if langue else None)
    pg.js = []
    pg.on("pageerror", lambda e: pg.js.append(str(e)))
    if not PLACE:
        for f, t in (("ava-ui.js", "text/javascript"), ("ava-ui.css", "text/css")):
            pg.route(f"**/static/{f}*", servir(f, t))
    pg.route("**/ollama/api/generate", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
    return pg


def conversation(slug, echanges, suites=()):
    """echanges : textes, la personne et Ava à tour de rôle ; suites : suggestions sous la dernière réponse."""
    ids, t, msgs = [str(uuid.uuid4()) for _ in echanges], int(time.time()), []
    for i, texte in enumerate(echanges):
        m = {"id": ids[i], "parentId": ids[i - 1] if i else None, "childrenIds": ids[i + 1:i + 2], "role": "assistant" if i % 2 else "user", "content": texte, "timestamp": t}
        m.update({"model": "ava-famille", "done": True, "followUps": list(suites) if i == len(echanges) - 1 else []} if i % 2 else {"models": ["ava-famille"]})
        msgs.append(m)
    chat = {"title": "Essai après réponse", "models": ["ava-famille"], "messages": msgs, "history": {"messages": {m["id"]: m for m in msgs}, "currentId": ids[-1]}}
    r = requests.post(h.BASE + "/api/v1/chats/new", headers=tete(slug), json={"chat": chat}, timeout=30)
    r.raise_for_status()
    return r.json()["id"]


def effacer(slug, cid):
    requests.delete(h.BASE + f"/api/v1/chats/{cid}", headers=tete(slug), timeout=30)


CAS = [  # vraies suggestions relevées pendant l'audit du 2026-12-29, et de bonnes suggestions qui doivent rester
    ("musée", "C'est quand, la sortie au musée ?", "La sortie au musée a lieu le mercredi à 13 h.",
     ["Quand est la sortie au musée ?", "Est-ce que la sortie au musée est le mercredi ?", "Quel est le temps de la sortie au musée ?"], []),
    ("rappel", "Peux-tu mettre un rappel demain à 8 h pour appeler le dentiste ?", "Ouvre l'application de rappels.",
     ["Quelle est la date exacte que tu veux rappeler ?", "Est-ce que tu as déjà un rappel présumé ?", "Puis-je modifier l'heure ou la date du rappel ?"],
     ["Puis-je modifier l'heure ou la date du rappel ?"]),
    ("trou noir", "cest quoi un trou noir", "Un trou noir est un objet très spécial dans l'espace.",
     ["Qu’est-ce qu’un trou noir ?", "Comment se forme un trou noir ?", "Explique-moi un trou noir plus simplement.", "Quel est le rôle d'un trou noir ?"],
     ["Comment se forme un trou noir ?", "Explique-moi un trou noir plus simplement."]),
    ("voix de la personne", "comment aider mon ado avec les maths", "Commence par de courtes séances.",
     ["Quelle méthode préfères-tu ?", "Veux-tu m'aider à faire un horaire ?", "As-tu une idée de jeu ?"],
     ["Veux-tu m'aider à faire un horaire ?", "As-tu une idée de jeu ?"]),
]
VUES = "() => [...document.querySelectorAll('#messages-container div.text-start > div > button[aria-label]')].filter((e) => e.offsetParent).map((e) => e.textContent.trim())"


def suites(b):
    print("== suggestions")
    pg = page(b)
    for nom, q, r, donnees, attendues in CAS:
        cid = conversation("test-adulte", [q, r], donnees)
        try:
            pg.goto(h.BASE + "/c/" + cid)
            pg.locator("#messages-container button", has_text=donnees[0][:20]).first.wait_for(state="attached", timeout=30000)
            pg.wait_for_timeout(1500)
            vues = pg.evaluate(VUES)
            ok(f"{nom} : {len(attendues)} suggestion(s) utile(s)", vues == attendues, vues)
            if not attendues:
                ok(f"{nom} : aucun titre « Suivi » resté seul", not pg.locator("#messages-container").get_by_text("Suivi", exact=True).is_visible())
        finally:
            effacer("test-adulte", cid)
    ok("aucune erreur JavaScript", not pg.js, pg.js)
    pg.context.close()


BOUTONS = """() => { const b = [...document.querySelectorAll('#messages-container .buttons')].pop();
  return [...b.querySelectorAll('button')].filter((x) => x.offsetParent).map((x) => { const r = x.getBoundingClientRect(); return { nom: x.getAttribute('aria-label'), x: r.x, y: r.y, l: r.width, h: r.height }; }).sort((a, c) => a.y - c.y || a.x - c.x); }"""


def boutons(b):
    print("== boutons")
    for slug, mobile, langue, taille, base, plus in (("test-adulte", True, None, 44, ["Copier", "Lire à haute voix", "Regénérer"], "Plus d'actions"),
                                                    ("test-enfant", False, None, 36, ["Copier", "Lire à haute voix", "Regénérer"], "Plus d'actions"),
                                                    ("test-adulte", False, "en-US", 36, ["Copy", "Read Aloud", "Regenerate"], "More actions")):
        tag = f"{slug}, {'cellulaire' if mobile else 'ordinateur'}{', anglais' if langue else ''}"
        cid = conversation(slug, ["Question un", "Réponse un.", "Question deux", "Réponse deux."])
        pg = page(b, slug, mobile, langue)
        try:
            pg.goto(h.BASE + "/c/" + cid)
            pg.wait_for_selector("#messages-container .ava-plus", timeout=30000)
            pg.wait_for_timeout(1000)
            v = pg.evaluate(BOUTONS)
            ok(f"{tag} : trois boutons et « … »", [x["nom"] for x in v] == base + [plus], v)
            ok(f"{tag} : au moins {taille} px", all(x["l"] >= taille and x["h"] >= taille for x in v), v)
            ok(f"{tag} : pas de « … » seul sous l'ancienne réponse", pg.evaluate("getComputedStyle(document.querySelector('#messages-container .ava-plus')).opacity") == "0")
            pg.screenshot(path=str(CAPT / f"boutons-{slug}-{'cell' if mobile else 'ordi'}.png"))
            p = pg.locator("#messages-container .ava-plus").last
            p.click()
            pg.wait_for_timeout(400)
            v = pg.evaluate(BOUTONS)
            ok(f"{tag} : « … » montre les autres, après", len(v) >= 7 and [x["nom"] for x in v][:3] == base and p.get_attribute("aria-expanded") == "true", v)
            ok(f"{tag} : rien ne dépasse", all(x["x"] >= 0 and x["x"] + x["l"] <= pg.viewport_size["width"] for x in v) and pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), v)
            pg.screenshot(path=str(CAPT / f"boutons-ouverts-{slug}-{'cell' if mobile else 'ordi'}.png"))
            pouce = pg.locator("#messages-container .buttons").last.locator("[data-ava-btn='plus'] button").first
            pouce.click()
            pg.wait_for_timeout(800)
            ok(f"{tag} : un bouton rangé fonctionne (Modifier ouvre l'éditeur)", pg.locator("#messages-container textarea").count() >= 1)
            ok(f"{tag} : aucune erreur JavaScript", not pg.js, pg.js)
        finally:
            pg.context.close()
            effacer(slug, cid)


RESULTATS = [{"title": f"Résultat [essai] {i}", "url": f"https://exemple.ca/page_({i})", "host": "exemple.ca", "path": f"/{i}", "content": "Texte fictif."} for i in range(1, 9)]
RESUME = "Le permis se renouvelle **aux 8 ans** [1]. On paie chaque année [1, 3].\n- En ligne [3]\n- Sans source valable [42]"


def simuler(pg, etat):
    def repondre(r):
        d = r.request.post_data_json or {}
        if d.get("model") == "ava_recherche":
            corps = {"profil": etat["profil"], "filtres": [0, 1, 2], "safe": 1, "ms": 900, "results": RESULTATS}
            return r.fulfill(json={"choices": [{"message": {"content": json.dumps(corps)}}]})
        if d.get("stream") and "Ava résume" in json.dumps(d, ensure_ascii=False):
            if etat.get("panne"):
                return r.abort()
            if etat.get("retenir"):
                etat["route"] = r
                return None
            return finir(r)
        if d.get("model") == "ava-taches":  # classement du sujet (délicat ou non)
            return r.fulfill(json={"choices": [{"message": {"content": json.dumps({"categorie": etat.get("cat", "courant"), "concept": "source fiable", "termes": []})}}]})
        if d.get("model") == "qwen3:14b":  # leçon du guide du numérique, écrite après le résumé
            return r.abort()
        etat["autres"].append(d)
        return r.abort()
    pg.route("**/api/chat/completions", repondre)


def finir(r):
    r.fulfill(status=200, content_type="text/event-stream", body="data: " + json.dumps({"choices": [{"delta": {"content": RESUME}}]}) + "\n\ndata: [DONE]\n\n")


def chercher(pg, q):
    pg.goto(h.BASE + "/?ava=recherche")
    pg.locator("#ava-search .sr-box input").fill(q)
    pg.locator("#ava-search .sr-box input").press("Enter")
    pg.wait_for_selector("#ava-search [data-ai='ask']", timeout=20000)


def recherche(b):
    print("== Continuer avec Ava")
    for slug, mobile, tot in (("test-adulte", True, False), ("test-enfant", False, True)):
        tag = f"{slug}, {'résumé en cours' if tot else 'résumé fini'}"
        q, etat, cid = f"renouveler mon permis {uuid.uuid4().hex[:6]}", {"profil": slug[5:], "autres": [], "retenir": tot}, None
        pg = page(b, slug, mobile)
        simuler(pg, etat)
        try:
            chercher(pg, q)
            btn = pg.locator("#ava-search [data-ai='ask']")
            if tot:
                btn.click()
                pg.wait_for_timeout(1500)
                ok(f"{tag} : le bouton dit d'attendre", btn.is_disabled() and "finit" in btn.inner_text(), btn.inner_text())
                finir(etat["route"])
            else:
                pg.wait_for_selector("#ava-search [data-ai='copy']", timeout=15000)
                btn.click()
            pg.wait_for_url("**/c/*", timeout=20000)
            cid = pg.url.rsplit("/", 1)[1]
            pg.wait_for_selector("#messages-container .chat-assistant a[href^='https://exemple.ca']", timeout=20000)
            pg.wait_for_timeout(1000)
            t = pg.locator("#messages-container").inner_text()
            ok(f"{tag} : la question et le résumé sont là", q in t and "se renouvelle aux 8 ans" in t, t)
            ok(f"{tag} : seulement les sources citées", t.count("Résultat") == 2 and "[42]" not in t and "Sources" in t, t)
            liens = pg.evaluate("[...document.querySelectorAll('#messages-container .chat-assistant a')].map((a) => a.href)")
            ok(f"{tag} : liens complets, malgré les parenthèses", {x.replace("%28", "(").replace("%29", ")") for x in liens} == {"https://exemple.ca/page_(1)", "https://exemple.ca/page_(3)"}, liens)
            ok(f"{tag} : numéros de sources en texte, pas en formule", "(1)" in t and not pg.locator("#messages-container .katex").count() and "\n(" not in t.split("Sources")[0], t)
            ok(f"{tag} : modèle d'Ava, pas celui du Web", "Ava" in pg.locator("#model-selector-model-button").inner_text(), pg.locator("#model-selector-model-button").inner_text())
            pg.screenshot(path=str(CAPT / f"continuer-{slug}.png"))
            ok(f"{tag} : rien d'envoyé au modèle avant la prochaine question", not etat["autres"], etat["autres"])
            pg.locator("#chat-input").click()
            pg.locator("#chat-input").fill("Et ça coûte combien ?")
            pg.locator("#send-message-button").click()
            pg.wait_for_timeout(2500)
            envoi = json.dumps(etat["autres"][:1], ensure_ascii=False)
            serveur = requests.get(h.BASE + f"/api/v1/chats/{cid}", headers=tete(slug), timeout=30).json()["chat"]["history"]["messages"].values()
            ok(f"{tag} : la suite part avec Ava, dans la même conversation", len(etat["autres"]) == 1 and etat["autres"][0].get("model") == "ava-famille" and etat["autres"][0].get("chat_id") == cid, envoi)
            ok(f"{tag} : le résumé est enregistré côté serveur", any("aux 8 ans" in (m.get("content") or "") for m in serveur))
            ok(f"{tag} : aucune erreur JavaScript", not pg.js, pg.js)
        finally:
            pg.context.close()
            if cid:
                effacer(slug, cid)
    for nom, slug, q, sup in (("résumé en panne", "test-adulte", "essai sans résumé", {"panne": True}),
                              ("enfant, sujet délicat classé par le sens", "test-enfant", "essai sujet triste", {"cat": "detresse"}),
                              ("adulte, détresse", "test-adulte", "essai je veux mourir", {})):
        etat = {"profil": slug[5:], "autres": [], **sup}
        pg = page(b, slug)
        simuler(pg, etat)
        chercher(pg, q)
        pg.wait_for_timeout(1500)
        pg.locator("#ava-search [data-ai='ask']").click()
        pg.wait_for_function("() => !location.search.includes('ava=recherche')", timeout=20000)
        pg.wait_for_function("(q) => (document.getElementById('chat-input')?.innerText || '').trim() === q", arg=q, timeout=15000)
        ok(f"{nom} : la question attend dans la zone de texte, sans résumé tout fait", "/c/" not in pg.url and not etat["autres"], (pg.url, etat["autres"]))
        pg.locator("#send-message-button").click()
        pg.wait_for_timeout(1500)
        ok(f"{nom} : à l'envoi, elle passe par Ava", len(etat["autres"]) == 1 and etat["autres"][0]["user_message"]["content"] == q, etat["autres"])
        pg.context.close()
    for slug in ("test-adulte", "test-enfant"):
        for c in requests.get(h.BASE + "/api/v1/chats/", headers=tete(slug), timeout=30).json():
            if c["title"].startswith("essai ") and c["created_at"] > time.time() - 120:
                effacer(slug, c["id"])


with sync_playwright() as p:
    nav = p.chromium.launch(channel="msedge")
    for nom in PARTIES:
        {"suites": suites, "boutons": boutons, "recherche": recherche}[nom](nav)
    nav.close()
print(f"\n{ok_n} réussis, {ko_n} échecs")
sys.exit(bool(ko_n))
