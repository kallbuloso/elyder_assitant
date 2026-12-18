"""Slice 02: ações descobertas, validadas e despachadas como no Jarvis."""

from __future__ import annotations

import asyncio
import logging
import textwrap

from elyder.core.action_loader import ActionRegistry
from elyder.core.contracts import ToolCall

GOOD = '''
TOOL = {"name": "echo", "description": "repete", "handler": lambda parameters: parameters["x"]}
'''


def _write(tmp_path, files):
    for name, code in files.items():
        (tmp_path / name).write_text(textwrap.dedent(code), encoding="utf-8")
    return ActionRegistry.discover(tmp_path, package=f"t_{tmp_path.name}")


def test_builtin_recall_memory_is_discovered():
    reg = ActionRegistry.discover()
    assert "recall_memory" in reg.names
    spec = next(s for s in reg.specs if s.name == "recall_memory")
    assert spec.parameters["required"] == ["query"]


def test_bad_files_are_skipped_and_logged(tmp_path, caplog):
    caplog.set_level(logging.WARNING, "elyder.actions")
    reg = _write(tmp_path, {
        "a_good.py": GOOD,
        "b_import_error.py": "import modulo_que_nao_existe\n",
        "c_no_handler.py": 'TOOL = {"name": "x", "description": "d"}\n',
        "d_bad_name.py": 'TOOL = {"name": "1-x", "description": "d", "handler": print}\n',
        "e_duplicate.py": GOOD,
        "helper.py": "VALOR = 1\n",          # sem TOOL: módulo auxiliar, ignorado em silêncio
        "_private.py": "raise RuntimeError\n",  # começa com _: nem importa
    })
    assert reg.names == ["echo"]
    text = caplog.text
    assert "b_import_error.py" in text and "c_no_handler.py" in text
    assert "d_bad_name.py" in text and "e_duplicate.py" in text
    assert "helper.py" not in text and "_private.py" not in text


def test_dispatch_injects_only_declared_context(tmp_path):
    reg = _write(tmp_path, {"ctx.py": '''
        seen = {}
        def handler(parameters, memory):
            seen["kw"] = memory
            return {"ok": parameters["n"] + 1}
        TOOL = {"name": "ctx", "description": "d", "handler": handler}
    '''})
    ctx = {"memory": "MEM", "hud": "HUD", "conversation": "CONV"}
    assert asyncio.run(reg.run(ToolCall("1", "ctx", {"n": 1}), ctx)) == {"ok": 2}


def test_async_handler_text_result_and_errors(tmp_path):
    reg = _write(tmp_path, {"m.py": '''
        async def hello(parameters):
            return "oi " + parameters["nome"]
        TOOL = {"name": "hello", "description": "d", "handler": hello}
    ''', "o.py": '''
        def boom(parameters):
            raise ValueError("ruim")
        TOOL = {"name": "boom", "description": "d", "handler": boom}
    '''})
    run = lambda name, args: asyncio.run(reg.run(ToolCall("1", name, args), {}))  # noqa: E731
    assert run("hello", {"nome": "Ana"}) == {"result": "oi Ana"}
    assert run("boom", {}) == {"error": "action_failed", "message": "boom falhou"}
    assert run("nao_existe", {})["error"] == "unknown_tool"


def test_exception_text_never_reaches_the_model(tmp_path, caplog):
    """ADR 0005, item 6: o texto da exceção (endereço, resposta do servidor) fica só no log."""
    reg = _write(tmp_path, {"leak.py": '''
        from elyder.core.action_loader import ActionError
        def leak(parameters):
            raise RuntimeError("https://mem.interno:8443 respondeu: segredo-do-servidor")
        def safe(parameters):
            raise ActionError("unavailable", "memória indisponível agora")
        TOOL = {"name": "leak", "description": "d", "handler": leak}
    ''', "safe.py": '''
        from elyder.core.action_loader import ActionError
        def safe(parameters):
            raise ActionError("unavailable", "memória indisponível agora")
        TOOL = {"name": "safe", "description": "d", "handler": safe}
    '''})
    out = asyncio.run(reg.run(ToolCall("1", "leak", {}), {}))
    assert "segredo" not in str(out) and "mem.interno" not in str(out) and "RuntimeError" not in str(out)
    assert "segredo-do-servidor" in caplog.text
    assert asyncio.run(reg.run(ToolCall("1", "safe", {}), {})) == {
        "error": "unavailable", "message": "memória indisponível agora"}
