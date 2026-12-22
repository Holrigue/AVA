"""
title: Ava – Recherche
description: Relais privé vers SearXNG pour la page « Recherche » d'Ava (moteur de recherche). Reçoit une requête en JSON, renvoie les résultats en JSON. Filtre selon l'âge : toujours strict pour les enfants ; modéré par défaut et réglable (strict ou désactivé) pour les ados et les adultes. Les vignettes d'images sont téléchargées ici (le navigateur ne contacte pas les sites). Encadré « En bref » tiré du savoir local d'Ava ou de Wikipédia ; hors ligne, le savoir local répond. Aucun témoin, aucun modèle d'IA ; rien n'est enregistré.
author: Ava (Claude, 2026-12-17)
version: 1.3
"""
# Installé par scripts/owui_recherche.py. Appel : POST /api/chat/completions, model « ava_recherche », dernier message =
# {"q": "...", "cat": "general|news|images|videos", "page": 1, "time": ""|"day"|"week"|"month"|"year"}.
import asyncio
import base64
import json
from pathlib import Path
import re
import time
from urllib.parse import unquote, urlparse

import aiohttp
from pydantic import BaseModel, Field

try:
    from open_webui.models.groups import Groups
except Exception:  # pragma: no cover
    Groups = None

CATS = {"general", "news", "images", "videos"}
# Petits mots de question : un dictionnaire qui ne définit que l'un d'eux n'est pas un résultat utile (« comment », « pourquoi »…)
STOP = {"comment", "pourquoi", "quoi", "quel", "quelle", "quels", "quelles", "combien", "qui", "est", "les", "des", "une", "how", "what", "why",
        "where", "when", "which", "the", "sont", "faire", "peut", "dans", "pour", "avec", "sur"}
# Moteurs préférés du projet (2026-12-18) : à pertinence égale, leurs résultats passent devant ceux de Google et Bing.
PREFERES = ("brave", "duckduckgo")
# Banc du 2026-12-21. Enfants : les réseaux sociaux et forums (Reddit, Facebook…) ne sont pas faits pour eux, même avec
# le filtre strict. Enfants et ados : les fiches de commerces que Google glisse dans les « Recherches liées »
# (« Capt'n Vape Joliette 4,5 (46) Magasin… Ouvert ») sont retirées ; les adultes les gardent (heures d'ouverture utiles).
SOCIAUX_ENFANT = ("reddit.com", "facebook.com", "fb.com", "instagram.com", "tiktok.com", "x.com", "twitter.com", "threads.net",
                  "discord.com", "discord.gg", "4chan.org", "snapchat.com", "tumblr.com", "pinterest.com", "quora.com", "kick.com", "twitch.tv")
FICHE_COMMERCE = re.compile(r"\b(ouvert|fermé|ferme à|ouvre à|ouvert 24 h)\b|\d,\d\s*\(\d+\)|⋅|·\s*(magasin|boutique|bar|restaurant)", re.I)


def _social(host):
    h = (host or "").lower().removeprefix("www.").removeprefix("m.")
    return any(h == d or h.endswith("." + d) for d in SOCIAUX_ENFANT)


CACHE_S = 600  # une même recherche dans les 10 minutes ne réinterroge pas les moteurs (moins de blocages de Brave et DuckDuckGo)
SAVOIR_FILE = "/app/backend/data/cache/ava-savoir-local.json"  # savoir local partagé avec le filtre « Ava vérifie » (2026-12-21)
UA = "AvaVerif/1.0 (https://github.com/Holrigue/AVA)"  # politique de Wikimédia : agent identifiable (la page du projet)
DICO = ("dictionnaire", "dictionary", "definition", "définition", "d%c3%a9finition", "usito", "wiktionary", "larousse.fr/dictionnaires")


def _mots(t):
    import re
    return {w for w in re.findall(r"[\wàâäçéèêëîïôöùûüÿœ'-]+", (t or "").lower()) if len(w) > 3 and w not in STOP}


