"""Записывает реальные ответы ассистента на типовые вопросы для демо на статическом сайте.

GIGACHAT_CREDENTIALS=... python scripts/record_demo.py  →  site/src/data/answers.json
"""

import asyncio
import json
from pathlib import Path

from docs_assistant.api import default_llm
from docs_assistant.config import Settings
from docs_assistant.ingest import chunk, extract
from docs_assistant.rag import Assistant
from docs_assistant.store import Store

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = [
    "Сколько стоит мужская стрижка?",
    "Сколько стоит моделирование бороды?",
    "Можно оплатить картой?",
    "Как отменить запись?",
    "Опаздываю на 20 минут, что делать?",
    "Стрижёте детей?",
    "Во сколько вы открываетесь в субботу?",
    "Где вы находитесь?",
    "Есть парковка?",
    "Чем мыть бороду дома?",
    "Что делать, если стрижка не понравилась?",
    "Делаете маникюр?",
    "Какой сегодня курс доллара?",
]


async def main() -> None:
    store = Store(":memory:")
    for path in sorted((ROOT / "demo").iterdir()):
        store.add_document(path.name, chunk(extract(path.name, path.read_bytes())))
    settings = Settings()
    assistant = Assistant(store, default_llm(settings), settings.company_name, settings.min_coverage)
    out = []
    for q in QUESTIONS:
        a = await assistant.ask(q)
        out.append(
            {
                "q": q,
                "text": a.text,
                "found": a.found,
                "mode": a.mode,
                "sources": [
                    {"n": s.n, "document": s.document, "section": s.section.split(" / ")[-1]} for s in a.sources
                ],
            }
        )
        print(a.mode, a.found, "|", q, "→", a.text[:90])
    target = ROOT / "site" / "src" / "data" / "answers.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


asyncio.run(main())
