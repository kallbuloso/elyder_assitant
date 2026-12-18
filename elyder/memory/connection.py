"""A conexão com o Sofias Memory: endereço no banco, chave no Cofre e a memória em uso.

Vive fora do Assistente (funciona mesmo sem a chave do Gemini) e troca o provider do
`MemoryRouter` na hora, sem reconectar a voz (Slice 08). Nada aqui devolve a chave.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from .none import NoMemory
from .router import MemoryRouter
from .sofias import MemoryBinding, SofiasClient, SofiasError, SofiasMemory, validate_url

log = logging.getLogger("elyder.memory")

KEY_MAX = 500
ASSISTANT = MemoryBinding()   # o vínculo do Assistente: escopo global


def clean_memory_key(key: Any) -> str:
    if not isinstance(key, str):
        raise ValueError("a chave precisa ser texto")
    key = key.strip()
    if not key or len(key) > KEY_MAX or any(c.isspace() for c in key):
        raise ValueError("isso não parece uma chave do Sofias Memory")
    return key


class MemoryConnection:
    def __init__(self, db: Any, vault: Any, router: MemoryRouter, *,
                 on_change: Callable[[str], None] | None = None,
                 client_factory: Callable[[str, str], SofiasClient] = SofiasClient,
                 background: bool = True) -> None:
        self._db, self._vault, self.router = db, vault, router
        self._on_change = on_change or (lambda _s: None)
        self._client_factory = client_factory
        self._background = background
        self._session_key = ""        # só quando o Cofre falhou: vale até fechar o app
        self._lock = threading.Lock()

    # ---- leitura ----
    def _url(self) -> str:
        return self._db.values().get("memory_url", "") if self._db else ""

    def _saved_key(self) -> str:
        if self._session_key:
            return self._session_key
        try:
            return self._vault.get() if self._vault else ""
        except Exception as e:
            log.warning("não deu para ler o Cofre do Windows: %s", type(e).__name__)
            return ""

    def status(self) -> dict[str, Any]:
        url = self._url()
        return {"configured": bool(url) and not isinstance(self.router.current, NoMemory),
                "url": url, "key_saved": bool(self._saved_key()), "state": self.router.state}

    # ---- ao abrir o app ----
    def start(self) -> None:
        """Liga a memória salva (sem bloquear: o contrato é conferido em segundo plano)."""
        url, key = self._url(), self._saved_key()
        if not (url and key):
            if url:
                log.info("Sofias Memory: endereço salvo sem chave no Cofre; seguindo sem memória")
            return
        try:
            mem = self._memory(url, key)
        except SofiasError as e:
            log.warning("Sofias Memory: endereço salvo inválido (%s)", e.reason)
            return
        self.router.swap(mem)
        if self._background:
            threading.Thread(target=mem.check, name="sofias-check", daemon=True).start()
        else:
            mem.check()

    def _memory(self, url: str, key: str) -> SofiasMemory:
        return SofiasMemory(self._client_factory(url, key), ASSISTANT, on_change=self._on_change)

    # ---- tela ----
    def save(self, url: Any, key: Any = None) -> dict[str, Any]:
        """Testa e só então grava. Sem chave nova, usa a que já está salva."""
        with self._lock:
            try:
                url = validate_url(str(url or ""))
                new_key = clean_memory_key(key) if key else ""
            except SofiasError as e:
                return {"ok": False, "reason": e.reason, "error": e.message}
            except ValueError as e:
                return {"ok": False, "reason": "invalid_key", "error": str(e)}
            use_key = new_key or self._saved_key()
            if not use_key:
                return {"ok": False, "reason": "invalid_key", "error": "informe a chave do Sofias Memory"}
            try:
                client = self._client_factory(url, use_key)
                client.info()
            except SofiasError as e:
                log.info("Sofias Memory: teste falhou (%s)", e.reason)
                return {"ok": False, "reason": e.reason, "error": e.message}
            warning = ""
            if new_key:
                try:
                    self._vault.set(new_key)
                    self._session_key = ""
                except Exception as e:   # sem Cofre: vale só até fechar o app; nunca em texto no disco
                    log.warning("Cofre do Windows indisponível (%s); a chave vale só nesta sessão",
                                type(e).__name__)
                    self._session_key = new_key
                    warning = "não deu para guardar no Cofre do Windows; a chave vale só até fechar o app"
            self._db.save({"memory_url": url})
            mem = SofiasMemory(client, ASSISTANT, on_change=self._on_change)
            self.router.swap(mem)
            log.info("Sofias Memory conectado")
            return {"ok": True, "warning": warning, **self.status()}

    def remove(self) -> dict[str, Any]:
        with self._lock:
            try:
                if self._vault:
                    self._vault.delete()
            except Exception as e:
                return {"ok": False, "error": f"não deu para apagar do Cofre: {type(e).__name__}"}
            self._session_key = ""
            self._db.save({"memory_url": ""})
            self.router.swap(NoMemory())
            log.info("Sofias Memory removido")
            return {"ok": True, **self.status()}
