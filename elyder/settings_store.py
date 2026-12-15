"""Preferências salvas pela tela de configurações (`data/settings.json`, ADR 0003).

Só guarda o que a pessoa escolheu na tela. O que não está aqui cai no `.env`, depois no
ambiente e por fim no padrão (ver `config.load_settings`).
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

log = logging.getLogger("elyder")

VERSION = 1
LANGUAGES = ("pt-BR", "en")
THEMES = ("dark", "light", "system")
NAME_MAX = 40

# preferência → variável do .env que serve de valor inicial (None: só pela tela)
ENV_NAMES: dict[str, str | None] = {
    "language": "ELYDER_LANGUAGE",
    "theme": None,
    "assistant_name": "ELYDER_NAME",
    "user_name": "ELYDER_USER_NAME",
    "voice": "ELYDER_VOICE",
    "model": "ELYDER_MODEL",
}
DEFAULTS: dict[str, str] = {
    "language": "pt-BR",
    "theme": "dark",
    "assistant_name": "Elyder",
    "user_name": "",
    "voice": "",
    "model": "gemini-3.8-live",
}


def validate(patch: dict[str, Any]) -> dict[str, str]:
    """Confere e normaliza um conjunto de preferências; ValueError diz o que está errado."""
    out: dict[str, str] = {}
    for key, value in patch.items():
        if key not in DEFAULTS:
            raise ValueError(f"configuração desconhecida: {key}")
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
        out[key] = value
    return out


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._values = self._load()

    def values(self) -> dict[str, str]:
        with self._lock:
            return dict(self._values)

    def save(self, patch: dict[str, Any]) -> dict[str, str]:
        """Valida, junta com o que já está salvo e grava de forma atômica."""
        clean = validate(patch)
        with self._lock:
            merged = {**self._values, **clean}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": VERSION, "prefs": merged}, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            os.replace(tmp, self.path)
            self._values = merged
            return dict(merged)

    def _load(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        try:
            prefs = json.loads(self.path.read_text(encoding="utf-8")).get("prefs", {})
        except (OSError, ValueError, AttributeError) as e:
            log.warning("settings.json ilegível (%s); usando .env e padrões", e)
            return {}
        good: dict[str, str] = {}
        for key, value in prefs.items():   # um valor ruim não derruba os outros
            try:
                good.update(validate({key: value}))
            except ValueError as e:
                log.warning("settings.json: ignorando %s", e)
        return good
