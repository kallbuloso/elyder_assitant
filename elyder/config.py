"""Configuração do Elyder: lê o `.env` uma vez e entrega um `Settings` imutável."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

from .settings_store import DEFAULTS, ENV_NAMES, SettingsStore

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    root: Path
    gemini_api_key: str
    model: str = "gemini-3.8-live"
    voice: str | None = None
    assistant_name: str = "Elyder"
    user_name: str = ""
    language: str = "pt-BR"
    theme: str = "dark"
    half_duplex: bool = True
    log_level: str = "INFO"
    debug: bool = False
    ui_dev: bool = False      # ELYDER_UI_DEV=1: janela abre o servidor do Vite (npm run dev)
    ui_dev_url: str = "http://localhost:5173"
    env_file: bool = False      # existe .env na raiz
    key_source: str = ""        # ".env" | "ambiente" | "" (sem chave)
    # de onde veio cada preferência: "tela" | ".env" | "ambiente" | "padrão"
    sources: dict[str, str] = field(default_factory=dict)

    def prefs(self) -> dict[str, str]:
        """As preferências editáveis pela tela, com os valores em uso."""
        return {"language": self.language, "theme": self.theme, "assistant_name": self.assistant_name,
                "user_name": self.user_name, "voice": self.voice or "", "model": self.model}

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def settings_file(self) -> Path:
        return self.data_dir / "settings.json"

    @property
    def frontend_dist(self) -> Path:
        return self.root / "frontend" / "dist" / "index.html"


def load_settings(root: Path = ROOT) -> Settings:
    # O .env manda: o que está nele vence variáveis herdadas do terminal (o VS Code e
    # `$env:` deixam cópias antigas lá). Sem .env, valem só as variáveis de ambiente.
    path = root / ".env"
    file = {k: v for k, v in dotenv_values(path).items() if v is not None} if path.exists() else {}

    def env(name: str, default: str | None = None) -> str | None:
        return file[name] if name in file else os.getenv(name, default)

    key = (env("GEMINI_API_KEY") or "").strip()
    key_source = (".env" if file.get("GEMINI_API_KEY", "").strip() else "ambiente") if key else ""

    # Preferências (ADR 0003): tela (settings.json) > .env > ambiente > padrão
    saved = SettingsStore(root / "data" / "settings.json").values()
    prefs: dict[str, str] = {}
    sources: dict[str, str] = {}
    for name, default in DEFAULTS.items():
        var = ENV_NAMES[name]
        if name in saved:
            prefs[name], sources[name] = saved[name], "tela"
        elif var and (file.get(var) or "").strip():
            prefs[name], sources[name] = file[var].strip(), ".env"
        elif var and var not in file and (os.getenv(var) or "").strip():
            prefs[name], sources[name] = os.environ[var].strip(), "ambiente"
        else:
            prefs[name], sources[name] = default, "padrão"
    if prefs["language"] not in ("pt-BR", "en"):
        prefs["language"], sources["language"] = "pt-BR", "padrão"

    return Settings(
        root=root,
        gemini_api_key=key,
        model=prefs["model"],
        voice=prefs["voice"] or None,
        assistant_name=prefs["assistant_name"],
        user_name=prefs["user_name"],
        language=prefs["language"],
        theme=prefs["theme"],
        sources=sources,
        half_duplex=env("ELYDER_HALF_DUPLEX", "1") != "0",
        log_level=env("ELYDER_LOG", "INFO"),
        debug=env("ELYDER_DEBUG") == "1",
        ui_dev=env("ELYDER_UI_DEV") == "1",
        ui_dev_url=env("ELYDER_UI_DEV_URL") or "http://localhost:5173",
        env_file=path.exists(),
        key_source=key_source,
    )
