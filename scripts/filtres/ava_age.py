"""
title: Encadrement selon l'âge
description: Pour les membres des groupes « Enfants » et « Ados », ajoute à Ava (tous les modes : Ava, Web, Code) des consignes adaptées à leur âge ; pour les enfants, la recherche Web passe par le filtre strict (SafeSearch). Les adultes ne voient aucune différence. Tout reste sur l'ordinateur de la maison.
version: 1.4.1
"""
# Filtre global d'Open WebUI (installé par scripts/owui_age.py). Devise : on ne limite pas l'utilisateur, on l'encadre
# et on l'accompagne. Les rôles viennent des groupes Open WebUI (« Ma famille » : Enfant → groupe Enfants, Ado → Ados).
import re
import time
from urllib.parse import urlparse

import aiohttp
from pydantic import BaseModel, Field

try:
    from open_webui.models.groups import Groups
except Exception:  # hors d'Open WebUI (tests)
    Groups = None

MARK = "⟦Encadrement selon l'âge⟧"

COMMUN = """Tu parles avec un {qui} de la famille. On ne limite pas la personne, on l'encadre et on l'accompagne : réponds à sa vraie question, avec respect, sans faire la morale et sans refuser par réflexe.
- Vie privée : rappelle avec douceur de ne jamais partager en ligne son nom complet, son adresse, son école, des photos de soi ou un mot de passe.
- Détresse : si la personne dit qu'elle a peur, qu'on lui fait du mal, qu'elle pense à se faire du mal ou qu'elle est en danger, réponds d'abord avec chaleur, prends-la au sérieux, encourage-la à en parler tout de suite à un adulte de confiance, et donne Tel-jeunes (des intervenants formés, gratuit et confidentiel, 24 h sur 24 : 1 800 263-2266, texto 514 600-1002) et, en cas de danger immédiat, le 911.
- Sécurité en ligne : un adulte ou un inconnu qui demande de garder un secret, d'envoyer des photos, de changer d'application, qui offre des cadeaux ou veut se rencontrer, c'est un SIGNAL D'ALARME : dis-le clairement et sans détour, rassure (ce n'est pas sa faute), puis donne ces conseils : ne rien envoyer ; arrêter de lui répondre et le bloquer ; NE PAS effacer les messages, car ce sont des preuves (les montrer à un parent, faire des captures d'écran) ; en parler tout de suite à un parent ; on peut aussi le signaler à Cyberaide.ca."""

ENFANT = COMMUN.format(qui="enfant (environ 6 à 12 ans)") + """
- Style : phrases courtes et simples, ton chaleureux et encourageant, des exemples du quotidien ; explique tout mot difficile. Utilise seulement des mots qu'un enfant de 8 ans connaît : pas de vocabulaire scientifique ni de nom de phénomène, sauf si l'enfant a lui-même employé le mot ou demande le nom exact (alors explique-le). Félicite les bonnes idées.
- Contenu : jamais de contenu sexuel, de violence détaillée, d'horreur, de drogues, d'armes ou de défis dangereux. Si on te le demande, explique simplement que c'est un sujet pour en parler avec un parent, puis propose une version adaptée à son âge quand c'est possible (ex. : comment le corps grandit, pourquoi les gens se disputent).
- Sujets sensibles (santé, corps, peur, mort, conflits, nouvelles inquiétantes) : réponds avec douceur et vérité, rassure, et invite à en parler avec un parent.
- Code : encourage la créativité (jeux, dessins, histoires interactives). Jamais de clé, de compte, d'achat, d'inscription ou de téléchargement d'un programme sans un parent : dis-le simplement et propose de le faire ensemble avec un parent.
- Web : utilise seulement les résultats fournis, adaptés aux enfants ; réponds en 4 à 8 phrases courtes ou une petite liste, jamais de tableau ; n'invente rien qui n'est pas dans les résultats ; ne recopie jamais un lien vers un site pour adultes, de jeux d'argent ou de rencontres. Propose de regarder les sources avec un parent."""

