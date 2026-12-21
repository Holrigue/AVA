"""Avis de mise à jour dans l'appli (2026-12-21) : réservé à l'administrateur, avec son accord, une fois par jour.

GitHub n'est JAMAIS contacté pour vrai : chaque appel à l'API des versions est intercepté et simulé (nouvelle version,
même version, étiquette invalide, lien piégé, hors ligne). Le rôle d'administrateur est simulé côté navigateur sur le
compte test-adulte (réponse de /api/v1/auths/ modifiée) : le serveur, lui, ne donne aucun droit de plus.
Rien n'est créé sur le serveur. Usage :
  %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_mises_a_jour.py
"""
import json
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

DEPOT = "https://github.com/Holrigue/AVA"
API = re.compile(r"^https://api\.github\.com/repos/[^/]+/[^/]+/releases/latest$")
JS = requests.get(h.BASE + "/static/ava-ui.js", timeout=30).text
ACTUELLE = re.search(r"const AVA_VERSION = '(\d+)\.(\d+)\.(\d+)'", JS)
ACT = ".".join(ACTUELLE.groups())
NOUV = f"{ACTUELLE.group(1)}.{ACTUELLE.group(2)}.{int(ACTUELLE.group(3)) + 1}"
# Le mot d'accueil de l'administrateur (installation de l'auteur) passe avant l'avis : on le marque comme déjà vu
UID = requests.get(h.BASE + "/api/v1/auths/", headers={"Authorization": "Bearer " + h.token("test-adulte")}, timeout=30).json()["id"]
RES, ERRS = [], []


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond)))
    print(("OK   " if cond else "ÉCHEC") + f" {nom}" + (f" ({detail})" if detail and not cond else ""))


class Github:
    """Fausse API des versions : compte les appels et garde les en-têtes envoyés.
    Attention : en mode synchrone, Playwright ne traite les interceptions que pendant ses propres appels
    (wait_for_timeout, pas time.sleep)."""
    def __init__(self, tag=None, url=None, hors_ligne=False):
        self.tag, self.url, self.hors_ligne, self.appels, self.entetes = tag, url, hors_ligne, 0, []

    def __call__(self, route):
        self.appels += 1
        self.entetes.append({k.lower(): v for k, v in route.request.headers.items()})
        if self.hors_ligne:
            return route.abort("internetdisconnected")
        route.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"},
                      body=json.dumps({"tag_name": self.tag, "html_url": self.url or f"{DEPOT}/releases/tag/{self.tag}", "name": "Ava"}))


def admin(route):
    r = route.fetch()
    try:
        j = r.json()
        j["role"] = "admin"
        route.fulfill(response=r, body=json.dumps(j), headers={**{k: v for k, v in r.headers.items() if k.lower() not in ("content-length", "content-encoding")}, "content-type": "application/json"})
    except Exception:
        route.fulfill(response=r)


def carte(pg):
    return carte_(pg)


def page(b, gh, est_admin=True, mobile=False, store=None, url="/", fermer=True):
    pg = h.new_page(b, "test-adulte", mobile=mobile, extra_storage={f"ava-guide-vu:{UID}": "1", **(store or {})})
    pg.context.route(API, gh)
    if est_admin:
        pg.context.route(re.compile(r"/api/v1/auths/$"), admin)
    pg.on("pageerror", lambda e: ERRS.append(str(e)[:200]))
    pg.goto(h.BASE + url)
    pg.wait_for_selector("#ava-rail, #ava-mnav", timeout=60000, state="attached")
    pg.wait_for_function("() => !!document.querySelector('#ava-user-btn .avatar[data-key], #ava-drawer, #ava-mnav')", timeout=30000)
    pg.wait_for_timeout(3000)  # quelques passages de l'habillage (profil chargé, vérification éventuelle)
    # « Quoi de neuf » d'Open WebUI (montré à un administrateur) : l'avis d'Ava doit attendre qu'il soit fermé
    pg.attendu = pg.locator('[aria-modal="true"]').count() > 0 and carte(pg) is None
    if fermer:  # Échap ferme la fenêtre du dessus (dans les Réglages, ce serait les Réglages eux-mêmes)
        fermer_owui(pg)
    return pg


def fermer_owui(pg):
    if pg.locator('[aria-modal="true"]').count():
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(2000)


