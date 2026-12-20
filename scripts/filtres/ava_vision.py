"""
title: Les yeux d'Ava
description: Quand une image est jointe, un modèle de vision local (Qwen3-VL) la décrit ; Ava reçoit la description en texte et répond avec sa propre consigne. Tout reste sur l'ordinateur de la maison.
version: 1.0.2
"""
# Filtre global d'Open WebUI (installé par scripts/owui_vision.py). Les images arrivent ici déjà converties en
# data:image/...;base64 (middleware d'Open WebUI). Chaque image est décrite une seule fois : la description est
# gardée en cache (empreinte SHA-256 de l'image) pour les messages suivants de la conversation.
import base64
import hashlib
import json
import os
import time

import aiohttp
from pydantic import BaseModel, Field

CACHE_FILE = "/app/backend/data/cache/ava-vision.json"
CACHE_MAX = 500

PROMPT = """Tu es le module de vision d'Ava, une assistante familiale. Une autre IA, qui ne voit pas l'image, répondra à la personne à partir de ta description seulement. Décris l'image en français, de façon complète et factuelle :
1. Ce que c'est (photo, capture d'écran, document, dessin, schéma…) et le sujet principal.
2. TOUT le texte visible, recopié exactement, entre guillemets (messages d'erreur, boutons, menus, étiquettes, chiffres), dans l'ordre de lecture.
3. Les éléments importants, leur disposition, les couleurs utiles et le contexte (lieu, ambiance, état des objets).
4. S'il y a des personnes : apparence, expression, action ; ne cherche jamais à identifier qui elles sont.
5. Ce qui est incertain, flou ou illisible : dis-le.
Pas d'introduction ni de conclusion, pas de conseils : seulement la description."""


class Filter:
    class Valves(BaseModel):
        ollama_url: str = Field(default=os.environ.get("OLLAMA_BASE_URL", "http://host.docker.internal:11434"),
                                description="Adresse d'Ollama")
        vision_model: str = Field(default="qwen3-vl:8b-instruct", description="Modèle de vision local")
        keep_alive: str = Field(default="30s", description="Durée pendant laquelle le modèle de vision reste chargé")
        timeout: int = Field(default=240, description="Délai maximal par image (secondes)")
        max_tokens: int = Field(default=1200, description="Longueur maximale d'une description (évite qu'elle s'emballe)")

    def __init__(self):
        self.valves = self.Valves()
        self._cache = None

    # ---------- cache des descriptions ----------
    def _load(self):
        if self._cache is None:
            try:
                with open(CACHE_FILE, encoding="utf-8") as f:
                    self._cache = json.load(f)
            except Exception:
                self._cache = {}
        return self._cache

    def _save(self):
        try:
            c = self._cache or {}
            if len(c) > CACHE_MAX:
                for k in sorted(c, key=lambda k: c[k].get("t", 0))[: len(c) - CACHE_MAX]:
                    c.pop(k, None)
            os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
            tmp = CACHE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(c, f, ensure_ascii=False)
            os.replace(tmp, CACHE_FILE)
        except Exception:
            pass

    # ---------- appel au modèle de vision ----------
    async def _describe(self, b64: str, question: str) -> str:
        prompt = PROMPT + (f"\n\nPour t'orienter, la personne a écrit : « {question[:600]} »" if question else "")
        body = {"model": self.valves.vision_model, "stream": False, "think": False, "keep_alive": self.valves.keep_alive,
                "options": {"temperature": 0.2, "repeat_penalty": 1.1, "num_predict": self.valves.max_tokens}, "messages": [{"role": "user", "content": prompt, "images": [b64]}]}
        timeout = aiohttp.ClientTimeout(total=self.valves.timeout)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.post(self.valves.ollama_url.rstrip("/") + "/api/chat", json=body) as r:
                if r.status != 200:
                    raise RuntimeError(f"Ollama {r.status} : {(await r.text())[:200]}")
                data = await r.json()
        text = ((data.get("message") or {}).get("content") or "").strip()
        if "</think>" in text:
            text = text.split("</think>", 1)[1].strip()
        if not text:
            raise RuntimeError("description vide")
        return text

    async def inlet(self, body: dict, __event_emitter__=None, __user__: dict = None) -> dict:
        messages = body.get("messages") or []
        todo = [(i, j) for i, m in enumerate(messages) if m.get("role") == "user" and isinstance(m.get("content"), list)
                for j, p in enumerate(m["content"]) if isinstance(p, dict) and p.get("type") in ("image_url", "input_image")]
        if not todo:
            return body
        cache = self._load()
        last_user = max(i for i, _ in todo)
        n_new = 0
        for i, j in todo:
            part = messages[i]["content"][j]
            iu = part.get("image_url")
            url = (iu.get("url") if isinstance(iu, dict) else iu) or ""
            text, err = None, None
            if url.startswith("data:image/") and "," in url:
                b64 = url.split(",", 1)[1]
                key = hashlib.sha256(b64.encode("ascii", "ignore")).hexdigest()
                if key in cache:
                    text = cache[key]["d"]
                else:
                    n_new += 1
                    if __event_emitter__:
                        await __event_emitter__({"type": "status", "data": {"description": "Ava regarde l'image…", "done": False}})
                    question = " ".join(p.get("text", "") for p in messages[i]["content"]
                                        if isinstance(p, dict) and p.get("type") == "text").strip() if i == last_user else ""
                    try:
                        base64.b64decode(b64[:64] + "=" * (-len(b64[:64]) % 4))
                        t0 = time.time()
                        text = await self._describe(b64, question)
                        cache[key] = {"d": text, "t": int(t0)}
                        self._save()
                    except Exception as e:
                        text = None
                        err = str(e)[:160]
                        print(f"[ava_vision] échec de la description : {type(e).__name__}: {e!r}"[:400], flush=True)
            if text:
                note = ("[Image jointe. Tu ne vois pas l'image toi-même : voici la description faite par ton module de vision "
                        "local. Réponds naturellement à partir de cette description, comme si tu avais regardé l'image, sans "
                        "parler du module ; si un détail n'y est pas, dis que tu ne le distingues pas.]\n" + text)
            else:
                why = err or "format d'image non reconnu"
                note = (f"[Image jointe, mais la lecture de l'image a échoué ({why}). Dis simplement à la personne que tu "
                        "n'as pas pu regarder l'image cette fois-ci et propose de réessayer ou de la décrire.]")
            messages[i]["content"][j] = {"type": "text", "text": note}
        # Messages devenus 100 % texte : on les remet en chaîne simple (meilleure compatibilité avec les modèles texte)
        for i in {i for i, _ in todo}:
            parts = messages[i]["content"]
            if all(isinstance(p, dict) and p.get("type") == "text" for p in parts):
                messages[i]["content"] = "\n\n".join(p["text"] for p in parts if p.get("text"))
        if n_new and __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Image regardée", "done": True, "hidden": True}})
        body["messages"] = messages
        return body
