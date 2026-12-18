"""Descoberta, validação e despacho de ações — no formato do `core/action_loader.py` do Jarvis.

Todo `elyder/actions/*.py` com um dicionário `TOOL` no módulo vira uma ferramenta do
modelo, sem mexer no orquestrador:

    TOOL = {
        "name":        "recall_memory",          # único, ^[a-zA-Z_][a-zA-Z0-9_]{0,63}$
        "description": "...",                    # o que o modelo lê para decidir chamar
        "parameters":  {"type": "object", ...},  # JSON Schema (OBJECT do Jarvis também vale)
        "handler":     recall_memory,            # função (sync ou async)
    }

O handler recebe `parameters` e, além disso, só o contexto que declarar na assinatura
(`memory`, `hud`, `conversation`, `turn`). Pode devolver dict ou texto.

Arquivo com erro de import, `TOOL` inválido ou nome repetido é registrado no log e
ignorado: nunca derruba a inicialização nem impede as outras ações de carregar.

Erros (ADR 0005, item 6): o que volta ao modelo vai para um terceiro (o Gemini). Por isso
uma exceção nunca chega lá como texto: o modelo recebe só um código e uma frase segura. Quem
quiser dar um motivo ao modelo levanta `ActionError(code, message)`, com texto escrito por nós.
"""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import logging
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .contracts import ToolCall, ToolSpec

log = logging.getLogger("elyder.actions")

ACTIONS_DIR = Path(__file__).resolve().parents[1] / "actions"
CONTEXT_KEYS = ("memory", "hud", "conversation", "turn")
_NAME = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")


class ActionError(Exception):
    """Falha com motivo seguro para o modelo: `message` é texto nosso, nunca de terceiros."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


@dataclass(frozen=True)
class Action:
    spec: ToolSpec
    handler: Callable[..., Any]
    source: str


def _validate(tool: Any) -> str | None:
    """Devolve o motivo da recusa, ou None se o TOOL é válido."""
    if not isinstance(tool, dict):
        return "TOOL não é um dict"
    name = tool.get("name")
    if not isinstance(name, str) or not _NAME.match(name):
        return f"nome inválido: {name!r}"
    if not isinstance(tool.get("description"), str) or not tool["description"].strip():
        return "sem description"
    params = tool.get("parameters", {"type": "object", "properties": {}})
    if not isinstance(params, dict) or str(params.get("type", "")).lower() != "object":
        return "parameters precisa ser um schema de tipo object"
    if not callable(tool.get("handler")):
        return "sem handler chamável"
    return None


class ActionRegistry:
    def __init__(self, actions: dict[str, Action] | None = None) -> None:
        self._actions = dict(actions or {})

    @classmethod
    def discover(cls, directory: Path = ACTIONS_DIR, package: str = "elyder.actions") -> ActionRegistry:
        found: dict[str, Action] = {}
        for path in sorted(directory.glob("*.py")):
            if path.name.startswith("_"):
                continue
            module_name = f"{package}.{path.stem}"
            try:
                spec = importlib.util.spec_from_file_location(module_name, path)
                if spec is None or spec.loader is None:
                    raise ImportError("não foi possível criar o loader")
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
            except Exception as e:
                sys.modules.pop(module_name, None)
                log.warning("ação %s ignorada: erro ao importar (%s: %s)", path.name, type(e).__name__, e)
                continue
            tool = getattr(module, "TOOL", None)
            if tool is None:
                continue   # módulo auxiliar, não é ação
            if reason := _validate(tool):
                log.warning("ação %s ignorada: %s", path.name, reason)
                continue
            if tool["name"] in found:
                log.warning("ação %s ignorada: nome %r já usado por %s",
                            path.name, tool["name"], found[tool["name"]].source)
                continue
            found[tool["name"]] = Action(
                ToolSpec(tool["name"], tool["description"].strip(),
                         tool.get("parameters", {"type": "object", "properties": {}})),
                tool["handler"], path.name)
        log.info("ações carregadas: %s", ", ".join(found) or "nenhuma")
        return cls(found)

    @property
    def names(self) -> list[str]:
        return list(self._actions)

    @property
    def specs(self) -> list[ToolSpec]:
        return [a.spec for a in self._actions.values()]

    async def run(self, call: ToolCall, context: dict[str, Any]) -> dict[str, Any]:
        action = self._actions.get(call.name)
        if action is None:
            return {"error": "unknown_tool", "message": f"ferramenta desconhecida: {call.name}"}
        wanted = inspect.signature(action.handler).parameters
        kwargs = {k: v for k, v in context.items() if k in CONTEXT_KEYS and k in wanted}
        try:
            if inspect.iscoroutinefunction(action.handler):
                result = await action.handler(dict(call.args), **kwargs)
            else:   # em thread: uma ação lenta (rede, disco) não trava o áudio
                result = await asyncio.to_thread(action.handler, dict(call.args), **kwargs)
        except ActionError as e:
            log.warning("ação %s recusou: %s", call.name, e.code)
            return {"error": e.code, "message": e.message}
        except Exception:
            log.exception("ação %s falhou", call.name)   # o detalhe fica só no log
            return {"error": "action_failed", "message": f"{call.name} falhou"}
        return result if isinstance(result, dict) else {"result": str(result)}