def _trier(res, q):
    """Pertinence légère : les résultats qui contiennent les vrais mots de la question passent devant ; ceux qui n'en
    contiennent aucun (bruit d'un moteur qui a cherché « pourquoi » seul) sont écartés. L'ordre des moteurs est gardé sinon."""
    mots = {w.rstrip("s") for w in _mots(q)}
    if len(mots) < 2:
        return res
    def score(x):
        t = {w.rstrip("s") for w in _mots(x["title"] + " " + x["content"] + " " + x["url"])}
        return len(mots & t)
    gardes = [(score(x), i, x) for i, x in enumerate(res)]
    gardes = [g for g in gardes if g[0] > 0] or gardes
    seuil = max(1, (len(mots) + 1) // 2)
    return [x for _, _, x in sorted(gardes, key=lambda g: (g[0] < seuil, not g[2].get("pref"), g[1]))]


def _preferes(res):
    """Moins de deux vrais mots (pas de tri de pertinence) : les moteurs préférés passent quand même devant, ordre gardé sinon."""
    return sorted(res, key=lambda x: not x.get("pref"))


def _date(x, u):
    """Date de publication (ISO) : publishedDate de SearXNG ; sinon le texte de Bing News (« Il y a 2 jours | Le Devoir », « 30/11/2026 | … ») ;
    sinon la date écrite dans l'adresse (/2026/12/16/). Brave News et Google News n'en donnent aucune. Vide si inconnue (2026-12-18)."""
    import re
    from datetime import datetime, timedelta, timezone
    d = x.get("publishedDate")
    if d:
        return str(d)
    now = datetime.now(timezone.utc)
    meta = (x.get("metadata") or "").split("|")[0].strip().lower()
    m = re.search(r"(?:il y a\s*)?(\d+)\s*(minutes?|min|heures?|h|jours?|j|semaines?|sem|mois|hours?|days?|weeks?|months?)\b(?:\s*ago)?", meta)
    if m and ("il y a" in meta or "ago" in meta or re.fullmatch(r"\d+\s*\w+", meta)):
        n, unit = int(m.group(1)), m.group(2)
        delta = (timedelta(minutes=n) if unit.startswith("min") else timedelta(hours=n) if unit.startswith(("h", "heure", "hour"))
                 else timedelta(weeks=n) if unit.startswith(("sem", "week")) else timedelta(days=30 * n) if unit.startswith(("mois", "month"))
                 else timedelta(days=n))
        return (now - delta).isoformat()
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", meta)
    if m:
        try:
            return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), 12, tzinfo=timezone.utc).isoformat()
        except ValueError:
            pass
    m = re.search(r"/(20\d\d)[/-](0?[1-9]|1[0-2])[/-](0?[1-9]|[12]\d|3[01])(?:/|-|$)", urlparse(u).path)
    if m:
        try:
            t = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), 12, tzinfo=timezone.utc)
            return t.isoformat() if t <= now + timedelta(days=1) else ""
        except ValueError:
            pass
    return ""


async def _lire(r, limite):
    """Lit la réponse jusqu'au bout (au plus limite + 1 octets). content.read(n) d'aiohttp renvoie seulement ce qui est déjà
    arrivé : les vignettes étaient tronquées (images à moitié grises ou vides). Corrigé le 2026-12-18."""
    buf = bytearray()
    async for chunk in r.content.iter_chunked(65536):
        buf += chunk
        if len(buf) > limite:
            break
    return bytes(buf)


