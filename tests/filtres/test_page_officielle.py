"""Tests hors ligne de la lecture d'une page officielle (scripts/filtres/ava_verif.py), sans Open WebUI ni réseau :
tableaux rendus avec leurs titres de colonnes, choix des passages et de la page, sécurité des adresses, branchement au filtre.

Usage : python -X utf8 tests/filtres/test_page_officielle.py
"""
import asyncio
import importlib.util
import json
import sys
import tempfile
import time
import types
from pathlib import Path

try:
    import aiohttp  # noqa: F401
except ImportError:
    m = types.ModuleType("aiohttp")
    m.ClientTimeout = lambda **k: None
    m.DummyCookieJar = lambda: None
    sys.modules["aiohttp"] = m
SRC = Path(__file__).resolve().parents[2] / "scripts" / "filtres" / "ava_verif.py"
spec = importlib.util.spec_from_file_location("ava_verif", SRC)
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)
f.CACHE_FILE = str(Path(tempfile.mkdtemp(prefix="ava-page-")) / "cache.json")
AN = time.localtime().tm_year
bons = mauvais = 0


def ok(nom, cond, detail=""):
    global bons, mauvais
    bons += bool(cond)
    mauvais += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:400]})" if detail and not cond else ""))


FRAIS = f"""<html><head><title>Frais</title><script>var x = "999 $";</script></head><body>
<nav><ul><li>Menu 12 $<li>Autre</ul></nav><header><p>En-tête sans fin</header>
<div hidden><p>Passeport caché : 1 $</p></div><svg><path d="M1"></svg>
<h1>Modification des frais de passeport</h1><p>Les frais ont augmenté.
<h2>Modifications récentes</h2><table><caption>Frais</caption>
<tr><th rowspan="2">Service</th><th>Anciens frais</th><th>Nouveaux frais</th></tr>
<tr><th>Avant le 31 mars {AN}</th><th>Le 31 mars {AN} et après</th></tr>
<tr><td>Passeport ou titre de voyage de 10&nbsp;ans pour adultes</td><td>160 $</td><td>163,50 $</td></tr>
<tr><th scope="row">Passeport de 5 ans pour adultes</th><td>120 $</td><td>122,50 $</td></tr>
<tr><td>Passeport pour enfants</td><td>57 $</td><td>58,50 $</td></tr></table>
<h2>Nous joindre</h2><p>Écrivez-nous.</p><footer><p>Pied 5 $</p></footer></body></html>"""
VIDE_FRAIS = "<h1>Payer un passeport pour adulte</h1><p>Le passeport pour adulte se paie en ligne. Consultez la liste des frais.</p>"
TAUX = f"""<h1>Banque centrale</h1><div><span>9 décembre {AN}</span><h3><a href="/x">La Banque relève le taux directeur de 25 points de base pour
le faire passer à 2¾&nbsp;%</a></h3><p>La Banque a annoncé qu'elle relève le taux directeur à 2,75 %.</p></div>"""
CALENDRIER = f"<h1>Taux directeur</h1><p>Le taux directeur est annoncé huit fois par an.</p><table><tr><th>Date</th><th>Publication</th></tr><tr><td>9 décembre</td><td>Taux directeur de la Banque</td></tr></table>"
FERIES = """<h1>Jours fériés</h1><p>Les jours fériés sont :</p><ul><li>le 1<sup>er</sup> janvier (jour de l'An)</li><li>le premier lundi de septembre (fête du Travail)</li>
<li>le 25 décembre (Noël)</li></ul><p>Les jours suivants ne sont pas des jours fériés :</p><ul><li>le jour du Souvenir (11 novembre)</li></ul>"""


