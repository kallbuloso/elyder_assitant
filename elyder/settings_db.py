"""Configurações em SQLite (`data/elyder.db`, ADR 0004).

Guarda o que foi escolhido na tela. O que não está aqui é o padrão. A chave da API não
fica aqui: vai para o Cofre do Windows (`api_key.py`). Não há mais `.env`: a importação
única dos arquivos antigos foi retirada depois de usada (Slice 06).
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("elyder")

SCHEMA_VERSION = 1
LANGUAGES = ("pt-BR", "en")
THEMES = ("dark", "light", "system")
NAME_MAX = 40
SOURCES = ("tela", "importado")   # "importado": linhas antigas, da importação do .env

AUDIO_KEYS = ("mic_device", "speaker_device", "half_duplex")
DEVICE_MAX = 200
DEFAULTS: dict[str, str] = {
    "language": "pt-BR",
    "theme": "dark",
    "assistant_name": "Elyder",
    "user_name": "",
    "voice": "",
    "model": "gemini-3.8-live",
    "mic_device": "",        # nome do aparelho; "" = padrão do sistema
    "speaker_device": "",
    "half_duplex": "1",      # "1": microfone mudo enquanto o assistente fala
    "memory_url": "",        # Sofias Memory (Slice 08); "" = sem memória. A chave fica no Cofre
    "memory_conversation": "0",   # "1": a conversa sobe como Session (Slice 09, ADR 0006)
}


def validate(patch: dict[str, Any]) -> dict[str, str]:
    """Confere e normaliza um conjunto de preferências; ValueError diz o que está errado."""
    out: dict[str, str] = {}
    for key, value in patch.items():
        if key not in DEFAULTS:
            raise ValueError(f"configuração desconhecida: {key}")
        if key in ("half_duplex", "memory_conversation") and isinstance(value, bool):
            value = "1" if value else "0"
        if not isinstance(value, str):
            raise ValueError(f"{key}: esperava texto")
        value = value.strip()
        if key == "language" and value not in LANGUAGES:
            raise ValueError(f"idioma não suportado: {value}")
        if key == "theme" and value not in THEMES:
            raise ValueError(f"tema inválido: {value}")
        if key in ("assistant_name", "user_name"):
            if "\n" in value or "\r" in value or len(value) > NAME_MAX:
                raise ValueError(f"{key}: até {NAME_MAX} caracteres, numa linha só")
            if key == "assistant_name" and not value:
                raise ValueError("o assistente precisa de um nome")
        if key in ("voice", "model") and (len(value) > 120 or any(c.isspace() for c in value)):
            raise ValueError(f"{key} inválido: {value!r}")
        if key == "model" and not value:
            raise ValueError("escolha um modelo")
        if key in ("mic_device", "speaker_device") and ("\n" in value or len(value) > DEVICE_MAX):
            raise ValueError(f"{key}: nome de aparelho inválido")
        if key in ("half_duplex", "memory_conversation") and value not in ("0", "1"):
            raise ValueError(f"{key}: use 0 ou 1")
        if key == "memory_url" and value:
            from .memory.sofias import SofiasError, validate_url
            try:
                value = validate_url(value)
            except SofiasError as e:
                raise ValueError(e.message) from None
        out[key] = value
    return out


class SettingsDB:
    """Uma conexão por operação: a ponte do pywebview chama de várias threads."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._open_schema()

    # ---- preferências ----
    def values(self) -> dict[str, str]:
        return {k: v for k, (v, _s) in self._rows().items()}

    def sources(self) -> dict[str, str]:
        return {k: s for k, (_v, s) in self._rows().items()}

    def save(self, patch: dict[str, Any], source: str = "tela") -> dict[str, str]:
        """Valida e grava numa transação só; devolve tudo o que está salvo."""
        assert source in SOURCES
        clean = validate(patch)
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._tx() as db:
            db.executemany(
                "INSERT INTO settings(key, value, source, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, source=excluded.source, "
                "updated_at=excluded.updated_at",
                [(k, v, source, now) for k, v in clean.items()])
        return self.values()

    # ---- marcas internas (ex.: importação feita) ----
    def meta(self, key: str) -> str | None:
        with self._lock, closing(self._connect()) as db:
            row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self._lock, self._tx() as db:
            db.execute("INSERT INTO meta(key, value) VALUES (?, ?) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    # ---- interno ----
    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5)

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        """Transação que também fecha o arquivo (no Windows, conexão aberta trava o banco)."""
        with closing(self._connect()) as db, db:
            yield db

    def _rows(self) -> dict[str, tuple[str, str]]:
        with self._lock, closing(self._connect()) as db:
            rows = db.execute("SELECT key, value, source FROM settings").fetchall()
        good: dict[str, tuple[str, str]] = {}
        for key, value, source in rows:   # um valor ruim não derruba os outros
            try:
                good[key] = (validate({key: value})[key], source)
            except ValueError as e:
                log.warning("elyder.db: ignorando %s", e)
        return good

    def _open_schema(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._migrate()
        except sqlite3.DatabaseError as e:
            bad = self.path.with_name(self.path.name + ".corrompido")
            log.warning("elyder.db ilegível (%s); guardado como %s e começando com os padrões", e, bad.name)
            os.replace(self.path, bad)
            self._migrate()

    def _migrate(self) -> None:
        with closing(self._connect()) as db, db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version < 1:
                db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL, "
                           "source TEXT NOT NULL, updated_at TEXT NOT NULL)")
                db.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
