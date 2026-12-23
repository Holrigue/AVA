"""
title: Ava – Pause
description: Pendant que l'ordinateur sert à autre chose (un jeu, par exemple), arrête la demande avant tout calcul, avec un message clair et les numéros d'aide. Rien n'est enregistré, et la raison de la pause n'est jamais dite.
author: Ava (Claude, 2026-12-23)
version: 1.1
"""
# Fait équipe avec ava-pause-jeux.ps1 : pendant un jeu, ce script remplace Ollama par une doublure qui répond
# « ava_pause » à /api/version. Le filtre pose la question avant chaque réponse (quelques millièmes de seconde, sur ce PC).
# Priorité la plus basse : il passe avant la vision, l'âge et les vérifications, donc rien d'autre ne démarre.
import os
import re

import aiohttp
from pydantic import BaseModel, Field

# Relais sans IA : la recherche et « Ma famille » restent utilisables pendant la pause.
SANS_IA = {"ava_famille", "ava_recherche"}

MESSAGE = (
    "Ava fait une petite pause, elle revient bientôt. Ta question est gardée ici : renvoie-la un peu plus tard. "
    "Besoin d'aide tout de suite ? Parle à quelqu'un de confiance, ou appelle le 911 (urgence), "
    "le 9-8-8 (détresse, 24/7) ou le 811 (Info-Santé)."
)
MESSAGE_EN = (
    "Ava is taking a short break and will be back soon. Your question is saved here: send it again a little later. "
    "Need help right now? Talk to someone you trust, or call 911 (emergency), "
    "9-8-8 (distress, 24/7) or 811 (Info-Santé)."
)
_EN = re.compile(r"\b(the|is|are|and|of|to|with|for|you|it|this|what|how|why|my|hello|hi)\b", re.I)
_FR = re.compile(r"\b(le|la|les|un|une|des|est|et|de|du|pour|avec|que|quoi|qui|je|tu|mon|ma|allo|bonjour|salut)\b|[àâçéèêëîïôûù]", re.I)


def message(messages):
    """Dans la langue de la dernière question ; en français si on ne sait pas."""
    t = next((m.get("content") for m in reversed(messages or []) if m.get("role") == "user"), "")
    if isinstance(t, list):  # question avec image
        t = " ".join(x.get("text") or "" for x in t if isinstance(x, dict))
    t = str(t or "")[:2000]
    return MESSAGE_EN if len(_EN.findall(t)) > len(_FR.findall(t)) else MESSAGE


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=-100, description="Passe avant les autres filtres")
        ollama_url: str = Field(default=os.environ.get("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
                                description="Adresse d'Ollama")

    def __init__(self):
        self.valves = self.Valves()

    async def _en_pause(self) -> bool:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=2)) as s:
                async with s.get(self.valves.ollama_url.rstrip("/") + "/api/version") as r:
                    return (await r.json(content_type=None)).get("ava_pause") is True
        except Exception:  # moteur absent ou lent : ce n'est pas une pause, Ava suit son cours habituel
            return False

    async def inlet(self, body: dict) -> dict:
        if body.get("model") not in SANS_IA and await self._en_pause():
            raise Exception(message(body.get("messages")))
        return body
