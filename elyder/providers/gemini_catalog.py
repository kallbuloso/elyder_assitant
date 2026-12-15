"""Catálogo do Gemini para a tela de configurações: modelos de conversa ao vivo, vozes por
idioma e amostras de voz. Guarda em cache em `data/` para a tela abrir rápido e funcionar
sem internet com a última lista."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import time
import wave
from pathlib import Path
from typing import Any

from google import genai

from ..core.contracts import AudioOut, TurnComplete
from .gemini_live import NATIVE_VOICE_MODELS, GeminiLiveProvider, is_native_voice

log = logging.getLogger("elyder.catalog")

CACHE_TTL = 24 * 3600
# modelos Live que não servem para conversa; o extended-thinking nem conecta sem nível de
# raciocínio, que o app não envia
_NOT_CHAT = ("transcribe", "translate", "robotics", "extended-thinking")
# sobe quando o formato do cache muda, para não usar a lista velha
_CACHE_VERSION = 2
RECOMMENDED_MODEL = "gemini-3.8-live"
# a API filtra por região; a tela trabalha com estes dois idiomas
_API_LANGUAGE = {"pt-BR": "pt-BR", "en": "en-US"}

_SAMPLE_TEXT = {
    "pt-BR": "Olá! Eu sou {name}. É assim que eu falo.",
    "en": "Hi! I'm {name}. This is how I sound.",
}
_SAMPLE_SYSTEM = ("Você é um leitor. Fale exatamente o texto que receber, uma vez, sem acrescentar nada. "
                  "You are a reader: say exactly the text you receive, once, adding nothing.")


def is_chat_model(name: str, actions: list[str]) -> bool:
    return "bidiGenerateContent" in actions and not any(w in name for w in _NOT_CHAT)


def is_classic_voice(voice_id: str) -> bool:
    """As 30 vozes pré-prontas originais (kore, puck…) falam vários idiomas; as novas têm
    idioma no id (pt-br-advisor-1)."""
    return not is_native_voice(voice_id)


class GeminiCatalog:
    def set_api_key(self, api_key: str) -> None:
        self._api_key, self._client = api_key, None

    def __init__(self, api_key: str, data_dir: Path) -> None:
        self._api_key = api_key
        self._client: genai.Client | None = None
        self._cache = data_dir / "cache"
        self._samples = data_dir / "voice_samples"

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        return self._client

    # ---- modelos ----
    def models(self) -> dict[str, Any]:
        def fetch() -> list[dict[str, Any]]:
            out = []
            for m in self.client.models.list():
                name = (m.name or "").removeprefix("models/")
                if is_chat_model(name, list(getattr(m, "supported_actions", None) or [])):
                    out.append({"id": name, "name": m.display_name or name,
                                "preview": "preview" in name, "recommended": name == RECOMMENDED_MODEL,
                                "native_voices": name in NATIVE_VOICE_MODELS})
            out.sort(key=lambda x: (not x["recommended"], x["preview"], x["name"]))
            return out
        return self._cached("models", fetch)

    # ---- vozes ----
    def voices(self, language: str) -> dict[str, Any]:
        code = _API_LANGUAGE.get(language, "pt-BR")

        def fetch() -> list[dict[str, Any]]:
            native = self._list_voices(code)
            classic = native if code == "en-US" else self._list_voices("en-US")
            items = [self._voice(v, classic=False) for v in native if not is_classic_voice(v.id)]
            items += [self._voice(v, classic=True) for v in classic if is_classic_voice(v.id)]
            return items
        return self._cached(f"voices-{code}", fetch)

    def _list_voices(self, code: str) -> list[Any]:
        out: list[Any] = []
        token = None
        for _ in range(20):
            if token:
                r = self.client.voices.list(language_code=[code], page_size=1000, page_token=token)
            else:
                r = self.client.voices.list(language_code=[code], page_size=1000)
            out += list(r.voices or [])
            token = r.next_page_token
            if not token:
                break
        return out

    @staticmethod
    def _voice(v: Any, *, classic: bool) -> dict[str, Any]:
        return {"id": v.id, "name": v.display_name or v.id, "gender": v.gender or "",
                "pitch": v.pitch or "", "context": (v.context or "").split("|")[0].strip(),
                "description": v.description or "", "language": v.language_code or "",
                "accent": v.accent or "", "persona": v.persona or "", "classic": classic}

    # ---- amostras ----
    def sample(self, voice: str, *, name: str, language: str, model: str) -> str:
        """Devolve um data URL WAV com a voz dizendo uma frase com o nome atual. Gera uma vez
        por voz, idioma e nome; depois lê do disco. Voz nativa num modelo que não a aceita é
        gerada num que aceita: a amostra mostra a voz de verdade, não a padrão."""
        if is_native_voice(voice) and model not in NATIVE_VOICE_MODELS:
            model = min(NATIVE_VOICE_MODELS)
        text = _SAMPLE_TEXT.get(language, _SAMPLE_TEXT["pt-BR"]).format(name=name)
        key = hashlib.sha1(f"{voice}|{language}|{model}|{text}".encode()).hexdigest()[:12]
        path = self._samples / f"{voice}-{key}.wav"
        if not path.exists():
            pcm = asyncio.run(self._speak(voice, text, language, model))
            if not pcm:
                raise RuntimeError("o modelo não devolveu áudio")
            self._samples.mkdir(parents=True, exist_ok=True)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(GeminiLiveProvider.output_rate)
                w.writeframes(pcm)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(buf.getvalue())
            tmp.replace(path)
            log.info("amostra de voz gerada: %s", path.name)
        return "data:audio/wav;base64," + base64.b64encode(path.read_bytes()).decode()

    async def _speak(self, voice: str, text: str, language: str, model: str) -> bytes:
        provider = GeminiLiveProvider(api_key=self._api_key, model=model, voice=voice, language=language)
        pcm = bytearray()
        async with provider.connect(system_instruction=_SAMPLE_SYSTEM, tools=[]) as session:
            await session.send_text(text)

            async def read() -> None:
                async for ev in session.events():
                    if isinstance(ev, AudioOut):
                        pcm.extend(ev.pcm)
                    elif isinstance(ev, TurnComplete):
                        return
            await asyncio.wait_for(read(), 25)
        return bytes(pcm)

    # ---- cache ----
    def _cached(self, name: str, fetch: Any) -> dict[str, Any]:
        path = self._cache / f"{name}-v{_CACHE_VERSION}.json"
        cached = None
        if path.exists():
            try:
                cached = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cached = None
        if cached and time.time() - cached.get("fetched_at", 0) < CACHE_TTL:
            return {"items": cached["items"], "stale": False}
        try:
            items = fetch()
        except Exception as e:   # sem internet, chave recusada…: usa o que tiver
            log.warning("não deu para atualizar %s: %s: %s", name, type(e).__name__, e)
            if cached:
                return {"items": cached["items"], "stale": True}
            raise
        self._cache.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"fetched_at": time.time(), "items": items}, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(path)
        return {"items": items, "stale": False}
