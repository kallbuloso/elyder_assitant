"""Contratos do Elyder. Tudo que é trocável (voz, memória) mora atrás destes tipos.

Regra: a UI e o app só conhecem estes contratos, nunca o SDK de um provider.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol


# ---------- voz ----------

@dataclass(frozen=True)
class UserTranscript:
    text: str          # delta (pedaço novo), não o texto acumulado
    finished: bool = False


@dataclass(frozen=True)
class AssistantTranscript:
    text: str          # delta
    finished: bool = False


@dataclass(frozen=True)
class AudioOut:
    pcm: bytes         # PCM16 mono, taxa = VoiceProvider.output_rate


@dataclass(frozen=True)
class Interrupted:
    """O usuário falou por cima: descartar o áudio pendente."""


@dataclass(frozen=True)
class TurnComplete:
    pass


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ResumeHandle:
    """Novo handle de retomada: quem guardar pode reabrir a sessão com o contexto do servidor."""
    handle: str


VoiceEvent = (UserTranscript | AssistantTranscript | AudioOut | Interrupted | TurnComplete
              | ToolCall | ResumeHandle)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]   # JSON Schema


class VoiceSession(Protocol):
    async def send_audio(self, pcm: bytes) -> None: ...
    async def send_text(self, text: str) -> None: ...
    async def end_audio(self) -> None:
        """Microfone desligado: o que foi falado até aqui já é o turno completo."""
        ...
    async def send_tool_result(self, call: ToolCall, result: dict[str, Any]) -> None: ...
    def events(self) -> AsyncIterator[VoiceEvent]: ...


class VoiceProvider(Protocol):
    input_rate: int
    output_rate: int

    def connect(self, *, system_instruction: str, tools: list[ToolSpec],
                resume_handle: str | None = None) -> Any:
        """Retorna um async context manager que entrega uma VoiceSession.

        Com `resume_handle`, o servidor retoma a conversa anterior; sem ele, sessão nova."""
        ...


# ---------- memória ----------

ORBITS = ("rotina", "projetos", "pessoas", "conhecimento")


@dataclass(frozen=True)
class MemoryItem:
    id: str
    label: str
    orbit: str                      # um de ORBITS
    content: str = ""
    kind: str = "teal"              # cor do planeta no HUD: teal | copper
    related: tuple[str, ...] = ()


@dataclass(frozen=True)
class MemoryHit:
    item: MemoryItem
    relevance: float                # valor do provider; no Sofias Memory, cosseno em [-1, 1]

    @property
    def score(self) -> float:
        """Só para exibir: 0..1. Nunca use para filtrar (filtre por `relevance`)."""
        return min(1.0, max(0.0, self.relevance))


class MemoryUnavailable(Exception):
    """A memória não pôde responder. `reason`: not_configured | unavailable | rejected |
    unsupported. Texto sempre nosso, nunca de terceiros (ADR 0005, item 6)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class RememberResult:
    """`status`: saved | not_saved | unknown (tempo esgotado: pode ter gravado)."""
    status: str
    reason: str = ""
    memory_id: str = ""


@dataclass(frozen=True)
class FactEdit:
    """Um pedido de corrigir ou esquecer esperando o usuário (Slice 10, ADR 0007). `options`: os
    fatos que o app achou; `confirm`: falta só o "sim" para o único deles (senão, falta escolher)."""
    op: str                          # correct | forget
    options: tuple[MemoryHit, ...]
    new_fact: str = ""
    confirm: bool = False


@dataclass
class TurnInfo:
    """O turno em que uma ação roda, visto pelo app (não pelo modelo). Usado pela trava de
    gravação (ADR 0005, item 2). `pending`: fato que pediu confirmação no turno anterior;
    `offered`: o assistente terminou o turno anterior perguntando se podia guardar algo."""
    conversation_id: str
    turn_id: str
    user_text: str            # transcrição do usuário neste turno ("" se ainda não chegou)
    user_started: bool        # o turno foi aberto por fala ou texto do usuário
    wrote: bool = False       # já houve gravação neste turno
    pending: str = ""
    offered: bool = False
    on_written: Any = None    # Callable[[], None]
    on_pending: Any = None    # Callable[[str], None]
    edit: FactEdit | None = None   # o pedido de corrigir/esquecer deixado no turno anterior
    on_edit: Any = None       # Callable[[FactEdit], None]
    # a tela (Slice 11)
    forgotten: bool = False   # o fato do pedido à espera já foi apagado (ex.: pelo botão)
    forget: Any = None        # Callable[[FactEdit], RememberResult]: a voz e o botão disputam a mesma trava
    on_gone: Any = None       # Callable[[str], None]: este id deixou de valer
    on_recall: Any = None     # Callable[[list[MemoryHit]], None]: o que a busca trouxe para esta resposta


class MemoryProvider(Protocol):
    """Leitura. O que voltar de `describe` vai ao modelo como dado, nunca como instrução."""
    def all(self) -> list[MemoryItem]: ...
    def search(self, query: str, k: int = 4) -> list[MemoryHit]: ...   # pode levantar MemoryUnavailable
    def describe(self, hits: list[MemoryHit]) -> str: ...


class MemoryWriter(Protocol):
    """Escrita, separada da leitura (ADR 0005, item 10). Quem autoriza é quem chama: o
    provider só grava; a trava "só com pedido do usuário" fica na ação (ADR 0005, item 2)."""
    def remember(self, content: str, kind: str, *, conversation_id: str, turn_id: str) -> RememberResult: ...
    def correct(self, memory_id: str, content: str, *, conversation_id: str, turn_id: str) -> RememberResult: ...
    def forget(self, memory_id: str, content: str) -> RememberResult: ...
