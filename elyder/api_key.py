"""Chave da API no Cofre de Credenciais do Windows, via `keyring` (ADR 0004).

A chave nunca vai para o banco, o log ou a tela. Mensagens de erro passam por `redact`.
"""

from __future__ import annotations

import logging

log = logging.getLogger("elyder")

SERVICE = "Elyder Assistant"
USERNAME = "gemini_api_key"
MEMORY_USERNAME = "sofias_memory_api_key"   # entrada própria, separada da do Gemini (ADR 0005)
KEY_MAX = 200


class KeyVault:
    """Ler, salvar e apagar uma chave. `service` muda só nos testes do app real; `username`
    separa as entradas (Gemini e Sofias Memory)."""

    def __init__(self, service: str = SERVICE, username: str = USERNAME) -> None:
        self.service, self.username = service, username

    def get(self) -> str:
        import keyring
        return (keyring.get_password(self.service, self.username) or "").strip()

    def set(self, key: str) -> None:
        import keyring
        keyring.set_password(self.service, self.username, key)

    def delete(self) -> None:
        import keyring
        from keyring.errors import PasswordDeleteError
        try:
            keyring.delete_password(self.service, self.username)
        except PasswordDeleteError:
            pass   # já não estava lá


def clean_key(key: object) -> str:
    """Confere o formato (sem chamar a API); ValueError diz o que está errado."""
    if not isinstance(key, str):
        raise ValueError("a chave precisa ser texto")
    key = key.strip()
    if not key:
        raise ValueError("cole a chave da API")
    if len(key) > KEY_MAX or any(c.isspace() for c in key):
        raise ValueError("isso não parece uma chave da API (tem espaços ou é longo demais)")
    return key


def redact(text: str, key: str) -> str:
    return text.replace(key, "•••") if key else text


def check_key(key: str) -> str:
    """Testa a chave listando um modelo. Devolve "" se ela vale ou a mensagem de erro."""
    from google import genai
    try:
        client = genai.Client(api_key=key)
        next(iter(client.models.list(config={"page_size": 1})), None)
        return ""
    except Exception as e:
        msg = redact(f"{type(e).__name__}: {e}", key)
        log.warning("chave recusada: %s", msg[:200])
        if "API_KEY_INVALID" in msg or "API key not valid" in msg:
            return "a API recusou esta chave (API key not valid)"
        return msg[:300]
