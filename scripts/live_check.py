"""Живая проверка ассистента на демо-базе. С GIGACHAT_CREDENTIALS — через GigaChat, без — в режиме цитат."""

import asyncio
import os
from pathlib import Path

from docs_assistant.api import default_llm
from docs_assistant.config import Settings
from docs_assistant.ingest import chunk, extract
from docs_assistant.rag import Assistant
from docs_assistant.store import Store

QUESTIONS = [
    "Сколько стоит стрижка бороды?",
    "Можно оплатить картой?",
    "Опаздываю на 20 минут, что делать?",
    "Стрижёте детей? Кто?",
    "Во сколько вы открываетесь в субботу?",
    "Где припарковаться?",
    "Чем мыть бороду дома?",
    "Делаете маникюр?",
    "Какой сегодня курс доллара?",
]


async def main() -> None:
    store = Store(":memory:")
    for path in sorted((Path(__file__).parent.parent / "demo").iterdir()):
        store.add_document(path.name, chunk(extract(path.name, path.read_bytes())))
    settings = Settings()
    assistant = Assistant(store, default_llm(settings), settings.company_name, settings.min_coverage)
    for q in QUESTIONS:
        hits = store.search(q, 3)
        print(f"\n▶ {q}\n  поиск: {[(h.chunk.title.split(' / ')[-1], round(h.coverage, 2)) for h in hits]}")
        if os.environ.get("SEARCH_ONLY"):
            continue
        answer = await assistant.ask(q)
        print(f"  [{answer.mode}, found={answer.found}] {answer.text}")
        print(f"  источники: {[s.document + ' / ' + s.section.split(' / ')[-1] for s in answer.sources]}")


asyncio.run(main())
