"""
title: Ava – Mes sources
author: Ava
version: 1.0
description: Répond seulement à partir des documents choisis, avec une citation par affirmation. Tout reste sur l'ordinateur.
"""
# Mode « Mes sources » : un corpus (cours, articles, papiers de la maison), des réponses tirées seulement de lui.
#
# 1. Sources : bases jointes avec « # », fichiers joints au message, savoir attaché au modèle ou au dossier.
#    Chaque base est filtrée selon les droits de la personne (un enfant ne lit pas la base privée d'un parent).
# 2. Garde de vie privée : la lecture des documents (vecteurs) et le modèle doivent tourner sur l'ordinateur ou
#    le réseau de la maison. Sinon, Ava refuse clairement et n'envoie rien.
# 3. Recherche dans les documents, en local. Aucun passage plausible : « pas dans tes sources », sans même
#    consulter le modèle.
# 4. Le modèle reçoit les passages numérotés et une consigne stricte. S'il juge que la réponse n'y est pas, il
#    écrit un marqueur, remplacé par le même refus. Une réponse sans citation reçoit un avertissement.
# Aucune recherche web, aucune vérification en ligne : ce mode ne parle qu'à Open WebUI et à Ollama.
import asyncio
import inspect
import ipaddress
import json
import os
import re
import socket
from urllib.parse import urlparse

import aiohttp
from pydantic import BaseModel, Field

try:
    from open_webui.models.config import Config
except Exception:  # hors d'Open WebUI (tests)
    Config = None
try:
    from open_webui.retrieval.utils import filter_accessible_collections, query_collection
except Exception:
    filter_accessible_collections = query_collection = None
try:
    from open_webui.models.users import Users
except Exception:
    Users = None
try:
    from open_webui.retrieval.vector.factory import VECTOR_DB_CLIENT
except Exception:
    VECTOR_DB_CLIENT = None

MARQUEUR = "HORS_SOURCES"
SANS_SOURCE = ("Pour répondre seulement avec tes sources, choisis-les d'abord : tape « # » dans la boîte de message, "
               "puis choisis une base de documents, ou joins un fichier à ton message.")
PAS_TROUVE = ("Je ne trouve pas ça dans tes sources ({ou}).\n\n"
              "Essaie avec d'autres mots, ou ajoute le document qui en parle.")
EXTERNE = ("« Mes sources » est en pause : {quoi} passe par un service hors de la maison ({hote}). Pour garder tes "
           "documents privés, Ava ne l'utilise pas. L'adulte responsable peut changer ce réglage dans l'administration.")
REFUS_ACCES = "Tu n'as pas accès à {n} des sources choisies ; Ava les a laissées de côté."
SANS_CITATION = "\n\n> ⚠️ Cette réponse ne cite aucune source : vérifie-la dans tes documents avant de t'y fier."
MAUVAISE_CITATION = "\n\n> ⚠️ Certaines citations ne correspondent à aucune source trouvée : vérifie-les."

CONSIGNE = """Tu es Ava, en mode « Mes sources ». Tu réponds UNIQUEMENT à partir des sources numérotées fournies avec la question, tirées des documents choisis par la personne.

Règles :
1. Chaque phrase qui donne une information se termine par le numéro de la source qui la soutient, entre crochets : [1], [2]. Plusieurs sources : [1][3].
2. N'ajoute AUCUNE connaissance extérieure aux sources, même si tu la connais, même pour compléter ou donner un exemple.
3. Si les sources ne permettent pas de répondre à la question, écris seulement : HORS_SOURCES
4. Si les sources ne répondent qu'en partie, donne la partie soutenue, puis dis en une phrase ce que les sources ne disent pas.
5. Réponds dans la langue de la question, même si les sources sont dans une autre langue. Une citation mot à mot reste dans sa langue, entre guillemets.
6. Reste fidèle au sens : pas d'exagération, pas de conclusion que les sources ne tirent pas. Attribue chaque opinion ou interprétation à son auteur (« selon … »). Si des sources ou des auteurs se contredisent, dis-le clairement, sans fusionner leurs positions.
7. Pour résumer ou comparer, appuie-toi seulement sur les sources fournies et dis qu'il s'agit des extraits trouvés, pas du document au complet.
8. Sois complète : utilise toutes les sources qui aident à répondre (pas seulement la première), organise la réponse (courte liste si utile) et va droit au but."""

CONTEXTE = re.compile(r"<context>.*?</context>|<source\b.*?</source>", re.S | re.I)
PENSEE = re.compile(r"<think>.*?</think>\s*", re.S)
CITATION = re.compile(r"\[(\d{1,2})\]")


def _texte(c):
    if isinstance(c, list):
        return " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") in ("text", None))
    return c or ""


