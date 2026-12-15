"""Provider de voz: Gemini Live (google-genai). Único arquivo que conhece o SDK."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import types

from ..core.contracts import (
    AssistantTranscript, AudioOut, Interrupted, ResumeHandle, ToolCall, ToolSpec,
    TurnComplete, UserTranscript, VoiceEvent,
)

log = logging.getLogger("elyder.gemini")


def _schema(s: Any) -> Any:
    """JSON Schema → formato do SDK (tipos em maiúsculas)."""
    if isinstance(s, dict):
        return {k: (v.upper() if k == "type" and isinstance(v, str) else _schema(v)) for k, v in s.items()}
    if isinstance(s, list):
        return [_schema(v) for v in s]
    return s


class GeminiLiveSession:
    def __init__(self, session: Any) -> None:
        self._s = session

    async def send_audio(self, pcm: bytes) -> None:
        await self._s.send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))

    async def end_audio(self) -> None:
        # sem isto a detecção de voz do servidor espera um silêncio que nunca chega e a
        # resposta só sai quando o microfone volta a mandar áudio
        await self._s.send_realtime_input(audio_stream_end=True)

    async def send_text(self, text: str) -> None:
        # realtime e não client_content: o SDK desaconselha misturar os dois na mesma
        # sessão, e o áudio do microfone já vai por realtime
        await self._s.send_realtime_input(text=text)

    async def send_tool_result(self, call: ToolCall, result: dict[str, Any]) -> None:
        await self._s.send_tool_response(function_responses=[
            types.FunctionResponse(id=call.id, name=call.name, response=result)
        ])

    async def events(self) -> AsyncIterator[VoiceEvent]:
        # receive() encerra a cada turn_complete; o laço externo mantém a sessão viva
        while True:
            got = 0
            async for r in self._s.receive():
                got += 1
                upd = r.session_resumption_update
                if upd is not None and upd.resumable and upd.new_handle:
                    yield ResumeHandle(upd.new_handle)   # válido por ~2h; o app persiste
                if r.go_away is not None:
                    log.info("servidor vai encerrar a conexão em %s", r.go_away.time_left)
                sc = r.server_content
                if sc is not None:
                    if sc.interrupted:
                        yield Interrupted()
                    t = sc.input_transcription
                    if t is not None and (t.text or getattr(t, "finished", False)):
                        yield UserTranscript(t.text or "", bool(getattr(t, "finished", False)))
                    t = sc.output_transcription
                    if t is not None and (t.text or getattr(t, "finished", False)):
                        yield AssistantTranscript(t.text or "", bool(getattr(t, "finished", False)))
                    if sc.model_turn is not None:
                        for part in sc.model_turn.parts or []:
                            if part.inline_data is not None and part.inline_data.data:
                                yield AudioOut(part.inline_data.data)
                    if sc.turn_complete:
                        yield TurnComplete()
                if r.tool_call is not None:
                    for fc in r.tool_call.function_calls or []:
                        yield ToolCall(fc.id or "", fc.name or "", dict(fc.args or {}))
            if not got:  # receive() terminou sem mensagens: a sessão fechou
                raise ConnectionError("sessão Gemini Live encerrada")


# Vozes nativas (pt-br-advisor-1…) só valem nestes modelos. Os outros recusam a voz ou, pior,
# falam com a voz padrão sem avisar. A API não diz quais aceitam: medido em 2026-12-15 pela
# altura da voz gerada (gemini-3.8-live ignora; gemini-4-live respeita).
NATIVE_VOICE_MODELS = frozenset({"gemini-4-live"})


def is_native_voice(voice: str | None) -> bool:
    """As 30 clássicas (kore, puck…) não têm idioma no id; as nativas têm (pt-br-advisor-1)."""
    return bool(voice) and "-" in str(voice)


def native_voice_error(model: str, voice: str | None) -> str:
    """'' se a combinação funciona; senão, a mensagem para a tela."""
    if is_native_voice(voice) and model not in NATIVE_VOICE_MODELS:
        return (f"a voz {voice} só funciona no modelo {', '.join(sorted(NATIVE_VOICE_MODELS))}; "
                f"o {model} falaria com a voz padrão")
    return ""


class GeminiLiveProvider:
    input_rate = 16_000
    output_rate = 24_000

    def __init__(self, *, api_key: str, model: str, voice: str | None = None, language: str = "") -> None:
        self._api_key = api_key
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._voice = voice
        self._language = language

    def set_api_key(self, api_key: str) -> str:
        """Troca a chave (vale na próxima conexão) e devolve a anterior, para poder voltar."""
        old, self._api_key = self._api_key, api_key
        self._client = genai.Client(api_key=api_key)
        return old

    def configure(self, *, model: str, voice: str | None, language: str) -> None:
        """Vale a partir da próxima conexão (o Assistant reconecta ao aplicar)."""
        self._model, self._voice, self._language = model, voice or None, language

    @property
    def model(self) -> str:
        return self._model

    @contextlib.asynccontextmanager
    async def connect(self, *, system_instruction: str, tools: list[ToolSpec],
                      resume_handle: str | None = None):
        config: dict[str, Any] = {
            "response_modalities": ["AUDIO"],
            "system_instruction": system_instruction,
            # dica de idioma para a transcrição do que você fala (sem ela, detecção automática)
            "input_audio_transcription": {"language_codes": [self._language]} if self._language else {},
            "output_audio_transcription": {},
            # sem compressão a sessão de áudio morre em ~15 min
            "context_window_compression": {"sliding_window": {}},
            # a conexão dura ~10 min; com o handle a próxima continua a conversa
            "session_resumption": {"handle": resume_handle},
        }
        log.info("conectando em %s, voz %s (%s)", self._model, self._voice or "padrão",
                 "retomando" if resume_handle else "sessão nova")
        if native_voice_error(self._model, self._voice):
            log.warning(native_voice_error(self._model, self._voice))
        if self._voice:
            config["speech_config"] = {"voice_config": {"prebuilt_voice_config": {"voice_name": self._voice}}}
        if tools:
            config["tools"] = [{"function_declarations": [
                {"name": t.name, "description": t.description, "parameters": _schema(t.parameters)}
                for t in tools
            ]}]
        async with self._client.aio.live.connect(model=self._model, config=config) as s:
            yield GeminiLiveSession(s)