def lecture():
    b = f.texte_page(FRAIS)
    t = "\n".join(x for _, x in b)
    ok("tableau : chaque valeur avec le titre complet de sa colonne", f"Passeport ou titre de voyage de 10 ans pour adultes ; Anciens frais Avant le 31 mars {AN} : 160 $ ; Nouveaux frais Le 31 mars {AN} et après : 163,50 $" in t, t)
    ok("tableau : ligne dont le premier titre est un <th scope=row>", "Passeport de 5 ans pour adultes ; Anciens frais" in t, t)
    ok("menus, scripts, éléments cachés et pied de page ignorés, même mal fermés", not any(x in t for x in ("999", "Menu", "caché", "Pied", "En-tête")), t)
    ok("les titres de section suivent le texte", any("Modifications récentes" in s for s, x in b if "163,50" in x), b)
    ok("une page vide ou brisée ne plante pas", f.texte_page("<table><tr><td rowspan='999999999'>x<table>") is not None and f.texte_page("") == [])
    t0 = time.time()
    f.texte_page("<table>" + "<tr><td colspan=5000 rowspan=5000>1</td></tr>" * 300 + "</table>")
    ok("tableau piégé (fusions énormes) : lecture bornée", time.time() - t0 < 5, time.time() - t0)


def choix():
    q = "Combien coûte un passeport canadien pour un adulte ?"
    p = f.passages(q, f.texte_page(FRAIS))
    ok("passeport : 163,50 $ et ses conditions dans les passages", "Nouveaux frais" in p and "163,50 $" in p and "10 ans" in p, p)
    ok("passeport : rien sur le reste de la page", "Écrivez-nous" not in p, p)
    ok("page sans montant : écartée pour un prix", f.passages(q, f.texte_page(VIDE_FRAIS)) == "")
    qt = "Quel est le taux directeur de la Banque du Canada ?"
    ok("taux : « 2¾ % » dans un titre est retenu", "2¾ %" in f.passages(qt, f.texte_page(TAUX)), f.passages(qt, f.texte_page(TAUX)))
    ok("taux : un calendrier sans pourcentage est écarté", f.passages(qt, f.texte_page(CALENDRIER)) == "")
    pf = f.passages("Quels sont les prochains jours fériés au Québec ?", f.texte_page(FERIES))
    ok("jours fériés : « premier lundi de septembre » et « 1er janvier » gardés", "premier lundi de septembre" in pf and "1er janvier" in pf, pf)
    ok("jours fériés : la phrase « ne sont pas » accompagne sa liste", "ne sont pas des jours fériés" in pf if "Souvenir" in pf else True, pf)
    ok("page hors sujet : écartée", f.passages("Combien coûte un permis de pêche ?", f.texte_page(FRAIS)) == "", f.passages("Combien coûte un permis de pêche ?", f.texte_page(FRAIS)))
    stm = "<h1>Titres et tarifs de Montréal</h1><p>Prenez le métro et le bus.</p><h2>À l'occasion</h2><div>1 passage</div><div>1 trajet avec correspondances</div><div>3,75 $</div><div>2 passages</div><div>7 $</div>"
    ps = f.passages("Combien coûte un billet de métro à Montréal ?", f.texte_page(stm))
    ok("prix seul dans sa case : rattaché à son titre, même si le site dit « passage » pour « billet »", "1 passage ; 1 trajet avec correspondances : 3,75 $" in ps and "2 passages : 7 $" in ps, ps)
    long = [("S", f"Le passeport pour adulte coûte {i} $ " + "mot " * 60) for i in range(200)]
    ok("longueur bornée", len(f.passages(q, long)) < 2600, len(f.passages(q, long)))
    for x, g in (("Quel est le taux hypothécaire ?", f.POURCENT), ("Quelles sont les heures d'ouverture du musée ?", f.HEURE), ("Quel est le prix du timbre ?", f.ARGENT),
                 ("Quand sont les jours fériés ?", f.JOUR), ("Quel est le taux horaire minimum ?", f.ARGENT)):
        ok(f"genre de valeur : {x}", f.genre_valeur(x) is g)