def _hote_local(url, permis=()):
    """Vrai si l'hôte de l'URL est l'ordinateur ou le réseau de la maison (ou permis par l'adulte)."""
    h = urlparse(url if "://" in url else "http://" + url).hostname or ""
    if not h:
        return False, url or "adresse inconnue"
    if h in permis:
        return True, h
    try:
        ips = {a[4][0].split("%")[0] for a in socket.getaddrinfo(h, None)}
    except OSError:
        return False, h
    ok = bool(ips) and all((lambda x: x.is_private or x.is_loopback or x.is_link_local)(ipaddress.ip_address(i)) for i in ips)
    return ok, h


def collections(files, meta):
    """Noms des collections à interroger et leur étiquette lisible, sans doublon."""
    items = list(files or [])
    modele = (meta or {}).get("model") or {}
    items += ((modele.get("info") or {}).get("meta") or {}).get("knowledge") or []
    items += (meta or {}).get("folder_knowledge") or []
    noms, etiquettes = [], {}
    for it in items:
        if not isinstance(it, dict):
            continue
        t, i = it.get("type"), it.get("id")
        if t == "collection" and i:
            cles = [i]
        elif t == "file" and i:
            cles = [it.get("collection_name") or f"file-{i}"]
        else:
            cles = [it["collection_name"]] if it.get("collection_name") else list(it.get("collection_names") or [])
        nom = it.get("name") or ((it.get("file") or {}).get("filename")) or ((it.get("meta") or {}).get("name")) or "document"
        for c in cles:
            if c and c not in etiquettes:
                noms.append(c)
                etiquettes[c] = nom
    return noms, etiquettes


def question(messages):
    """Dernière question ; une suite courte (« et au chapitre 3 ? ») garde la question d'avant pour la recherche."""
    users = [_texte(m.get("content")).strip() for m in messages or [] if m.get("role") == "user"]
    users = [u for u in users if u]
    if not users:
        return "", ""
    q = users[-1]
    recherche = q
    if len(users) > 1 and len(q.split()) <= 5:
        recherche = f"{users[-2]} {q}"
    return q, recherche


def passages(res, score_min, etiquettes):
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    scores = (res.get("distances") or [[]])[0]
    out, vus = [], {}
    for d, m, s in zip(docs, metas, scores):
        if not d or (s is not None and s < score_min):
            continue
        m = m or {}
        doc = m.get("name") or m.get("source") or etiquettes.get(m.get("collection_name"), "document")
        doc = os.path.basename(str(doc))
        page = m.get("page_label") or (m.get("page") + 1 if isinstance(m.get("page"), int) else None)
        lieu = f"{doc}, p. {page}" if page else doc
        vus[lieu] = vus.get(lieu, 0) + 1
        if vus[lieu] > 1:
            lieu = f"{lieu} ({vus[lieu]})"
        out.append({"texte": d.strip(), "brut": d, "lieu": lieu, "score": s, "url": m.get("source") or "",
                    "file_id": m.get("file_id"), "debut": m.get("start_index")})
    return out


def _debut(m):
    try:
        return int((m or {}).get("start_index") or 0)
    except (TypeError, ValueError):
        return 0


