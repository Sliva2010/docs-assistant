"""HTTP API и раздача виджета. create_app() принимает зависимости — удобно для тестов."""

from __future__ import annotations

import hmac
import logging
import time
from collections import defaultdict, deque
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from docs_assistant.config import Settings
from docs_assistant.ingest import SUPPORTED, UnsupportedFile, chunk, extract
from docs_assistant.llm import LLM, GigaChat
from docs_assistant.rag import Assistant
from docs_assistant.store import Store

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 10 * 1024 * 1024


class Message(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=2000)


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    history: list[Message] = Field(default_factory=list, max_length=12)


class LeadRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    contact: str = Field(min_length=3, max_length=100)
    question: str = Field(default="", max_length=1000)


class RateLimiter:
    """Скользящее окно на IP: защищает платный LLM от перебора."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        window = self.hits[key]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self.per_minute:
            raise HTTPException(429, "Слишком много вопросов, попробуйте через минуту")
        window.append(now)


def default_llm(settings: Settings) -> LLM | None:
    if settings.gigachat_credentials is None:
        return None
    return GigaChat(
        settings.gigachat_credentials.get_secret_value(),
        scope=settings.gigachat_scope,
        model=settings.gigachat_model,
        base_url=settings.gigachat_base_url,
        auth_url=settings.gigachat_auth_url,
    )


def create_app(settings: Settings | None = None, store: Store | None = None, llm: LLM | None = None) -> FastAPI:
    settings = settings or Settings()
    store = store or Store(Path(settings.data_dir) / "assistant.db")
    llm = llm if llm is not None else default_llm(settings)
    assistant = Assistant(store, llm, settings.company_name, settings.min_coverage)
    limiter = RateLimiter(settings.ask_rate_per_minute)

    app = FastAPI(title="docs-assistant", version="1.0.0", docs_url="/api/docs", redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST"])
    app.state.store = store

    def require_admin(authorization: Annotated[str, Header()] = "") -> None:
        token = settings.admin_token.get_secret_value()
        if not token or not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "Нужен токен администратора")

    admin = [Depends(require_admin)]

    @app.get("/api/health")
    def health() -> dict[str, object]:
        return {"ok": True, "mode": "llm" if llm else "quotes", "documents": len(store.documents())}

    @app.get("/api/config")
    def public_config() -> dict[str, str]:
        return {"company": settings.company_name}

    @app.post("/api/ask")
    async def ask(body: AskRequest, request: Request) -> dict[str, object]:
        limiter.check(request.client.host if request.client else "unknown")
        answer = await assistant.ask(body.question, [m.model_dump() for m in body.history])
        return asdict(answer)

    @app.post("/api/leads", status_code=201)
    async def lead(body: LeadRequest) -> dict[str, int]:
        lead_id = store.add_lead(body.name, body.contact, body.question)
        await notify_telegram(
            settings, f"Заявка #{lead_id} из ассистента\n{body.name}, {body.contact}\n{body.question}"
        )
        return {"id": lead_id}

    @app.get("/api/documents", dependencies=admin)
    def list_documents() -> list[dict[str, object]]:
        return store.documents()

    @app.post("/api/documents", dependencies=admin, status_code=201)
    async def upload(file: Annotated[UploadFile, File()]) -> dict[str, object]:
        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "Файл больше 10 МБ")
        name = Path(file.filename or "document.txt").name
        try:
            chunks = chunk(extract(name, data))
        except UnsupportedFile as error:
            raise HTTPException(415, str(error)) from error
        except Exception as error:
            raise HTTPException(422, "Не удалось прочитать файл") from error
        if not chunks:
            raise HTTPException(422, "В файле не найден текст (скан без распознавания?)")
        return {"id": store.replace_document(name, chunks), "name": name, "chunks": len(chunks)}

    @app.delete("/api/documents/{doc_id}", dependencies=admin)
    def delete(doc_id: int) -> dict[str, bool]:
        if not store.delete_document(doc_id):
            raise HTTPException(404, "Документ не найден")
        return {"ok": True}

    @app.get("/api/leads", dependencies=admin)
    def list_leads() -> list[dict[str, object]]:
        return store.leads()

    @app.get("/", include_in_schema=False)
    def demo() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/admin", include_in_schema=False)
    def admin_page() -> FileResponse:
        return FileResponse(STATIC / "admin.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    app.state.supported = SUPPORTED
    return app


async def notify_telegram(settings: Settings, text: str) -> None:
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token.get_secret_value()}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(url, json={"chat_id": settings.telegram_chat_id, "text": text})
    except httpx.HTTPError:
        log.warning("Не удалось отправить заявку в Telegram")