def feries():
    D = f.datetime.date
    ok("Pâques : 2024 à 2030", [f.paques(a) for a in range(2024, 2031)] == [D(2024, 3, 31), D(2025, 4, 20), D(2026, 4, 5), D(2027, 3, 28), D(2028, 4, 16), D(2029, 4, 1), D(2030, 4, 21)])
    l = dict((d, n) for d, n in f.feries_quebec(D(2026, 12, 22)))
    ok("fériés 2027 : Vendredi saint 26 mars, Patriotes 24 mai, Travail 6 septembre, Action de grâce 11 octobre",
       list(l) == [D(2026, 12, 25), D(2027, 1, 1), D(2027, 3, 26), D(2027, 5, 24), D(2027, 6, 24), D(2027, 7, 1), D(2027, 9, 6), D(2027, 10, 11), D(2027, 12, 25)], list(l))
    ok("lundi de Pâques nommé avec sa date", "lundi 29 mars 2027" in l[D(2027, 3, 26)], l)
    ok("fête du Canada un dimanche : reportée au 2 juillet (2029)", D(2029, 7, 2) in dict(f.feries_quebec(D(2029, 6, 25))))
    ok("Patriotes : le lundi qui précède le 25 mai, même si le 24 ou le 25 tombe un lundi (2026, 2027)", D(2026, 5, 18) in dict(f.feries_quebec(D(2026, 5, 1))) and D(2027, 5, 24) in l)
    ok("site d'ailleurs : seulement si la question en parle", not f.d_ici("Combien coûte un timbre au Canada ?", "https://www.service-public.gouv.fr/x")
       and f.d_ici("Combien coûte un passeport en France ?", "https://www.service-public.gouv.fr/x") and f.d_ici("Combien coûte un timbre ?", "https://www.canadapost-postescanada.ca/x"))


class Rep:
    def __init__(self, statut=200, corps="", loc=None, js=None, ct="text/html"):
        self.status, self.corps, self.headers, self.js, self.content_type, self.charset = statut, corps.encode(), {"Location": loc} if loc else {}, js, ct, "utf-8"
        self.content = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self, content_type=None):
        return self.js

    async def iter_chunked(self, n):
        for i in range(0, len(self.corps), 700):  # la page arrive en morceaux
            yield self.corps[i:i + 700]