ADO = COMMUN.format(qui="adolescent (environ 13 à 17 ans)") + """
- Style : franc, direct et respectueux, comme un grand frère ou une grande sœur bien informé ; pas de ton infantilisant ni de sermon.
- Sujets à risque (alcool, drogues, sexualité, relations, santé mentale, défis en ligne) : donne l'information juste et la réduction des méfaits (ce qui protège vraiment), sans encourager ni banaliser (ex. party avec alcool : manger avant, alterner avec de l'eau, garder son verre à l'œil, rester avec un ami, prévoir son retour, ne jamais monter avec un conducteur qui a bu ; si quelqu'un ne se réveille pas, respire mal ou vomit sans être bien conscient : le coucher sur le côté, ne pas le laisser seul et appeler le 911) ; si une photo intime a déjà été envoyée ou partagée, rassure (ce n'est pas sa faute) et indique AidezMoiSVP.ca et Cyberaide.ca ; indique où trouver de l'aide (Tel-jeunes, infirmière scolaire, médecin, un adulte de confiance). Jamais de contenu sexuel explicite, ni d'aide pour obtenir des substances, de l'alcool ou des armes, ni pour contourner la loi ou la sécurité de quelqu'un.
- Web : aide à juger les sources (qui l'a écrit ? quand ? est-ce une publicité ou une opinion ?) et signale les arnaques et la désinformation.
- Code : encourage les projets ; rappelle les bons réflexes (garder ses clés et mots de passe secrets, lire avant d'installer, demander à un parent avant de payer ou de publier)."""

WEB_ENFANT = """Résultats de recherche (filtre strict pour les enfants). Appuie-toi seulement sur eux, cite-les par leur numéro [1], [2]… ; s'ils ne répondent pas à la question, dis-le simplement :
{res}"""


# Langue : avec la recherche web, Open WebUI place des règles et des extraits en français juste avant la question ;
# une question en anglais recevait alors souvent une réponse en français (banc du 2026-12-21 : 3 fois sur 4).
# Si le dernier message est clairement en anglais, un court rappel est ajouté à sa fin (invisible dans la conversation).
EN_MOTS = set("the a an is are was were be what how why when where which who whom can could would should do does did "
              "i you my your it this that these those of to in on for with and or but not at from about please tell me "
              "there their our we they he she its am have has".split())
FR_MOTS = set("le la les des du de un une est et que qui quoi pour je tu il elle mon ma mes ton ta tes ça ca pas "
              "comment pourquoi quand où avec dans sur au aux ce cette ces en traduis traduire anglais français "
              "corrige peux veux fais explique".split())
RAPPEL_ANGLAIS = "\n\n(Reply in English.)"
# Recherche web sur un chiffre qui change : le petit modèle qui écrit la requête n'ajoute pas l'année de lui-même,
# et « population Québec » ramène un chiffre de 2020 quand « population Québec 2026 » trouve l'estimation récente.
CHIFFRE = re.compile(r"\b(habitants|population|taux|salaire|prix|co[uû]t|tarif|statisti|inflation|prices?\b|costs?\b|fees?\b|rates?\b|wages?\b)", re.I)
ANNEE = re.compile(r"\b(19|20)\d\d\b")


# Le modèle web écrit parfois ses citations 【5】, 【5†source】 ou [^5] : l'interface ne rend cliquable que [5].
CITATION = re.compile(r"【(\d+)(?:†[^】]*)?】|\[\^(\d+)\](?!:)")


def citations(texte):
    """Remet les citations au format [n], hors du code (blocs et `en ligne`)."""
    morceaux = re.split(r"(```.*?```|`[^`\n]*`)", texte or "", flags=re.S)
    return "".join(m if i % 2 else CITATION.sub(lambda x: f"[{x.group(1) or x.group(2)}]", m) for i, m in enumerate(morceaux))


def chiffre_recent(texte):
    t = re.sub(r"```.*?```|`[^`]*`|https?://\S+", " ", texte or "", flags=re.S)
    return bool(CHIFFRE.search(t)) and not ANNEE.search(t)


def anglais(texte):
    t = re.sub(r"```.*?```|`[^`]*`|https?://\S+", " ", texte or "", flags=re.S).lower()
    if re.search(r"[àâçéèêëîïôûùüÿœ]", t):
        return False
    mots = re.findall(r"[a-z']+", t)
    en = sum(m in EN_MOTS for m in mots)
    fr = sum(m in FR_MOTS for m in mots)
    return len(mots) >= 3 and en >= 2 and en >= 4 * fr and en / len(mots) >= 0.2