def recharger(pg):
    pg.reload()
    pg.wait_for_selector("#ava-rail", state="attached")
    pg.wait_for_timeout(4000)
    fermer_owui(pg)


carte_ = lambda pg: pg.evaluate("(() => { const c = document.getElementById('ava-maj'); return c ? { mode: c.dataset.mode, txt: c.innerText } : null; })()")
stocke = lambda pg, k: pg.evaluate(f"localStorage.getItem('{k}')")

print(f"Version déployée : {ACT} ; version simulée plus récente : {NOUV}")
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)

    # A. Compte qui n'est pas administrateur : aucun avis, aucun appel, même si l'accord est inscrit dans ce navigateur
    gh = Github(tag="v" + NOUV)
    pg = page(b, gh, est_admin=False, store={"ava-maj": "oui"})
    ok("A. non-administrateur : aucun avis", carte(pg) is None)
    ok("A. non-administrateur : GitHub jamais contacté", gh.appels == 0, f"{gh.appels} appels")
    pg.context.close()

    # B. Administrateur, première visite : on demande la permission ; « Non merci » = aucun appel, plus de question
    gh = Github(tag="v" + NOUV)
    pg = page(b, gh)
    ok("B. l'avis attend la fermeture des autres fenêtres (« Quoi de neuf »)", pg.attendu)
    c = carte(pg)
    ok("B. première visite : demande d'accord", c and c["mode"] == "accord" and "Nouvelles versions" in c["txt"], str(c))
    ok("B. avant l'accord : GitHub jamais contacté", gh.appels == 0, f"{gh.appels} appels")
    pg.click("#ava-maj [data-maj='non']")
    ok("B. « Non merci » ferme la carte", carte(pg) is None)
    ok("B. choix retenu (non)", stocke(pg, "ava-maj") == "non")
    recharger(pg)
    ok("B. après rechargement : ni question ni appel", carte(pg) is None and gh.appels == 0, f"{gh.appels} appels")
    pg.context.close()

    # C. Accord donné, nouvelle version publiée : avis, lien, mention du coin ; « Plus tard » ; une seule vérification par jour
    gh = Github(tag="v" + NOUV)
    pg = page(b, gh)
    pg.click("#ava-maj [data-maj='oui']")
    pg.wait_for_function("() => document.getElementById('ava-maj')?.dataset.mode === 'maj'", timeout=15000)
    c = carte(pg)
    ok("C. avis de nouvelle version", c and f"v{NOUV}" in c["txt"] and f"v{ACT}" in c["txt"], str(c))
    ok("C. l'avis explique comment mettre à jour", c and "Installer Ava" in c["txt"].replace("\u00a0", " ") and "conversations sont gardés" in c["txt"])
    href = pg.get_attribute("#ava-maj a[data-maj='voir']", "href")
    ok("C. lien « Voir les nouveautés » vers la version", href == f"{DEPOT}/releases/tag/v{NOUV}", href)
    ok("C. lien ouvert dans un nouvel onglet, sans référent", pg.get_attribute("#ava-maj a[data-maj='voir']", "rel") == "noopener noreferrer"
       and pg.get_attribute("#ava-maj a[data-maj='voir']", "target") == "_blank")
    e = gh.entetes[0] if gh.entetes else {}
    ok("C. un seul appel à GitHub", gh.appels == 1, f"{gh.appels} appels")
    ok("C. appel sans témoin ni référent", e and "cookie" not in e and "referer" not in e and "authorization" not in e, str(sorted(e)))
    ver = pg.inner_text("#ava-version")
    ok("C. mention du coin : nouvelle version signalée", f"v{NOUV} disponible" in ver and "maj" in (pg.get_attribute("#ava-version", "class") or ""), ver)
    pg.click("#ava-maj [data-maj='tard']")
    ok("C. « Plus tard » ferme l'avis", carte(pg) is None)
    recharger(pg)
    ok("C. après rechargement : avis en pause, pas de nouvel appel (une fois par jour)", carte(pg) is None and gh.appels == 1, f"{carte(pg)}, {gh.appels} appels")
    pg.click("#ava-version")
    c = carte(pg)
    ok("C. clic sur la mention du coin : l'avis revient", c and c["mode"] == "maj", str(c))
    pg.keyboard.press("Tab")
    pg.click("#ava-maj [data-maj='fermer']")
    ok("C. bouton Fermer", carte(pg) is None)
    pg.context.close()

    # D. Même version : rien ; Réglages (/?ava=maj) : état, désactiver, réactiver
    gh = Github(tag="v" + ACT)
    pg = page(b, gh, store={"ava-maj": "oui"})
    ok("D. même version : aucun avis", carte(pg) is None and gh.appels == 1, f"{carte(pg)}, {gh.appels} appels")
    pg.goto(h.BASE + "/?ava=maj"); pg.wait_for_timeout(3000); fermer_owui(pg); pg.wait_for_selector("#ava-maj", timeout=20000)
    c = carte(pg)
    ok("D. Réglages : « Tu as la dernière version »", c and c["mode"] == "reglage" and "dernière version" in c["txt"], str(c))
    ok("D. l'adresse redevient /", pg.evaluate("location.pathname + location.search") == "/")
    pg.click("#ava-maj [data-maj='non']")
    c = carte(pg)
    ok("D. « Ne plus vérifier » : désactivé", c and "désactivée" in c["txt"] and stocke(pg, "ava-maj") == "non", str(c))
    n = gh.appels
    pg.click("#ava-maj [data-maj='oui']")
    pg.wait_for_function("() => /dernière version/.test(document.getElementById('ava-maj')?.innerText || '')", timeout=15000)
    ok("D. « Activer la vérification » : vérifie tout de suite", stocke(pg, "ava-maj") == "oui" and gh.appels == n + 1, f"{gh.appels} appels")
    pg.context.close()

    # E. Hors ligne : rien ne s'affiche, aucune erreur, nouvel essai prévu
    gh = Github(hors_ligne=True)
    pg = page(b, gh, store={"ava-maj": "oui"})
    info = json.loads(stocke(pg, "ava-maj-info") or "{}")
    ok("E. hors ligne : aucun avis, échec noté sans planter", carte(pg) is None and gh.appels == 1 and info.get("err") == 1, f"{info}, {gh.appels} appels")
    pg.context.close()

    # F. Étiquette invalide (préversion) : ignorée
    gh = Github(tag="v9.0.0-beta")
    pg = page(b, gh, store={"ava-maj": "oui"})
    ok("F. étiquette invalide : aucun avis", carte(pg) is None and gh.appels == 1)
    pg.context.close()

    # G. Lien piégé dans la réponse : remplacé par la page des versions du dépôt
    gh = Github(tag="v" + NOUV, url="https://exemple.invalid/piege")
    pg = page(b, gh, store={"ava-maj": "oui"})
    pg.wait_for_selector("#ava-maj a[data-maj='voir']", timeout=15000)
    href = pg.get_attribute("#ava-maj a[data-maj='voir']", "href")
    ok("G. lien étranger refusé (repli sur les versions du dépôt)", href == f"{DEPOT}/releases/latest", href)
    pg.context.close()

    # H. Cellulaire : l'avis tient dans l'écran
    gh = Github(tag="v" + NOUV)
    pg = page(b, gh, mobile=True, store={"ava-maj": "oui"})
    pg.wait_for_selector("#ava-maj", timeout=15000)
    bb = pg.locator("#ava-maj").bounding_box()
    ok("H. cellulaire : avis visible dans l'écran", bb and bb["x"] >= 0 and bb["x"] + bb["width"] <= 390 and bb["y"] >= 0 and bb["y"] + bb["height"] <= 844, str(bb))
    pg.context.close()

    # I. Réglages d'Open WebUI : lien « Mises à jour » dans la section Ava, administrateur seulement
    for est_admin in (True, False):
        gh = Github(tag="v" + ACT)
        pg = page(b, gh, est_admin=est_admin, store={"ava-maj": "non"}, url="/settings/preferences", fermer=False)
        try:
            pg.wait_for_selector("#ava-set-sec", timeout=15000)
        except Exception:
            pass
        n = pg.locator("#ava-set-sec a[href='/?ava=maj']").count()
        ok(f"I. Réglages, {'administrateur : lien présent' if est_admin else 'autre compte : lien absent'}", n == (1 if est_admin else 0), f"{n}")
        pg.context.close()
    b.close()

ok("aucune erreur JavaScript", not ERRS, " | ".join(ERRS[:3]))
n = sum(1 for _, r in RES if r)
print(f"\n{n}/{len(RES)} réussies")
sys.exit(0 if n == len(RES) else 1)