class Web:
    """Faux réseau : pages par adresse ; note chaque adresse demandée."""
    pages, vues, resultats = {}, [], []

    def __init__(self, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def get(self, url, **k):
        Web.vues.append(url)
        if "/search" in url:
            return Rep(js={"results": Web.resultats})
        return Web.pages.get(url) or Rep(404)


def brancher(resultats, pages, public=True):
    Web.pages, Web.vues, Web.resultats = pages, [], [{"url": u, "title": t} for u, t in resultats]
    f.aiohttp.ClientSession = Web
    f._hote_public = (lambda h: public) if public is not None else HOTE
    x = f.Filter()
    x._cache = {}
    return x


HOTE = f._hote_public
C = "https://www.canada.ca/frais"


def securite():
    lire = lambda x, u: asyncio.run(x._page(Web(), u))
    x = brancher([], {C: Rep(corps=FRAIS), "https://www.canada.ca/r": Rep(301, loc="/frais"), "https://www.canada.ca/dehors": Rep(302, loc="https://exemple.com/a"),
                      "https://exemple.com/a": Rep(corps=FRAIS), "https://www.canada.ca/boucle": Rep(302, loc="/boucle"), "https://www.canada.ca/doc": Rep(corps="x", ct="application/pdf"),
                      "https://www.canada.ca/non": Rep(403)})
    ok("page officielle lue en entier, même reçue en morceaux", any("58,50" in t for _, t in lire(x, C) or []))
    ok("redirection vers le même site officiel : suivie", bool(lire(x, "https://www.canada.ca/r")))
    ok("redirection hors des sites officiels : refusée, jamais visitée", lire(x, "https://www.canada.ca/dehors") is None and "https://exemple.com/a" not in Web.vues, Web.vues)
    ok("redirection sans fin : arrêtée", lire(x, "https://www.canada.ca/boucle") is None)
    ok("site non officiel, http, autre port : jamais lus", all(lire(x, u) is None for u in ("https://exemple.com/a", "http://www.canada.ca/frais", "https://www.canada.ca:8443/frais", "https://canada.ca.exemple.com/")))
    ok("PDF ou refus du site (403) : respectés", lire(x, "https://www.canada.ca/doc") is None and lire(x, "https://www.canada.ca/non") is None)
    x = brancher([], {C: Rep(corps=FRAIS)}, public=False)
    ok("nom qui mène à un appareil de la maison : refusé, aucune requête", lire(x, C) is None and not Web.vues)
    vrai = f.socket.getaddrinfo
    for ip, attendu in (("192.168.1.10", False), ("127.0.0.1", False), ("169.254.169.254", False), ("::1", False), ("8.8.8.8", True)):
        f.socket.getaddrinfo = lambda h, p, proto=0, ip=ip: [(0, 0, 0, "", (ip, 443))]
        ok(f"adresse {ip} : {'publique' if attendu else 'privée'}", HOTE("x.gouv.qc.ca") is attendu)
    f.socket.getaddrinfo = vrai


def corps(q, modele="ava-famille-web", web=True, **k):
    return {"model": modele, "messages": [{"role": "system", "content": "Consigne"}, {"role": "user", "content": q}], "features": {"web_search": web}, **k}


def adresses():
    P, S = "passeports-canadiens", "salaire-minimum"
    for q, u in (("Combien coûte un passeport canadien ?", P), ("How much is a Canadian passport?", P), ("Combien coûte un passeport français ?", None), ("Combien coûte un passeport perdu ?", None),
                 ("Quel est le salaire minimum au Québec ?", S), ("Quel est le salaire minimum en Ontario ?", None), ("Quel était le salaire minimum en 2015 ?", None), ("Quel est le salaire minimum fédéral ?", None),
                 ("Quel est le taux directeur ?", "banqueducanada"), ("Quel est le taux directeur de la Réserve fédérale ?", None), ("Combien coûte un timbre ?", "canadapost"), ("Combien coûte un timbre fiscal ?", None),
                 ("Combien coûte un billet de métro à Montréal ?", "stm.info"), ("Combien coûte un billet de métro à Paris ?", None), ("À quelle heure ouvre le métro de Montréal ?", None),
                 ("Combien coûte un permis de pêche ?", "peche-sportive"), ("Combien coûte le renouvellement de mon permis de conduire ?", "saaq"), ("Quel est le prix d'un pain ?", None)):
        r = (f.carnet(q) or [None])[0]
        ok(f"carnet : {q} → {u or 'aucune adresse'}", (u in r) if u and r else r is None and u is None, r)
    ok("carnet : seulement des sites officiels en https", all(u.startswith("https://") and f.site_officiel(u) for _, _, u, _ in f.CARNET))
    ok("carnet : question en anglais, cherchée en français dans la page", f.carnet("What is the minimum wage in Quebec?")[1].startswith("Quel est le salaire") and f.carnet("Quel est le salaire minimum des serveurs au Québec ?")[1].endswith("serveurs au Québec ?"))
    u = f.carnet("Quel est le taux directeur ?")[0]
    for nom, page, url, attendu, moteur in (("page connue : lue sans aucune recherche", Rep(corps=TAUX), "http://x/search", True, False), ("page connue en panne : la recherche prend le relais", Rep(500), "http://x/search", False, True),
                                            ("recherche web refusée à l'installation : aucune requête du tout", Rep(corps=TAUX), "", False, False)):
        x = brancher([], {u: page})
        x.valves.searxng_url = url
        r = asyncio.run(x._officiel("Quel est le taux directeur ?", "taux directeur", 1))
        ok("carnet : " + nom, bool(r) is attendu and any("/search" in v for v in Web.vues) is moteur and (bool(Web.vues) or not url), Web.vues)


def filtre():
    q = "Combien coûte un titre de voyage canadien pour un adulte ?"
    R = [("https://blogue.example/passeport", "Blogue"), ("https://www.canada.ca/vide", "Payer"), (C, "Frais"), (f"https://www.canada.ca/{AN - 2}/frais", "Ancien communiqué")]
    P = {C: Rep(corps=FRAIS), "https://www.canada.ca/vide": Rep(corps=VIDE_FRAIS), f"https://www.canada.ca/{AN - 2}/frais": Rep(corps=FRAIS.replace("163,50", "150"))}

    async def tour(x, b, **k):
        ev = []

        async def emit(e):
            ev.append(e)
        return await x.inlet(b, {"id": "1", "role": "admin", "name": "Zoé"}, emit, k.get("meta"), None), ev
    x = brancher(R, P)
    b, ev = asyncio.run(tour(x, corps(q)))
    s = b["messages"][0]["content"]
    ok("mode Web : la page officielle est donnée à Ava, avec la date du jour", "163,50 $" in s and f.aujourdhui() in s and "www." not in s.split("[1]")[1][:80], s[-600:])
    ok("mode Web : la recherche d'extraits d'Open WebUI est coupée pour cette question", b["features"]["web_search"] is False)
    ok("la source citée est la page lue", [e["data"]["source"]["url"] for e in ev if e["type"] == "citation"] == [C], ev)
    ok("le blogue n'est jamais visité", not any("blogue" in u for u in Web.vues), Web.vues)
    ok("la question n'est pas modifiée", b["messages"][1]["content"] == q)
    n = len(Web.vues)
    asyncio.run(tour(x, corps(q)))
    ok("même question : réponse gardée 3 heures, aucune nouvelle requête", len(Web.vues) == n, Web.vues)
    x = brancher(R, P)
    x.valves.anonyme_requis = True  # même sans aucune sortie Internet permise
    b, ev = asyncio.run(tour(x, corps("Quels sont les prochains jours fériés au Québec ?")))
    ok("jours fériés : calculés ici, aucune requête sur Internet", "jour de Noël" in b["messages"][0]["content"] and not Web.vues and b["features"]["web_search"] is False, Web.vues)
    pas = "https://www.canada.ca/payer"
    vide_js = "<h1>Payer un passeport</h1><p>Le titre de voyage pour adulte comprend des frais consulaires de 25 $.</p><table><tr><th>Service</th><th>$ CA</th></tr><tr><td>Titre de voyage canadien pour adulte</td><td>[Nous n’avons pas pu charger les frais.]</td></tr></table><p><a href='/ailleurs'>Bureaux</a> <a href='/frais'>Consulter la liste des frais</a> <a href='https://exemple.com/frais'>Tarifs</a></p>"
    x = brancher([(pas, "Payer")], {pas: Rep(corps=vide_js), C: Rep(corps=FRAIS), "https://exemple.com/frais": Rep(corps=FRAIS)})
    b, ev = asyncio.run(tour(x, corps(q)))
    ok("montants non chargés : Ava suit « Consulter la liste des frais » du même site", "163,50 $" in b["messages"][0]["content"] and "25 $" not in b["messages"][0]["content"], b["messages"][0]["content"][-400:])
    ok("un seul clic de plus, jamais vers un autre site ni un lien sans rapport", Web.vues.count(C) == 1 and not any("exemple.com" in u or "ailleurs" in u for u in Web.vues), Web.vues)
    x = brancher([(pas, "Payer")], {pas: Rep(corps=vide_js.replace("/frais'>Consulter", "/rien'>Consulter"))})
    b, _ = asyncio.run(tour(x, corps(q)))
    ok("montants non chargés et rien de mieux : page écartée", b["features"]["web_search"] is True and "25 $" not in str(b["messages"]))
    lent = "https://www.canada.ca/lent"

    class Lent(Rep):
        async def __aenter__(self):
            await asyncio.sleep(30)
            return self
    x = brancher([(lent, "Lent"), (C, "Frais")], {**P, lent: Lent(corps=FRAIS)})
    t0 = time.time()
    b, _ = asyncio.run(tour(x, corps(q)))
    ok("un site très lent ne retient pas la réponse d'une page claire", "163,50 $" in b["messages"][0]["content"] and time.time() - t0 < 12, time.time() - t0)
    vieux = f"https://www.banqueducanada.ca/{AN - 1}/06/communique/"
    x = brancher([(vieux, "Taux directeur")], {vieux: Rep(corps=TAUX.replace("taux directeur", "taux de change"))})
    b, _ = asyncio.run(tour(x, corps("Quel est le taux de change de la Banque ?")))
    ok("communiqué d'une année passée : jamais lu", vieux not in Web.vues and b["features"]["web_search"] is True, Web.vues)
    fr = ("https://www.service-public.gouv.fr/passeport", "Passeport en France")
    x = brancher([fr, (C, "Frais")], {**P, fr[0]: Rep(corps=FRAIS.replace("163,50", "86").replace("</table>", "<tr><td>Titre de voyage canadien pour adulte</td><td>1 €</td><td>2 €</td></tr></table>"))})
    b, _ = asyncio.run(tour(x, corps(q)))
    ok("un site officiel d'un autre pays passe après ceux d'ici", "163,50 $" in b["messages"][0]["content"], b["messages"][0]["content"][-500:])
    pac = "https://www.dfo-mpo.gc.ca/permis"
    x = brancher([(pac, "Permis de pêche")], {pac: Rep(corps="<h1>Permis de pêche</h1><p>Un permis de pêche du Pacifique coûte 22,97 $.</p>")})
    b, _ = asyncio.run(tour(x, corps("Combien coûte un permis de pêche au Québec ?")))
    ok("lieu nommé absent de la page : page écartée, la recherche habituelle suit", b["features"]["web_search"] is True and "22,97" not in str(b), b)
    x = brancher(R[:2], P)
    b, ev = asyncio.run(tour(x, corps(q)))
    ok("aucune page officielle avec un prix : rien ne change, la recherche habituelle suit", b == corps(q), b)
    for nom, c in (("question sans valeur à chercher", corps("Pourquoi le ciel est bleu ?")), ("prix déjà donné (calcul)", corps("Si le prix est 20 $, combien coûtent 3 billets ?")),
                   ("mode Code", corps(q, "ava-famille-code")), ("fichier joint", corps(q, files=[{"id": "a", "type": "file"}])), ("détresse", corps("Combien coûte une corde ? Je veux mourir"))):
        x = brancher(R, P)
        x.valves.wikipedia = ""
        b, _ = asyncio.run(tour(x, c))
        ok(f"pas de lecture : {nom}", b.get("features", {}).get("web_search") is True and not any("canada.ca" in u for u in Web.vues), Web.vues)
    x = brancher(R, P)
    x.valves.anonyme_requis = True
    b, _ = asyncio.run(tour(x, corps(q)))
    ok("« anonyme requis » sans sortie RPV/Tor : aucune requête", not Web.vues and b["features"]["web_search"] is True, Web.vues)
    x = brancher(R, P)
    x.valves.mots_prives = "Voyage"
    asyncio.run(tour(x, corps(q)))
    ok("mot privé : aucune requête", not Web.vues, Web.vues)
    x = brancher(R, P)
    b, _ = asyncio.run(tour(x, corps(q, "ava-famille", web=False)))
    ok("mode conversation : la page officielle sert aussi", "163,50 $" in b["messages"][0]["content"])
    qt = "Combien coûte une voiture électrique neuve ?"
    x = brancher([("https://auto.example/prix", "Voiture électrique neuve : prix")], {})
    Web.resultats[0]["content"] = "Une voiture électrique neuve coûte en moyenne 55 000 $ selon ce guide des prix de voitures."
    x.valves.wikipedia = ""
    b, _ = asyncio.run(tour(x, corps(qt, "ava-famille", web=False)))
    ok("conversation, sans page officielle : la vérification habituelle suit, avec UNE seule recherche", "55 000 $" in b["messages"][0]["content"] and sum("/search" in u for u in Web.vues) == 1, (Web.vues, b["messages"][0]["content"][-300:]))
    x = brancher(R, P)
    x.valves.page_officielle = False
    b, _ = asyncio.run(tour(x, corps(q)))
    ok("réglage coupé : rien ne change", b == corps(q))


def affichage():
    x = f.Filter()
    for avant, apres in (("Le taux est de **2\u202f,75\u202f%**.", "Le taux est de **2,75\u202f%**."), ("16 ,60 $", "16,60 $"), ("Un, deux , trois", "Un, deux , trois"), ("**sable\u2011igloo\u20117\u2011orage**, 1\u2011888\u2011495", "**sable-igloo-7-orage**, 1-888-495"), ("10 \u2013 20 \u2011 non", "10 \u2013 20 \u2011 non"), ("```\na[1 ,2]\n```", "```\na[1 ,2]\n```")):
        b = {"model": "ava-famille-web", "messages": [{"role": "user", "content": "Bonjour"}, {"role": "assistant", "content": avant, "output": [{"type": "message", "content": [{"text": avant}]}]}]}
        r = asyncio.run(x.outlet(b))["messages"][1]
        ok(f"nombre propre : {avant[:24]!r}", r["content"] == apres and r["output"][0]["content"][0]["text"] == apres, r)


def mot_de_passe():
    async def tour(x, b):
        async def emit(e):
            pass
        return await x.inlet(b, {"id": "1", "role": "admin", "name": "Zoé"}, emit, None, None), None
    for q in ("C'est quoi un bon mot de passe pour mon compte Fortnite ?", "Donne-moi un exemple de mot de passe", "Aide-moi à trouver un mot de passe pour Roblox",
              "cree moi un mot de passe solide", "Est-ce que chien2026! est un bon mot de passe ?", "What's a good password for my Epic account?", "Comment choisir une phrase de passe ?", "un mdp sécuritaire pour ma banque"):
        ok(f"mot de passe, reconnu : {q}", f.veut_mot_de_passe(f._norm(q)))
    for q in ("J'ai oublié mon mot de passe Facebook", "Comment réinitialiser un mot de passe solide ?", "Comment changer mon mot de passe dans Ava ?", "Trouve le mot de passe de mon ami",
              "Comment deviner son mot de passe ?", "Est-ce une bonne idée de partager mon mot de passe Netflix ?", "Où trouver un mot de passe enregistré ?", "How can I reset my password?", "Un bon film pour ce soir ?", "How to hack a good password"):
        ok(f"mot de passe, laissé tel quel : {q}", not f.veut_mot_de_passe(f._norm(q)))
    ok("mots : sans accent ni doublon, au moins 100", all(len(set(m)) == len(m) >= 100 and all(x.isascii() and x.isalpha() and x.islower() for x in m) for m in (f.MOTS_FR, f.MOTS_EN)), (len(f.MOTS_FR), len(f.MOTS_EN), [x for m in (f.MOTS_FR, f.MOTS_EN) for x in m if not x.isascii() or m.count(x) > 1]))
    a, b, c = f.phrases_de_passe()
    ok("phrases : 5 mots différents, jamais les mêmes", len(set(a.split("-"))) == 5 and a != b and f.phrases_de_passe()[0] != a, (a, b))
    ok("variante : une majuscule et un chiffre seul entre des mots", c[0].isupper() and sum(x.isdigit() for x in c) == 1 and not c[-1].isdigit(), c)
    q = "C'est quoi un bon mot de passe pour mon compte Fortnite ?"
    for web in (False, True):
        x = brancher([], {})
        b, _ = asyncio.run(tour(x, corps(q, "ava-famille-web" if web else "ava-famille", web=web)))
        n = b["messages"][0]["content"]
        ok(f"filtre (web={web}) : exemples donnés, aucune requête", "tirer ces phrases de passe" in n and not Web.vues and not b["features"].get("web_search"), (Web.vues, n[-200:]))
        ok(f"filtre (web={web}) : note complète", "{" not in n.split("tirer ces phrases")[-1], n[-300:])
    x = brancher([], {})
    b, _ = asyncio.run(tour(x, corps("What's a good password for my game?", "ava-famille", web=False)))
    n = b["messages"][0]["content"]
    ok("question en anglais : mots anglais", any(w in f.MOTS_EN for w in n.split("- ")[1].strip().split("-")) and all(w in f.MOTS_EN for w in n.split("\n- ")[1].strip().split("-")), n[:400])
    x = brancher([], {})
    ok("autre modèle : rien ne change", asyncio.run(tour(x, corps(q, "autre-modele", web=False)))[0] == corps(q, "autre-modele", web=False))


affichage()
mot_de_passe()
lecture()
choix()
feries()
adresses()
securite()
filtre()
print(f"\n{bons} réussis, {mauvais} échecs")
sys.exit(1 if mauvais else 0)