def elargir(srcs, morceaux_de, max_car=2400):
    """Ajoute à chaque passage le morceau d'avant et celui d'après dans le même document (une section entière
    plutôt qu'une phrase isolée). morceaux_de(file_id) → [(texte, metadata)]. Un passage déjà couvert par
    l'élargissement d'un meilleur passage est retiré."""
    caches, couverts, out = {}, set(), []
    for p in srcs:
        fid = p.get("file_id")
        if not fid:
            out.append(p)
            continue
        if fid not in caches:
            caches[fid] = sorted(morceaux_de(fid) or [], key=lambda x: _debut(x[1]))
        items = caches[fid]
        textes = [t for t, _ in items]
        i = next((k for k, (t, m) in enumerate(items) if t == p.get("brut")), None)
        if i is None and p.get("debut") is not None:
            i = next((k for k, (t, m) in enumerate(items) if str((m or {}).get("start_index")) == str(p["debut"])), None)
        if i is None:
            out.append(p)
            continue
        if (fid, i) in couverts:
            continue
        lo, hi = max(0, i - 1), min(len(textes), i + 2)
        couverts.update((fid, k) for k in range(lo, hi))
        texte = "\n".join(t.strip() for t in textes[lo:hi])
        if len(texte) > max_car:  # centré sur le passage trouvé
            centre = texte.find(p["texte"][:80])
            debut = max(0, min(centre - max_car // 3, len(texte) - max_car)) if centre >= 0 else 0
            texte = ("…" if debut else "") + texte[debut:debut + max_car] + "…"
        out.append(dict(p, texte=texte))
    return out


def messages_modele(body, q, srcs, consigne_profil=""):
    systeme = CONSIGNE
    if consigne_profil:
        systeme += "\n\nConsigne de la personne (ton, âge) à respecter aussi :\n" + consigne_profil
    msgs = [{"role": "system", "content": systeme}]
    hist = [m for m in body.get("messages") or [] if m.get("role") in ("user", "assistant")][-7:-1]
    msgs += [{"role": m["role"], "content": CONTEXTE.sub("", _texte(m.get("content")))[:2000]} for m in hist]
    bloc = "\n\n".join(f"[{n}] ({p['lieu']})\n{p['texte'][:1800]}" for n, p in enumerate(srcs, 1))
    msgs.append({"role": "user", "content": f"Sources :\n\n{bloc}\n\nQuestion : {q}"})
    return msgs


def verifier_citations(texte, n):
    nums = [int(x) for x in CITATION.findall(texte)]
    if not nums:
        return SANS_CITATION
    if any(x < 1 or x > n for x in nums):
        return MAUVAISE_CITATION
    return ""


class Pipe:
    class Valves(BaseModel):
        modele: str = Field(default="ava:latest", description="Modèle Ollama qui rédige la réponse")
        ollama_url: str = Field(default="", description="Adresse d'Ollama ; vide = celle d'Open WebUI")
        passages: int = Field(default=6, description="Nombre de passages lus par question")
        score_min: float = Field(default=0.70, description="Score minimal d'un passage (0 à 1)")
        temperature: float = Field(default=0.2)
        num_ctx: int = Field(default=8192)
        hotes_permis: str = Field(default="", description="Hôtes hors maison permis par l'adulte (virgules). Vide = aucun")

    def __init__(self):
        self.valves = self.Valves()

    async def _config(self, cle, defaut=None):
        if Config is None:
            return defaut
        try:
            r = Config.get(cle)
            r = await r if inspect.isawaitable(r) else r
            return defaut if r is None else r
        except Exception:
            return defaut

    async def _ollama_url(self):
        if self.valves.ollama_url.strip():
            return self.valves.ollama_url.strip().rstrip("/")
        return await self._ollama_owui()

    async def _ollama_owui(self):
        urls = await self._config("ollama.base_urls", None)
        if isinstance(urls, (list, tuple)) and urls:
            return str(urls[0]).rstrip("/")
        return (os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")

    async def _garde(self):
        """None si tout est local ; sinon le message de refus."""
        permis = {h.strip() for h in self.valves.hotes_permis.split(",") if h.strip()}
        moteur = (await self._config("rag.embedding_engine", "")) or ""
        if moteur not in ("", "ollama"):
            return EXTERNE.format(quoi="la lecture des documents", hote=moteur)
        if moteur == "ollama":
            u = (await self._config("rag.ollama.base_url", "")) or await self._ollama_owui()
            ok, h = _hote_local(u, permis)
            if not ok:
                return EXTERNE.format(quoi="la lecture des documents", hote=h)
        ok, h = _hote_local(await self._ollama_url(), permis)
        if not ok:
            return EXTERNE.format(quoi="le modèle d'IA", hote=h)
        return None

    async def _user_model(self, user):
        if Users is None or not user:
            return None
        r = Users.get_user_by_id(user.get("id"))
        return await r if inspect.isawaitable(r) else r

    async def _chercher(self, request, noms, recherche, um):
        emb = request.app.state.EMBEDDING_FUNCTION
        return await query_collection(request, collection_names=noms, queries=[recherche],
                                      embedding_function=lambda q, prefix: emb(q, prefix=prefix, user=um),
                                      k=self.valves.passages, user=um)

    def _morceaux(self, noms):
        def morceaux_de(fid):
            if VECTOR_DB_CLIENT is None:
                return []
            for c in noms:
                try:
                    r = VECTOR_DB_CLIENT.query(collection_name=c, filter={"file_id": fid}, limit=600)
                except Exception:
                    r = None
                if r and r.documents and r.documents[0]:
                    return list(zip(r.documents[0], r.metadatas[0]))
            return []
        return morceaux_de

    async def _flux_ollama(self, msgs):
        """Morceaux de texte d'Ollama (local), sans la réflexion du modèle."""
        url = await self._ollama_url()
        corps = {"model": self.valves.modele, "messages": msgs, "stream": True, "think": False,
                 "options": {"temperature": self.valves.temperature, "num_ctx": self.valves.num_ctx}}
        async with aiohttp.ClientSession(trust_env=False) as s:
            for essai in (1, 2):
                async with s.post(f"{url}/api/chat", json=corps, timeout=aiohttp.ClientTimeout(total=900)) as r:
                    if r.status == 400 and essai == 1:
                        corps.pop("think", None)  # modèle sans mode réflexion
                        continue
                    r.raise_for_status()
                    async for ligne in r.content:
                        if not ligne.strip():
                            continue
                        d = json.loads(ligne)
                        if d.get("error"):
                            raise RuntimeError(d["error"])
                        morceau = (d.get("message") or {}).get("content") or ""
                        if morceau:
                            yield morceau
                        if d.get("done"):
                            return
                return

    async def _repondre(self, msgs, n, refus):
        """Relaie la réponse ; le marqueur en tête devient le refus ; avertit si aucune citation."""
        L = len(MARQUEUR)
        tampon, parti, complet = "", False, ""
        async for m in self._flux_ollama(msgs):
            tampon += m
            if not parti:
                t = PENSEE.sub("", tampon)
                if "<think>" in t and "</think>" not in t:
                    continue
                if len(t.strip()) < L + 12:
                    continue
                if MARQUEUR in t.strip()[: L + 12]:
                    yield refus
                    return
                parti, tampon = True, t
            tampon = tampon.replace(MARQUEUR, "")
            if len(tampon) > L:
                sortie, tampon = tampon[:-L], tampon[-L:]
                complet += sortie
                yield sortie
        reste = PENSEE.sub("", tampon) if not parti else tampon
        if not parti and MARQUEUR in reste:
            yield refus
            return
        reste = reste.replace(MARQUEUR, "")
        complet += reste
        if reste:
            yield reste
        if not complet.strip():
            yield refus
            return
        avert = verifier_citations(complet, n)
        if avert:
            yield avert

    async def pipe(self, body: dict, __user__: dict = None, __request__=None, __files__: list = None,
                   __metadata__: dict = None, __event_emitter__=None, __task__=None):
        async def statut(texte, fini=False):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": texte, "done": fini}})

        flux = self._principal(body, __user__, __request__, __files__, __metadata__, __event_emitter__, __task__, statut)
        if body.get("stream", True):
            return flux
        return "".join([m async for m in flux])

    async def _principal(self, body, user, request, files, meta, emit, task, statut):
        if task:  # titre, étiquettes… : simple relais local, sans sources
            async for m in self._flux_ollama([{"role": x.get("role"), "content": _texte(x.get("content"))}
                                              for x in body.get("messages") or []]):
                yield m
            return
        refus = await self._garde()
        if refus:
            yield refus
            return
        noms, etiquettes = collections(files, meta)
        if not noms:
            yield SANS_SOURCE
            return
        um = await self._user_model(user)
        if filter_accessible_collections is not None and um is not None:
            permis = await filter_accessible_collections(set(noms), um)
            refuses = [c for c in noms if c not in permis]
            noms = [c for c in noms if c in permis]
            if refuses:
                yield REFUS_ACCES.format(n=len(refuses)) + "\n\n"
            if not noms:
                return
        q, recherche = question(body.get("messages"))
        if not q:
            yield SANS_SOURCE
            return
        await statut("Ava cherche dans tes sources…")
        res = await self._chercher(request, noms, recherche, um)
        srcs = passages(res, self.valves.score_min, etiquettes)
        if srcs and VECTOR_DB_CLIENT is not None:
            try:
                srcs = await asyncio.to_thread(elargir, srcs, self._morceaux(noms))
            except Exception as e:  # l'élargissement est un plus ; sans lui, les passages seuls suffisent
                print(f"[ava_sources] élargissement abandonné : {type(e).__name__}", flush=True)
        ou = ", ".join(dict.fromkeys(etiquettes[c] for c in noms))
        print(f"[ava_sources] collections={len(noms)} passages={len(srcs)} "
              f"meilleur={max((p['score'] or 0 for p in srcs), default=0):.3f}", flush=True)
        if not srcs:
            await statut("Rien de pertinent dans tes sources", True)
            yield PAS_TROUVE.format(ou=ou)
            return
        await statut(f"{len(srcs)} passage(s) trouvé(s)", True)
        if emit:
            for n, p in enumerate(srcs, 1):
                await emit({"type": "citation", "data": {"document": [p["texte"]], "metadata": [{"source": p["lieu"]}],
                                                         "source": {"name": f"[{n}] {p['lieu']}"}}})
        profil = "\n".join(CONTEXTE.sub("", _texte(m.get("content"))).strip()
                           for m in body.get("messages") or [] if m.get("role") == "system").strip()
        async for m in self._repondre(messages_modele(body, q, srcs, profil[:3000]), len(srcs), PAS_TROUVE.format(ou=ou)):
            yield m
