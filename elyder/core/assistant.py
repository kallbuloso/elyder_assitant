"""Orquestrador: microfone → provider de voz → alto-falante, dirigindo o HUD.

Não conhece pywebview nem o SDK do Gemini: só os contratos.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import logging
from typing import Any

from ..actions.remember_fact import claimed_to_save, offered_to_remember
from ..memory.conversation import ConversationStore, new_id
from ..memory.router import MemoryRouter
from .action_loader import ActionRegistry
from .audio import Microphone, Speaker
from .contracts import (
    AssistantTranscript, AudioOut, FactEdit, Interrupted, MemoryHit, ResumeHandle, ToolCall,
    TurnComplete, TurnInfo, UserTranscript, VoiceEvent, VoiceProvider,
)
from .fact_desk import FactDesk
from .prompt import build_system

log = logging.getLogger("elyder")

END_OF_AUDIO = b""   # marcador na fila do microfone: o usuário desligou o mic
CONFIRM_AFTER = 2.0  # sessão nova que dura isso sem cair conta como configuração aceita
APPLY_TIMEOUT = 25.0


class _Restart(Exception):
    """Aplicar configurações pediu uma sessão nova."""


def _root(e: BaseException) -> BaseException:
    """O TaskGroup embrulha o erro real num ExceptionGroup; desembrulha."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return e


def _event_summary(ev: VoiceEvent) -> str:
    if isinstance(ev, (UserTranscript, AssistantTranscript)):
        return f"{type(ev).__name__}({len(ev.text)} caracteres{', fim' if ev.finished else ''})"
    if isinstance(ev, ToolCall):
        return f"ToolCall({ev.name})"   # os argumentos podem trazer o fato ou a busca
    return type(ev).__name__