def _plat(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")


def _cles(t):
    """Mots porteurs (sans accents, au singulier approché), pour comparer une requête et un titre."""
    import re
    return {_plat(w).rstrip("s") for w in re.findall(r"[\wÀ-ÿœŒ-]+", (t or "").replace("'", " ")) if len(w) > 2 and _plat(w) not in STOP}


def _meme_sujet(q, titre):
    """L'encadré doit parler exactement du sujet cherché : le titre (sans précision entre parenthèses) est contenu dans la
    requête et en couvre l'essentiel (« pâté chinois » → Pâté chinois ; « restaurants à Laval » → rien)."""
    mq, mt = _cles(q), _cles(titre.split(" (")[0])
    return bool(mq and mt and mt <= mq and (len(mt) / len(mq) > 0.5 or (len(mt) >= 2 and len(mt) / len(mq) >= 0.5)))


def _dico_inutile(u, q):
    low = unquote(u).lower()
    if not any(k in low for k in DICO) or len(q.split()) < 3:
        return False
    last = [seg for seg in urlparse(low).path.split("/") if seg and not seg.isdigit()][-1:] or [""]
    return last[0] in STOP


class Pipe:
    class Valves(BaseModel):
        searxng_url: str = Field(default="http://host.docker.internal:8080/search", description="Adresse de SearXNG")
        langue: str = Field(default="fr-CA")
        groupe_enfants: str = Field(default="Enfants")
        groupe_ados: str = Field(default="Ados")
        vignettes_max: int = Field(default=60, description="Vignettes d'images téléchargées par page (16 à la fois)")
        wikipedia: str = Field(default="fr", description="Encadré « En bref » tiré de Wikipédia (langue ; vide : jamais)")
        proxy: str = Field(default="", description="Sortie RPV/Tor pour Wikipédia (http://hôte:port), la même que celle de SearXNG")

    def __init__(self):
        self.valves = self.Valves()
        self._cache = {}
        self._res = {}  # mémoire des recherches : clé -> (heure, réponse)
        self._savoir = (None, [])

    def _fiches(self, q):
        """Fiches du savoir local dont le nom (ou un autre nom) est le sujet de la requête."""
        import os
        try:
            mt = os.path.getmtime(SAVOIR_FILE)
            if self._savoir[0] != mt:
                with open(SAVOIR_FILE, encoding="utf-8") as f:
                    d = json.load(f)
                self._savoir = (mt, d.get("fiches", d) if isinstance(d, dict) else d)
        except Exception:
            return []
        out = []
        for f in self._savoir[1]:
            noms = [f.get("title", "")] + list(f.get("alias") or [])
            if any(_meme_sujet(q, n) for n in noms):
                out.append(f)
        return sorted(out, key=lambda f: -len(_cles(f.get("title", ""))))[:3]

    @staticmethod
    def _bref_de(f):
        return {"title": f["title"].split(" (")[0] if f.get("host") != "savoir local" else f["title"],
                "content": (f.get("text") or "")[:600], "url": f.get("url") or "", "attributes": []}

    async def _wiki_bref(self, s, q):
        """Encadré « En bref » de Wikipédia (SearXNG n'en donne plus : son moteur Wikipédia ne se charge pas)."""
        if not self.valves.wikipedia:
            return None
        try:
            params = {"action": "query", "format": "json", "formatversion": "2", "generator": "search", "gsrsearch": q,
                      "gsrlimit": "3", "gsrnamespace": "0", "prop": "extracts|info", "exintro": "1", "explaintext": "1",
                      "exlimit": "3", "inprop": "url", "redirects": "1"}
            async with s.get(f"https://{self.valves.wikipedia}.wikipedia.org/w/api.php", params=params,
                             headers={"User-Agent": UA, "Api-User-Agent": UA}, proxy=self.valves.proxy.strip() or None,
                             timeout=aiohttp.ClientTimeout(total=4)) as r:
                d = await r.json(content_type=None)
            for p in sorted((d.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 99)):
                ext = (p.get("extract") or "").strip()
                if len(ext) > 80 and "peut désigner" not in ext[:300] and _meme_sujet(q, p.get("title", "")):
                    return {"title": p["title"].split(" (")[0], "content": ext[:600].rsplit(" ", 1)[0] + "…" if len(ext) > 600 else ext,
                            "url": p.get("fullurl") or "", "attributes": []}
        except Exception:
            return None
        return None

    async def _filtres_permis(self, user, profil):
        """Valeurs SafeSearch permises : réglage de la personne dans « Ma famille » (gardien ava_famille), sinon selon l'âge."""
        if profil == "enfant":
            return [2]
        niveau = {"ado": "modere"}.get(profil, "standard")
        try:
            from open_webui.env import DATA_DIR
            fam = json.loads((Path(DATA_DIR) / "ava-famille" / "famille.json").read_text(encoding="utf-8"))
            m = next((x for x in fam.get("membres") or [] if x.get("id") == (user or {}).get("id")), None) if fam.get("migre") else None
            if m and (m.get("effectifs") or {}).get("filtreWeb") in ("strict", "modere", "standard"):
                niveau = m["effectifs"]["filtreWeb"]
        except Exception:
            pass
        return {"strict": [2], "modere": [1, 2], "standard": [0, 1, 2]}[niveau]

    async def _profil(self, user):
        if not user or user.get("role") == "admin" or Groups is None:
            return "adulte"
        uid = user.get("id")
        c = self._cache.get(uid)
        if c and time.time() - c[1] < 60:
            return c[0]
        try:
            names = {g.name for g in await Groups.get_groups_by_member_id(uid)}
        except Exception:
            names = set()
        p = "enfant" if self.valves.groupe_enfants in names else "ado" if self.valves.groupe_ados in names else "adulte"
        self._cache[uid] = (p, time.time())
        return p

    @staticmethod
    async def _thumb(s, url):
        if not url or not url.startswith(("http://", "https://")):
            return None
        try:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=5)) as r:
                ct = r.headers.get("content-type", "").split(";")[0]
                if r.status != 200 or not ct.startswith("image/"):
                    return None
                data = await _lire(r, 700_000)
                if len(data) > 700_000 or len(data) < 200:  # trop lourde (serait tronquée) ou vide : écartée
                    return None
                return f"data:{ct};base64," + base64.b64encode(data).decode()
        except Exception:
            return None

    @staticmethod
    async def _date_page(s, url):
        """Actualités sans date (Brave News) : lit la date de publication dans le début de la page de l'article (2026-12-18)."""
        import re
        try:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=2.5), headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"}) as r:
                if r.status != 200 or "html" not in r.headers.get("content-type", ""):
                    return ""
                html = (await _lire(r, 200_000))[:200_000].decode("utf-8", "ignore")
        except Exception:
            return ""
        for pat in (r'property=["\']article:published_time["\'][^>]*content=["\']([^"\']+)', r'content=["\']([^"\']+)["\'][^>]*property=["\']article:published_time',
                    r'"datePublished"\s*:\s*"([^"]+)"', r'itemprop=["\']datePublished["\'][^>]*(?:content|datetime)=["\']([^"\']+)', r'<time[^>]*datetime=["\']([^"\']+)'):
            m = re.search(pat, html, re.I)
            if m and re.match(r"20\d\d-\d\d-\d\d", m.group(1).strip()):
                return m.group(1).strip()
        return ""

    async def pipe(self, body: dict, __user__: dict = None) -> str:
        t0 = time.time()
        try:
            req = json.loads((body.get("messages") or [{}])[-1].get("content") or "{}")
        except Exception:
            req = {}
        q = str(req.get("q") or "").strip()[:300]
        profil = await self._profil(__user__)
        cat = req.get("cat") if req.get("cat") in CATS else "general"
        if profil == "enfant" and cat == "videos":
            cat = "general"
        # Filtre (0 aucun, 1 modéré, 2 strict ; modéré par défaut), imposé ICI selon la personne (plan famille, 2026-12-21) :
        # enfant toujours strict ; ado au choix entre modéré et strict ; « aucun » seulement pour un adulte, ou pour un ado
        # dont un parent a allégé l'encadrement et choisi ce filtre (16 ou 17 ans). La valeur envoyée par l'appareil n'est
        # qu'un souhait : un appareil partagé ne peut pas couper le filtre d'un jeune.
        permis = await self._filtres_permis(__user__, profil)
        voulu = req.get("safe") if req.get("safe") in (0, 1, 2) else 1
        safe = voulu if voulu in permis else min(permis)  # plus bas que permis : le plus doux des choix permis (ado : modéré)
        out = {"q": q, "cat": cat, "profil": profil, "safe": safe, "filtres": permis, "results": [], "suggestions": [], "infobox": None, "answers": []}
        if not q:
            return json.dumps(out, ensure_ascii=False)
        cle = json.dumps([q.lower(), cat, safe, req.get("page") or 1, req.get("time") or "", profil], ensure_ascii=False)
        vu = self._res.get(cle)
        if vu and time.time() - vu[0] < CACHE_S:
            o = dict(vu[1]); o["ms"] = int((time.time() - t0) * 1000); o["cache"] = True
            return json.dumps(o, ensure_ascii=False)
        params = {"q": q, "format": "json", "categories": cat, "safesearch": safe, "language": self.valves.langue,
                  "pageno": max(1, min(int(req.get("page") or 1), 10))}
        if req.get("time") in ("day", "week", "month", "year"):
            params["time_range"] = req["time"]
        locales = self._fiches(q) if cat == "general" and params["pageno"] == 1 else []
        bref = None
        try:
            # Aucun témoin gardé ni envoyé (2026-12-21) : les sites ne peuvent pas relier deux recherches.
            async with aiohttp.ClientSession(trust_env=True, cookie_jar=aiohttp.DummyCookieJar()) as s:
                wiki = (asyncio.create_task(self._wiki_bref(s, q)) if cat == "general" and params["pageno"] == 1 and not locales
                        and len(_cles(q)) >= 1 else None)
                try:
                    async with s.get(self.valves.searxng_url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as r:
                        d = await r.json(content_type=None)
                finally:
                    if wiki:
                        bref = await wiki
                res = []
                for x in d.get("results", []):
                    u = x.get("url") or ""
                    p = urlparse(u)
                    # liens cassés de certains moteurs (Google, Brave : « http:///url?… ») et dictionnaires hors sujet
                    if not u.startswith(("http://", "https://")) or not p.netloc or _dico_inutile(u, q):
                        continue
                    res.append({"title": (x.get("title") or "").strip()[:200], "url": u, "host": p.netloc.removeprefix("www."),
                                "path": p.path[:80], "content": (x.get("content") or "").strip()[:420],
                                "date": _date(x, u), "engine": x.get("engine") or "",
                                "pref": any(str(e).startswith(PREFERES) for e in (x.get("engines") or [x.get("engine") or ""])),
                                "thumb": x.get("thumbnail_src") or x.get("img_src") or x.get("thumbnail") or "",
                                "length": x.get("length") or "", "author": x.get("author") or ""})
                vus, uniques = set(), []  # doublons : même site et même titre (adresses qui ne diffèrent que par un paramètre)
                for r_ in res:
                    k = (r_["host"], r_["title"].lower())
                    if k not in vus:
                        vus.add(k); uniques.append(r_)
                res = uniques
                if cat in ("general", "news", "videos"):  # vidéos ajoutées le 2026-12-18 (« pâté chinois » donnait « pâte à crêpes » en tête)
                    res = _trier(res, q)
                    if len({w.rstrip("s") for w in _mots(q)}) < 2:
                        res = _preferes(res)
                if cat == "news":
                    sans = [r_ for r_ in res[:20] if not r_["date"]]
                    for r_, dt in zip(sans, await asyncio.gather(*[self._date_page(s, r_["url"]) for r_ in sans])):
                        r_["date"] = dt
                if cat in ("images", "videos"):
                    n = self.valves.vignettes_max
                    sem = asyncio.Semaphore(16)
                    async def _une(u):
                        async with sem:
                            return await self._thumb(s, u)
                    thumbs = await asyncio.gather(*[_une(r_["thumb"]) for r_ in res[:n]])
                    for r_, th in zip(res[:n], thumbs):
                        r_["thumb"] = th or ""
                    res = [r_ for r_ in res[:n] if r_["thumb"]] if cat == "images" else res
                else:
                    for r_ in res:
                        r_["thumb"] = ""
                if profil == "enfant":
                    res = [r_ for r_ in res if not _social(r_["host"])]
                out["results"] = res
                sugg = [x for x in (d.get("suggestions") or []) if isinstance(x, str)]
                if profil in ("enfant", "ado"):
                    sugg = [x for x in sugg if not FICHE_COMMERCE.search(x)]
                out["suggestions"] = sugg[:8]
                out["answers"] = [a if isinstance(a, str) else a.get("answer", "") for a in (d.get("answers") or [])][:2]
                ib = (d.get("infoboxes") or [None])[0]
                if ib:
                    out["infobox"] = {"title": ib.get("infobox", ""), "content": (ib.get("content") or "")[:600],
                                      "url": ib.get("id") or "", "attributes": [{"label": a.get("label", ""), "value": str(a.get("value", ""))[:80]} for a in (ib.get("attributes") or [])[:5]]}
                elif locales:
                    out["infobox"] = self._bref_de(locales[0])
                elif bref:
                    out["infobox"] = bref
        except Exception as e:
            if locales:  # hors ligne ou moteur en panne : le savoir local répond quand même
                out["infobox"] = self._bref_de(locales[0])
                out["results"] = [{"title": f["title"], "url": f.get("url") or "", "host": (f.get("host") or "savoir local").removeprefix("www."),
                                   "path": "", "content": (f.get("text") or "")[:420], "date": "", "engine": "savoir local", "pref": False,
                                   "thumb": "", "length": "", "author": ""} for f in locales]
                out["hors_ligne"] = True
            else:
                out["error"] = f"La recherche n'a pas abouti ({type(e).__name__})."
        out["ms"] = int((time.time() - t0) * 1000)
        if not out.get("error") and out["results"]:
            if len(self._res) > 40:  # les pages d'images pèsent quelques Mo : on garde les plus récentes
                for k in sorted(self._res, key=lambda k: self._res[k][0])[:20]:
                    self._res.pop(k, None)
            self._res[cle] = (time.time(), out)
        return json.dumps(out, ensure_ascii=False)