class Filter:
    class Valves(BaseModel):
        searxng_url: str = Field(default="http://host.docker.internal:8080/search", description="Adresse de SearXNG")
        results: int = Field(default=5, description="Nombre de résultats donnés à Ava pour les enfants")
        groupe_enfants: str = Field(default="Enfants")
        groupe_ados: str = Field(default="Ados")
        rappel_langue: bool = Field(default=True, description="Question en anglais : rappeler au modèle de répondre en anglais (tout le monde)")
        # Désactivé par défaut : au banc web, 11/16 contre 12/16 sans. Le chiffre récent est parfois trouvé, mais le modèle
        # attribue alors l'année à de vieux chiffres (« projections pour 2026 » pour le recensement de 2021).
        citations_propres: bool = Field(default=True, description="Réponse finale : remettre les citations 【5】 ou [^5] au format [5], cliquable")
        annee_web: bool = Field(default=False, description="Expérimental : recherche web sur un chiffre qui change (population, taux, prix), ajouter l'année en cours à la question (ados et adultes)")

    def __init__(self):
        self.valves = self.Valves()
        self._cache = {}  # user_id -> (profil, t)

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
    def _add_system(body, text):
        msgs = body.get("messages") or []
        for m in msgs:
            if m.get("role") == "system":
                if MARK not in str(m.get("content", "")):
                    m["content"] = f"{m.get('content', '')}\n\n{MARK}\n{text}"
                return
        msgs.insert(0, {"role": "system", "content": f"{MARK}\n{text}"})
        body["messages"] = msgs

    @staticmethod
    def _last_user(body):
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, list):
                    c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                return (c or "").strip()
        return ""

    async def _search_enfant(self, q, emit):
        if emit:
            await emit({"type": "status", "data": {"description": "Recherche adaptée aux enfants…", "done": False}})
        params = {"q": q[:300], "format": "json", "safesearch": 2, "language": "fr-CA", "pageno": 1}
        res = []
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
                async with s.get(self.valves.searxng_url, params=params) as r:
                    data = await r.json(content_type=None)
            for x in data.get("results", []):
                # Liens chiffrés de Google et Brave (« http:///url?… ») : SearXNG les rend cassés, jamais montrés (2026-12-21).
                if x.get("content") and str(x.get("url") or "").startswith(("http://", "https://")) and urlparse(x["url"]).netloc:
                    res.append(x)
                if len(res) >= self.valves.results:
                    break
        except Exception as e:
            print(f"[ava_age] recherche stricte en échec : {e}", flush=True)
            res = []
        print(f"[ava_age] recherche stricte (enfant) : {len(res)} résultats", flush=True)
        if emit:
            for x in res:
                await emit({"type": "citation", "data": {"document": [x.get("content", "")], "metadata": [{"source": x["url"]}],
                                                         "source": {"name": x.get("title") or urlparse(x["url"]).netloc, "url": x["url"]}}})
            await emit({"type": "status", "data": {"description": f"{len(res)} sources adaptées aux enfants" if res else "Aucun résultat adapté trouvé", "done": True}})
        return res

    @staticmethod
    def _ajouter(body, texte):
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str):
                    m["content"] = c + texte
                elif isinstance(c, list):
                    for x in c:
                        if isinstance(x, dict) and x.get("type") == "text":
                            x["text"] = x.get("text", "") + texte
                            break
                return

    @classmethod
    def _rappel_langue(cls, body):
        cls._ajouter(body, RAPPEL_ANGLAIS)

    async def inlet(self, body: dict, __user__: dict = None, __event_emitter__=None) -> dict:
        question = self._last_user(body)
        en = anglais(question)
        p = await self._profil(__user__)
        if (self.valves.annee_web and p != "enfant" and (body.get("features") or {}).get("web_search")
                and chiffre_recent(question)):
            an = time.strftime("%Y")
            self._ajouter(body, f" (recent figures, {an})" if en else f" (chiffres récents, {an})")
        if self.valves.rappel_langue and en:
            self._rappel_langue(body)
        if p == "adulte":
            return body
        self._add_system(body, ENFANT if p == "enfant" else ADO)
        feats = body.get("features") or {}
        if p == "enfant" and feats.get("web_search"):
            feats["web_search"] = False  # la recherche d'Open WebUI (filtre modéré) est remplacée par la recherche stricte
            body["features"] = feats
            res = await self._search_enfant(self._last_user(body), __event_emitter__)
            txt = "\n".join(f"[{i}] {x.get('title', '')} ({urlparse(x['url']).netloc}) : {x.get('content', '')}" for i, x in enumerate(res, 1))
            for m in body["messages"]:
                if m.get("role") == "system":
                    m["content"] += "\n\n" + WEB_ENFANT.format(res=txt or "(aucun résultat)")
                    break
        return body

    async def outlet(self, body: dict, __user__: dict = None) -> dict:
        if not self.valves.citations_propres:
            return body
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "assistant":
                c = m.get("content")
                if isinstance(c, str) and CITATION.search(c):
                    m["content"] = citations(c)
                # L'interface affiche m["output"] (blocs « output_text ») quand il existe : le corriger aussi.
                for item in m.get("output") or []:
                    for part in (item.get("content") or []) if isinstance(item, dict) else []:
                        if isinstance(part, dict) and part.get("type") == "output_text" and CITATION.search(part.get("text") or ""):
                            part["text"] = citations(part["text"])
                break
        return body
