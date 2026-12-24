"""Ponte Python → HUD (window.hud.*) via pywebview.evaluate_js.

evaluate_js bloqueia; por isso roda numa thread própria com fila.
O nível de áudio é coalescido (só o último valor importa) e enviado a ~25 Hz.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from typing import Any

from ..core.contracts import ORBITS, MemoryHit, MemoryItem


class HudBridge:
    def __init__(self) -> None:
        self._window: Any = None
        self._q: queue.Queue[str] = queue.Queue()
        self._level: float | None = None
        self._ready = threading.Event()
        self._sticky: dict[str, str] = {}   # último setState/setConnection, para repor após recarga
        threading.Thread(target=self._pump, name="hud-bridge", daemon=True).start()

    def attach(self, window: Any) -> None:
        self._window = window

    def mark_ready(self) -> None:
        """A interface carregou. Se já tinha carregado antes (recarga do Vite, F5), a página
        voltou vazia: repõe o último estado de voz e de conexão."""
        if self._ready.is_set():
            for js in list(self._sticky.values()):
                self._q.put(js)
        self._ready.set()

    # ---- API de alto nível ----
    def state(self, s: str) -> None:
        self._call("setState", s, sticky=True)

    def mic(self, on: bool) -> None:
        """Microfone ligado ou desligado (o ícone do botão segue isto, não o estado de voz)."""
        self._call("setMic", bool(on), sticky=True)

    def set_level(self, v: float) -> None:
        self._level = v

    def transcript(self, role: str, text: str, final: bool = True) -> None:
        self._call("transcript", role, text, final)

    def chat(self, msg_id: str, role: str, text: str, final: bool = True, via: str = "") -> None:
        """Cria ou atualiza uma mensagem da conversa (mesmo id = mesma mensagem)."""
        self._call("chat", msg_id, role, text, final, via)

    def set_history(self, turns: list[dict[str, str]]) -> None:
        self._call("setHistory", [{"role": t["role"], "text": t["text"], "ts": t.get("ts", ""),
                                   "via": t.get("via", "")} for t in turns])

    def connection(self, state: str, detail: str = "") -> None:
        """connecting | connected | reconnecting | error"""
        self._call("setConnection", state, detail, sticky=True)

    def notify(self, kind: str, text: str, title: str = "") -> None:
        """Aviso pontual (success | warning | error | info)."""
        self._call("notify", kind, text, title)

    def memory_state(self, state: str) -> None:
        """Estado da memória mudou (ok | unavailable | rejected | unsupported | not_configured).
        A tela avisa uma vez por mudança e atualiza Configurações → Conexões."""
        self._call("setMemoryState", state, sticky=True)

    def conversation_sync(self, status: dict) -> None:
        """Conversa no Sofias Memory (Slice 09): ligada, mensagens aguardando envio, pausa."""
        self._call("setConversationSync", status, sticky=True)

    def set_memories(self, items: list[MemoryItem]) -> None:
        angles: dict[str, int] = {}
        payload = []
        for m in items:
            o = ORBITS.index(m.orbit) if m.orbit in ORBITS else 3
            # espalha os planetas da mesma órbita pelo anel
            n = angles.get(m.orbit, 0)
            angles[m.orbit] = n + 1
            payload.append({"id": m.id, "label": m.label, "o": o, "k": m.kind,
                            "a": (n * 127 + o * 41) % 360})
        self._call("setMemories", payload)

    def show_recall(self, hits: list[MemoryHit]) -> None:
        if not hits:
            return
        top, rest = hits[0], hits[1:]
        edges = [{"from": "core", "to": top.item.id, "score": round(top.score * 100)}]
        edges += [{"from": top.item.id, "to": h.item.id, "score": round(h.score * 100)} for h in rest]
        self._call("focus", top.item.id)
        self._call("recall", edges)

    # ---- memórias na tela (Slice 11) ----
    def recalled(self, msg_id: str, facts: list[dict[str, str]]) -> None:
        """Fatos ({id, text}) que a busca trouxe para a resposta `msg_id`; somam-se aos anteriores."""
        self._call("addRecall", msg_id, facts)

    def fact_gone(self, memory_id: str) -> None:
        self._call("factGone", memory_id)

    def forget_card(self, card: dict[str, str] | None) -> None:
        """O cartão "Apagar este fato?" ({id, text, state, reason}); None fecha."""
        self._call("setForgetCard", card, sticky=True)

    def not_saved(self) -> None:
        """O assistente disse que guardou algo, e nada foi gravado: a tela avisa."""
        self._call("notSaved")

    def dim_recall(self) -> None:
        self._call("dimRecall")

    # ---- internos ----
    def _call(self, fn: str, *args: Any, sticky: bool = False) -> None:
        js_args = ", ".join(json.dumps(a, ensure_ascii=False) for a in args)
        js = f"window.hud && window.hud.{fn}({js_args})"
        if sticky:
            self._sticky[fn] = js
        self._q.put(js)

    def _pump(self) -> None:
        self._ready.wait()
        while True:
            try:
                js = self._q.get(timeout=0.04)
                self._eval(js)
            except queue.Empty:
                pass
            if self._level is not None:
                v, self._level = self._level, None
                self._eval(f"window.hud && window.hud.setLevel({v:.3f})")
            time.sleep(0.0)

    def _eval(self, js: str) -> None:
        if self._window is None:
            return
        try:
            self._window.evaluate_js(js)
        except Exception:  # janela fechando, etc.
            pass
