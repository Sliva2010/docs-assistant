"""Тонкий асинхронный клиент GigaChat REST API: OAuth-токен с кэшем и chat/completions."""

from __future__ import annotations

import ssl
import time
import uuid
from pathlib import Path
from typing import Protocol

import certifi
import httpx

CERTS = Path(__file__).parent / "certs"


class LLM(Protocol):
    async def complete(self, messages: list[dict[str, str]]) -> str: ...


class LLMError(RuntimeError):
    pass


def russian_tls_context() -> ssl.SSLContext:
    """GigaChat использует сертификаты Минцифры — добавляем их к стандартным корневым."""
    context = ssl.create_default_context(cafile=certifi.where())
    for pem in sorted(CERTS.glob("*.pem")):
        context.load_verify_locations(pem)
    return context


class GigaChat:
    def __init__(
        self,
        credentials: str,
        *,
        scope: str,
        model: str,
        base_url: str,
        auth_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._credentials = credentials
        self._scope, self._model, self._auth_url = scope, model, auth_url
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=60,
            transport=transport,
            verify=russian_tls_context() if transport is None else True,
        )
        self._token: str | None = None
        self._expires_at = 0.0

    async def _access_token(self) -> str:
        if self._token and time.time() < self._expires_at - 60:
            return self._token
        response = await self._client.post(
            self._auth_url,
            data={"scope": self._scope},
            headers={"Authorization": f"Basic {self._credentials}", "RqUID": str(uuid.uuid4())},
        )
        if response.status_code != 200:
            raise LLMError(f"Авторизация GigaChat: HTTP {response.status_code}")
        body = response.json()
        self._token = body["access_token"]
        self._expires_at = body["expires_at"] / 1000  # миллисекунды
        return self._token

    async def complete(self, messages: list[dict[str, str]]) -> str:
        for attempt in (1, 2):
            response = await self._client.post(
                "/chat/completions",
                json={"model": self._model, "messages": messages, "temperature": 0.2, "max_tokens": 700},
                headers={"Authorization": f"Bearer {await self._access_token()}"},
            )
            if response.status_code == 401 and attempt == 1:  # токен отозван раньше срока
                self._token = None
                continue
            if response.status_code != 200:
                raise LLMError(f"GigaChat: HTTP {response.status_code}")
            return response.json()["choices"][0]["message"]["content"].strip()
        raise LLMError("GigaChat: не удалось авторизоваться")

    async def aclose(self) -> None:
        await self._client.aclose()
