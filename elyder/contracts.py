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
    score: float                    # 0..1


class MemoryProvider(Protocol):
    def all(self) -> list[MemoryItem]: ...
    def search(self, query: str, k: int = 4) -> list[MemoryHit]: ...