class Assistant:
    def __init__(self, provider: VoiceProvider, memory: Any, hud: Any,
                 conversation: ConversationStore, *, actions: ActionRegistry | None = None,
                 assistant_name: str = "Elyder", user_name: str = "", language: str = "pt-BR",
                 model: str = "", voice: str = "",
                 half_duplex: bool = True, mic_device: str = "", speaker_device: str = "") -> None:
        self.provider, self.hud = provider, hud
        # um objeto só para o Assistente e as ações: trocar a memória vale para os dois
        self.memory = memory if isinstance(memory, MemoryRouter) else MemoryRouter(memory)
        self.facts = FactDesk(self.memory, hud)   # memórias na tela e o cartão de apagar (Slice 11)
        self.conversation = conversation
        self.actions = actions if actions is not None else ActionRegistry.discover()
        self._action_context = {"memory": self.memory, "hud": hud, "conversation": conversation}
        self.assistant_name, self.user_name, self.language = assistant_name, user_name, language
        self.model, self.voice = model, voice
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
        self._turn_id = ""                   # uuid do turno: vai para o arquivo e para a memória
        self._wrote_turn = ""                # turno em que a memória já gravou (uma vez por turno)
        self._pending = ("", "")             # (turno, fato) que pediu confirmação
        self._edit: tuple[str, FactEdit | None] = ("", None)   # (turno, corrigir/esquecer à espera)
        self._offered = ""                   # turno em que o assistente ofereceu guardar algo
        self._via = ""                       # "voice" | "text": como o turno atual começou
        self._user_saved = self._asst_saved = True
        self._got_event = False
        self._restart: asyncio.Event | None = None
        self._connect_wait: asyncio.Future[str] | None = None
        self._session_no = 0      # conta sessões abertas
        self._live_session = 0    # a sessão aberta agora (0: nenhuma)

    def system_instruction(self, *, resuming: bool) -> str:
        """Com handle o servidor já tem o contexto; sem ele, vai o histórico salvo."""
        return build_system(assistant_name=self.assistant_name, user_name=self.user_name,
                            language=self.language,
                            history=None if resuming else self.conversation.turns())

    # ---- configurações ----
    def identity(self) -> dict[str, str]:
        return {"assistant_name": self.assistant_name, "user_name": self.user_name,
                "language": self.language, "model": self.model, "voice": self.voice}

    def request_apply(self, prefs: dict[str, str]) -> concurrent.futures.Future[str]:
        """Da thread da GUI. O futuro devolve "" se a sessão nova abriu, ou a mensagem de erro
        (nesse caso a configuração anterior já foi restaurada)."""
        if self._loop is None:
            fut: concurrent.futures.Future[str] = concurrent.futures.Future()
            fut.set_result("o assistente ainda está iniciando")
            return fut
        return asyncio.run_coroutine_threadsafe(self._apply(prefs), self._loop)

    def request_new_key(self, key: str) -> concurrent.futures.Future[str]:
        """Da thread da GUI: reconecta com a chave nova (já testada). Se não abrir, volta à
        anterior. O futuro devolve "" ou a mensagem de erro."""
        if self._loop is None:
            fut: concurrent.futures.Future[str] = concurrent.futures.Future()
            fut.set_result("o assistente ainda está iniciando")
            return fut
        return asyncio.run_coroutine_threadsafe(self._new_key(key), self._loop)

    async def _new_key(self, key: str) -> str:
        await self._wait_turn()
        log.info("reconectando com a chave nova")
        old = self.provider.set_api_key(key)
        err = await self._reconnect()
        if err:
            log.warning("a chave nova não conectou; voltando à anterior")
            self.provider.set_api_key(old)
            await self._reconnect()
        return err

    # ---- áudio (Slice 06): vale na hora, sem reconectar ----
    def audio(self) -> dict[str, Any]:
        return {"mic_device": self.mic.device, "speaker_device": self.speaker.device,
                "half_duplex": self.half_duplex,
                "missing": {"mic": self.mic.missing, "speaker": self.speaker.missing}}

    def request_audio(self, prefs: dict[str, str]) -> concurrent.futures.Future[str]:
        """Da thread da GUI: troca aparelhos e meio-duplex. O futuro devolve "" ou o erro
        (nesse caso o aparelho anterior volta)."""
        if self._loop is None:
            fut: concurrent.futures.Future[str] = concurrent.futures.Future()
            fut.set_result("o assistente ainda está iniciando")
            return fut
        return asyncio.run_coroutine_threadsafe(self._audio(prefs), self._loop)

    async def _audio(self, prefs: dict[str, str]) -> str:
        if "half_duplex" in prefs:
            self.half_duplex = prefs["half_duplex"] != "0"
            log.info("meio-duplex %s", "ligado" if self.half_duplex else "desligado")
        for key, dev, label in (("mic_device", self.mic, "microfone"), ("speaker_device", self.speaker, "alto-falante")):
            if key not in prefs or prefs[key] == dev.device:
                continue
            old = dev.device
            try:
                await asyncio.to_thread(dev.switch, prefs[key])
                log.info("%s: %s", label, dev.name)
            except Exception as e:
                log.warning("não deu para abrir o %s %r: %s", label, prefs[key], e)
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(dev.switch, old)
                return f"não deu para abrir o {label} {prefs[key]!r}: {e}"
        return ""

    # ---- memória (Slice 08): troca na hora, sem reconectar ----
    def set_memory(self, provider: Any) -> Any:
        """De qualquer thread. Devolve o provider anterior. As ferramentas continuam as mesmas
        e o prompt não muda: a disponibilidade da memória aparece só no resultado das ações."""
        return self.memory.swap(provider)

    # ---- limpar conversa (Slice 06) ----
    def request_clear(self) -> concurrent.futures.Future[str]:
        """Da thread da GUI: apaga a conversa e abre uma sessão nova, sem histórico."""
        if self._loop is None:
            fut: concurrent.futures.Future[str] = concurrent.futures.Future()
            fut.set_result("o assistente ainda está iniciando")
            return fut
        return asyncio.run_coroutine_threadsafe(self._clear(), self._loop)

    async def _clear(self) -> str:
        self.speaker.clear()
        while not self._texts.empty():
            self._texts.get_nowait()
        self._user = self._asst = ""
        self._user_saved = self._asst_saved = True   # nada do turno em andamento é salvo
        self._new_turn = True
        self._pending, self._edit, self._offered = ("", ""), ("", None), ""   # nada fica esperando um "sim"
        self.conversation.clear()
        self.facts.reset()
        self.hud.set_history([])
        self._set_state("listening" if self._mic_on else "idle")
        log.info("conversa apagada; abrindo sessão nova")
        return await self._reconnect()

    # ---- conversa restaurada do Sofias Memory (Slice 09) ----
    def request_history_changed(self) -> None:
        """De qualquer thread: o histórico mudou fora da conversa (veio do servidor). A tela
        recebe o histórico novo e a voz reabre com ele no prompt, sem cortar uma resposta."""
        if self._loop is not None:
            asyncio.run_coroutine_threadsafe(self._history_changed(), self._loop)

    async def _history_changed(self) -> None:
        await self._wait_turn()
        self.hud.set_history(self.conversation.turns())
        log.info("histórico atualizado pelo Sofias Memory; reabrindo a sessão de voz")
        await self._reconnect()

    async def _wait_turn(self) -> None:
        """Não corta a resposta no meio: espera o turno acabar (no máximo 30 s)."""
        for _ in range(300):
            if self._state not in ("speaking", "thinking") and not self.speaker.playing:
                break
            await asyncio.sleep(0.1)

    async def _apply(self, prefs: dict[str, str]) -> str:
        old = self.identity()
        new = {**old, **{k: v for k, v in prefs.items() if k in old}}
        if new == old:
            return ""
        await self._wait_turn()
        log.info("aplicando configurações: %s", {k: v for k, v in new.items() if old[k] != v})
        self._set_identity(new)
        err = await self._reconnect()
        if err:
            log.warning("a configuração nova não conectou (%s); voltando à anterior", err)
            self._set_identity(old)
            await self._reconnect()
        return err

    def _set_identity(self, p: dict[str, str]) -> None:
        self.assistant_name, self.user_name, self.language = p["assistant_name"], p["user_name"], p["language"]
        self.model, self.voice = p["model"], p["voice"]
        configure = getattr(self.provider, "configure", None)
        if configure:
            configure(model=p["model"], voice=p["voice"], language=p["language"])

    async def _reconnect(self) -> str:
        assert self._loop and self._restart
        # a sessão antiga tem a identidade antiga: começa do zero, com o histórico no prompt
        self.conversation.set_resume_handle(None)
        fut: asyncio.Future[str] = self._loop.create_future()
        self._connect_wait = fut
        self._restart.set()
        try:
            return await asyncio.wait_for(fut, APPLY_TIMEOUT)
        except TimeoutError:
            return "a conexão com a configuração nova demorou demais"
        finally:
            self._connect_wait = None

    def _resolve_connect(self, err: str) -> None:
        if self._connect_wait and not self._connect_wait.done():
            self._connect_wait.set_result(err)

    def _confirm_session(self, n: int) -> None:
        if self._live_session == n:
            self._resolve_connect("")

    # ---- chamado pela UI (qualquer thread) ----
    def request_toggle_mic(self) -> None:
        if self._loop:
            self._loop.call_soon_threadsafe(self._toggle_mic)

    def _toggle_mic(self) -> None:
        self._mic_on = not self._mic_on
        self._sent = 0
        log.info("microfone %s", "LIGADO" if self._mic_on else "desligado")
        self.hud.mic(self._mic_on)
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
        self._restart = asyncio.Event()
        self.hud.set_history(self.conversation.turns())
        self.hud.state("idle")
        self.hud.mic(False)
        self.speaker.start()
        self.mic.start(self._on_mic_chunk)
        log.info("microfone: %s", self.mic.name)
        pump = asyncio.create_task(self._level_pump())
        delay = 1.0
        dropped = False   # já caiu uma vez: a próxima tentativa é "reconectando"
        try:
            while True:
                self._restart.clear()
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
                        self._session_no += 1
                        self._live_session = self._session_no
                        self._loop.call_later(CONFIRM_AFTER, self._confirm_session, self._session_no)
                        await self._session(session)
                except Exception as e:  # queda de rede, fim de conexão, handle expirado, etc.
                    err = _root(e)
                    self._live_session = 0
                    dropped = True
                    if isinstance(err, _Restart):
                        log.info("reconectando com as configurações novas")
                        continue
                    self._resolve_connect(f"{type(err).__name__}: {err}")
                    if "api key" in str(err).lower():
                        self.hud.connection("error", "A chave da API foi recusada. "
                                                     "Troque-a na aba Chave das configurações.")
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
                    await self._backoff(delay)
        except asyncio.CancelledError:
            log.info("encerrando")
        finally:
            pump.cancel()
            self._mic_on = False
            self.mic.stop()
            self.speaker.stop()
            self.facts.reset()
            log.info("áudio fechado")

    async def _backoff(self, delay: float) -> None:
        """Espera antes de reconectar; aplicar configurações acorda antes da hora."""
        assert self._restart
        sleeper = asyncio.ensure_future(asyncio.sleep(delay))
        waker = asyncio.ensure_future(self._restart.wait())
        try:
            await asyncio.wait({sleeper, waker}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            sleeper.cancel()
            waker.cancel()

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

        async def restarter() -> None:
            assert self._restart
            await self._restart.wait()
            raise _Restart()

        async with asyncio.TaskGroup() as tg:
            tg.create_task(restarter())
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
            log.info("← %s", _event_summary(ev))   # o que foi dito não vai para o log
            log.debug("← %s", ev)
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
                result = await self.actions.run(call, {**self._action_context, "turn": self._turn_info()})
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
                self._expire_edit()
                self._new_turn = True
                self._set_state("listening" if self._mic_on else "idle")
            case TurnComplete():
                self._save_user()
                self._save_assistant()
                self._expire_edit()      # era este o turno de confirmar; o cartão fecha
                self._turn_done = True
                self._new_turn = True

    # ---- turnos da conversa ----
    def _turn_info(self) -> TurnInfo:
        """O turno visto pelo app. Depois de TurnComplete/Interrupted não há turno do usuário
        aberto: uma chamada ali não foi pedida por ele (ADR 0005, item 2)."""
        open_turn = not self._new_turn and bool(self._turn_id)
        turn_id = self._turn_id if open_turn else ""
        pending_turn, pending = self._pending
        edit_turn, edit = self._edit
        conversation_id = self.conversation.conversation_id
        answer_id = self._id("assistant")
        return TurnInfo(
            conversation_id=conversation_id, turn_id=turn_id,
            user_text=self._user.strip() if open_turn else "", user_started=open_turn,
            wrote=open_turn and self._wrote_turn == turn_id,
            pending=pending if open_turn and pending_turn and pending_turn != turn_id else "",
            offered=open_turn and bool(self._offered) and self._offered != turn_id,
            on_written=lambda: setattr(self, "_wrote_turn", turn_id),
            on_pending=lambda fact: self._ask(conversation_id, turn_id, fact=fact),
            edit=edit if open_turn and edit_turn != turn_id else None,
            on_edit=lambda e: self._ask(conversation_id, turn_id, edit=e),
            forgotten=open_turn and self.facts.forgotten(edit),
            forget=self.facts.forget_by_voice, on_gone=self.facts.gone,
            on_recall=lambda hits: self._recalled(conversation_id, answer_id, hits),
        )

    def _ask(self, conversation_id: str, turn_id: str, *, fact: str = "", edit: FactEdit | None = None) -> None:
        """Deixa um pedido esperando o próximo turno. Só um: o "sim" nunca serve para dois."""
        if conversation_id != self.conversation.conversation_id:
            return   # a conversa foi limpa enquanto a ação rodava
        self._pending = (turn_id, fact) if fact else ("", "")
        self._edit = (turn_id, edit) if edit else ("", None)
        self.facts.ask(edit)

    def _expire_edit(self) -> None:
        """Corrigir/esquecer espera só o turno seguinte ao do pedido."""
        if self._edit[0] and self._edit[0] != self._turn_id:
            self._edit = ("", None)
            self.facts.ask(None)

    def _recalled(self, conversation_id: str, answer_id: str, hits: list[MemoryHit]) -> None:
        if conversation_id == self.conversation.conversation_id:   # senão, foi limpa durante a busca
            self.facts.recalled(answer_id, hits)

    def _id(self, role: str) -> str:
        return f"t{self._turn}-{role}"

    def _start_turn(self, via: str) -> None:
        self._save_user()
        self._save_assistant()   # turno anterior interrompido sem TurnComplete
        self._turn += 1
        if self._pending[0] and self._pending[0] != self._turn_id:
            self._pending = ("", "")         # a confirmação vale só no turno seguinte
        self._expire_edit()
        self.facts.settle()
        if self._offered and self._offered != self._turn_id:
            self._offered = ""
        self._turn_id = new_id()
        self._via = via
        self._user = self._asst = ""
        self._user_saved = self._asst_saved = False
        self._new_turn = False

    def _save_user(self) -> None:
        if not self._user_saved and self._user.strip():
            self._user_saved = True
            self.conversation.add("user", self._user, self._via, self._turn_id)

    def _save_assistant(self) -> None:
        if not self._asst_saved and self._asst.strip():
            self._asst_saved = True
            if offered_to_remember(self._asst):
                self._offered = self._turn_id   # o "sim" do próximo turno confirma a oferta
            if self._wrote_turn != self._turn_id and claimed_to_save(self._asst, self._user):
                log.warning("o assistente disse que guardou, mas nada foi gravado neste turno")
                self.hud.not_saved()
            self.conversation.add("assistant", self._asst, self._via, self._turn_id)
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
