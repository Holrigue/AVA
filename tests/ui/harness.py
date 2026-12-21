"""Outils communs des tests d'interface d'Ava (Playwright + Edge installé, aucun navigateur téléchargé).

Se connecte avec les comptes de test permanents (scripts/owui_comptes_test.py ; mots de passe dans
~/.ava/comptes-test.json). Lancer avec le Python de %LOCALAPPDATA%\\Ava\\venv-ui-test.
"""
import json
from pathlib import Path

import requests

BASE = "http://127.0.0.1:3000"
COMPTES = json.loads((Path.home() / ".ava" / "comptes-test.json").read_text())
DESKTOP = {"viewport": {"width": 1440, "height": 900}}
MOBILE = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 3, "is_mobile": True, "has_touch": True,
          "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"}


_TOKENS = {}


def token(slug):
    """Jeton de session du compte de test, gardé pour la durée du processus (Open WebUI limite les connexions répétées)."""
    if slug in _TOKENS:
        return _TOKENS[slug]
    c = COMPTES[slug]
    r = requests.post(BASE + "/api/v1/auths/signin", json={"email": c["email"], "password": c["password"]}, timeout=30)
    r.raise_for_status()
    _TOKENS[slug] = r.json()["token"]
    return _TOKENS[slug]


def new_page(browser, slug, mobile=False, extra_storage=None):
    """Page connectée au compte de test (jeton déposé dans localStorage avant le chargement d'Open WebUI)."""
    ctx = browser.new_context(**(MOBILE if mobile else DESKTOP), locale="fr-CA", color_scheme="dark")
    # ava-visite-off : la visite guidée de première utilisation ne gêne pas les tests (test_visite.py la teste à part)
    store = {"token": token(slug), "theme": "dark", "locale": "fr-CA", "ava-visite-off": "1", **(extra_storage or {})}
    ctx.add_init_script("(() => { const s = %s; for (const k in s) localStorage.setItem(k, s[k]); })()" % json.dumps(store))
    page = ctx.new_page()
    page.on("console", lambda m: m.type == "error" and print("   [console]", m.text[:200]))
    return page


def send(page, text):
    box = page.locator("#chat-input")
    box.click()
    box.fill(text)
    # Sur cellulaire, Entrée ajoute une ligne : on touche le bouton d'envoi
    btn = page.locator("#send-message-button")
    if btn.count():
        btn.first.click()
    else:
        page.keyboard.press("Enter")


def wait_answer(page, timeout=240000):
    """Attend la fin de la réponse : le bouton d'arrêt disparaît et le dernier message n'est plus vide."""
    page.wait_for_selector("#stop-response-button, button[aria-label='Stop']", timeout=30000, state="attached")
    page.wait_for_selector("#stop-response-button, button[aria-label='Stop']", timeout=timeout, state="detached")
