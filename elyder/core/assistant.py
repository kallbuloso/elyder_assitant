"""Orquestrador: microfone → provider de voz → alto-falante, dirigindo o HUD.

Não conhece pywebview nem o SDK do Gemini: só os contratos.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ..memory.conversation import ConversationStore
from .action_loader import ActionRegistry
from .audio import Microphone, Speaker
from .contracts import (
    AssistantTranscript, AudioOut, Interrupted, ResumeHandle, ToolCall,
    TurnComplete, UserTranscript, VoiceEvent, VoiceProvider,
)
from .prompt import build_system

log = logging.getLogger("elyder")

END_OF_AUDIO = b""   # marcador na fila do microfone: o usuário desligou o mic


def _root(e: BaseException) -> BaseException:
    """O TaskGroup embrulha o erro real num ExceptionGroup; desembrulha."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return e


class Assistant:
    def __init__(self, provider: VoiceProvider, memory: Any, hud: Any,
                 conversation: ConversationStore, *, actions: ActionRegistry | None = None,
                 assistant_name: str = "Elyder", user_name: str = "",
                 half_duplex: bool = True, mic_device: Any = None, speaker_device: Any = None) -> None:
        self.provider, self.memory, self.hud = provider, memory, hud
        self.conversation = conversation
        self.actions = actions if actions is not None else ActionRegistry.discover()
        self._action_context = {"memory": memory, "hud": hud, "conversation": conversation}
        self.assistant_name, self.user_name = assistant_name, user_name
        self.half_duplex = half_duplex
        self.mic = Microphone(provider.input_rate, device=mic_device)
        self.speaker = Speaker(provider.output_rate, device=speaker_device)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._main: asyncio.Task | None = None
        self._q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=50)
        self._texts: asyncio.Queue[str] = asyncio.Queue()   # sobrevive à reconexão
        self._mic_on = False
        self._sent = 0
        self._state = "idle"
        self._user = self._asst = ""
        self._new_turn = True
        self._turn_done = False
        self._turn = 0                       # id do turno: liga as mensagens da conversa
        self._via = ""                       # "voice" | "text": como o turno atual começou
        self._user_saved = self._asst_saved = True
        self._got_event = False

    def system_instruction(self, *, resuming: bool) -> str:
        """Com handle o servidor já tem o contexto; sem ele, vai o histórico salvo."""
        return build_system(assistant_name=self.assistant_name, user_name=self.user_name,
                            history=None if resuming else self.conversation.turns())

    # ---- chamado pela UI (qualquer thread) ----
    def request_toggle_mic(self) -> None:
        if self._loop:
            self._loop.call_soon_threadsafe(self._toggle_mic)

    def _toggle_mic(self) -> None:
        self._mic_on = not self._mic_on
        self._sent = 0
        log.info("microfone %s", "LIGADO" if self._mic_on else "desligado")
        if not self._mic_on:
            self._push_audio(END_OF_AUDIO)   # depois dos blocos já na fila, fecha o turno falado
        if not self._mic_on and self._state == "listening":
            # falou e desligou: a resposta está a caminho
            self._set_state("thinking" if self._user and not self._new_turn else "idle")
        elif self._mic_on and self._state == "idle":
            self._set_state("listening")

    def request_send_text(self, text: str) -> None:
        """Texto digitado (thread da GUI). Vai na sessão atual ou na próxima, se estiver reconectando."""
        text = (text or "").strip()
        if text and self._loop:
            self._loop.call_soon_threadsafe(self._typed, text)

    def _typed(self, text: str) -> None:
        if self.speaker.playing:
            self.speaker.clear()   # digitar por cima interrompe, como falar por cima
        self._start_turn("text")
        self._user = text
        self._save_user()
        self.hud.chat(self._id("user"), "user", text, True, self._via)
        self._set_state("thinking")
        self._texts.put_nowait(text)

    def resync_ui(self) -> None:
        """A interface recarregou (Vite em dev, F5): manda a conversa salva de novo.
        Uma resposta ainda em andamento volta quando o turno terminar."""
        self.hud.set_history(self.conversation.turns())

    def request_stop(self) -> None:
        """Chamado quando a janela fecha (thread da GUI)."""
        if self._loop and self._main:
            self._loop.call_soon_threadsafe(self._main.cancel)

    # ---- ciclo de vida ----
    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._main = asyncio.current_task()
        self.hud.set_history(self.conversation.turns())
        self.hud.state("idle")
        self.speaker.start()
        self.mic.start(self._on_mic_chunk)
        log.info("microfone: %s", self.mic.name)
        pump = asyncio.create_task(self._level_pump())
        delay = 1.0
        dropped = False   # já caiu uma vez: a próxima tentativa é "reconectando"
        try:
            while True:
                opened = self._loop.time()
                self.hud.connection("reconnecting" if dropped else "connecting")
                handle = self.conversation.resume_handle
                self._got_event = False
                try:
                    async with self.provider.connect(
                        system_instruction=self.system_instruction(resuming=bool(handle)),
                        tools=self.actions.specs, resume_handle=handle,
                    ) as session:
                        log.info("sessão de voz aberta (%s)", "retomada" if handle else "nova, com histórico")
                        self.hud.connection("connected")
                        await self._session(session)
                except Exception as e:  # queda de rede, fim de conexão, handle expirado, etc.
                    err = _root(e)
                    dropped = True
                    if "api key" in str(err).lower():
                        self.hud.connection("error", "A chave GEMINI_API_KEY foi recusada. "
                                                     "Confira o arquivo .env e reinicie o Elyder.")
                    else:
                        self.hud.connection("reconnecting")
                    log.warning("sessão caiu após %.0fs: %s: %s", self._loop.time() - opened,
                                type(err).__name__, err, exc_info=log.isEnabledFor(logging.DEBUG) and err)
                    if handle and not self._got_event:
                        # caiu antes de qualquer resposta: trata o handle como rejeitado e
                        # reabre do zero, com o histórico salvo no prompt (como o Jarvis)
                        log.info("descartando handle de retomada; próxima sessão usa o histórico")
                        self.conversation.set_resume_handle(None)
                    self.speaker.clear()
                    self._set_state("listening" if self._mic_on else "idle")
                    # backoff: reconexão rápida se a sessão durou, lenta se cai em loop
                    delay = 1.0 if self._loop.time() - opened > 30 else min(delay * 2, 30.0)
                    await asyncio.sleep(delay)
        except asyncio.CancelledError:
            log.info("encerrando")
        finally:
            pump.cancel()
            self._mic_on = False
            self.mic.stop()
            self.speaker.stop()
            log.info("áudio fechado")

    async def _session(self, session: Any) -> None:
        async def sender() -> None:
            while True:
                chunk = await self._q.get()
                if chunk == END_OF_AUDIO:
                    await session.end_audio()
                else:
                    await session.send_audio(chunk)

        async def text_sender() -> None:
            while True:
                text = await self._texts.get()
                try:
                    await session.send_text(text)
                except BaseException:
                    self._texts.put_nowait(text)   # não perde o texto se a sessão cair no envio
                    raise

        async def receiver() -> None:
            async for ev in session.events():
                await self._handle(ev, session)

        async with asyncio.TaskGroup() as tg:
            tg.create_task(sender())
            tg.create_task(text_sender())
            tg.create_task(receiver())

    # ---- áudio de entrada (thread do driver) ----
    def _on_mic_chunk(self, chunk: bytes) -> None:
        if not self._mic_on or self._loop is None:
            return
        if self.half_duplex and self.speaker.playing:
            return  # sem AEC: não manda o eco da própria voz pro modelo
        self._loop.call_soon_threadsafe(self._enqueue, chunk)

    def _enqueue(self, chunk: bytes) -> None:
        self._sent += 1
        self._peak = max(getattr(self, "_peak", 0.0), self.mic.level)
        if self._sent == 1:
            log.info("áudio do microfone chegando (nível %.2f)", self.mic.level)
        elif self._sent % 125 == 0:   # ~5 s com blocos de 40 ms
            log.info("mic: %d blocos enviados, pico %.2f%s", self._sent, self._peak,
                     "  ← quase silêncio: microfone certo? mutado?" if self._peak < 0.08 else "")
            self._peak = 0.0
        self._push_audio(chunk)

    def _push_audio(self, chunk: bytes) -> None:
        if self._q.full():
            self._q.get_nowait()
        self._q.put_nowait(chunk)

    # ---- eventos do provider ----
    async def _handle(self, ev: VoiceEvent, session: Any) -> None:
        if isinstance(ev, ResumeHandle):
            self._got_event = True
            self.conversation.set_resume_handle(ev.handle)
            return
        if not isinstance(ev, AudioOut):
            log.info("← %s", ev)
        self._got_event = True
        match ev:
            case UserTranscript(text, finished):
                if self._new_turn:
                    self._start_turn("voice")
                self._user += text
                self.hud.chat(self._id("user"), "user", self._user.strip(), finished, self._via)
                if finished:
                    self._save_user()
                self._set_state("thinking" if finished else "listening")
            case ToolCall() as call:
                self._set_state("thinking")
                result = await self.actions.run(call, self._action_context)
                await session.send_tool_result(call, result)
            case AudioOut(pcm):
                self.speaker.write(pcm)
                self._turn_done = False
                if self._state != "speaking":
                    self.hud.chat(self._id("user"), "user", self._user.strip(), True, self._via)
                    self._save_user()
                    self._set_state("speaking")
            case AssistantTranscript(text, _):
                self._save_user()
                self._asst += text
                self._asst_saved = False
                self.hud.chat(self._id("assistant"), "assistant", self._asst.strip(), False, self._via)
            case Interrupted():
                self.speaker.clear()
                self._save_assistant()   # o que já foi dito fica no histórico
                self._new_turn = True
                self._set_state("listening" if self._mic_on else "idle")
            case TurnComplete():
                self._save_user()
                self._save_assistant()
                self._turn_done = True
                self._new_turn = True

    # ---- turnos da conversa ----
    def _id(self, role: str) -> str:
        return f"t{self._turn}-{role}"

    def _start_turn(self, via: str) -> None:
        self._save_user()
        self._save_assistant()   # turno anterior interrompido sem TurnComplete
        self._turn += 1
        self._via = via
        self._user = self._asst = ""
        self._user_saved = self._asst_saved = False
        self._new_turn = False

    def _save_user(self) -> None:
        if not self._user_saved and self._user.strip():
            self._user_saved = True
            self.conversation.add("user", self._user, self._via)

    def _save_assistant(self) -> None:
        if not self._asst_saved and self._asst.strip():
            self._asst_saved = True
            self.conversation.add("assistant", self._asst, self._via)
            self.hud.chat(self._id("assistant"), "assistant", self._asst.strip(), True, self._via)

    # ---- nível de áudio e fim da fala ----
    async def _level_pump(self) -> None:
        while True:
            await asyncio.sleep(0.04)
            if self.speaker.playing:
                self.hud.set_level(self.speaker.level)
            elif self._state == "speaking" and self._turn_done:
                self._turn_done = False
                self._set_state("listening" if self._mic_on else "idle")
            elif self._mic_on and self._state == "listening":
                self.hud.set_level(self.mic.level)

    def _set_state(self, s: str) -> None:
        if s != self._state:
            self._state = s
            self.hud.state(s)
