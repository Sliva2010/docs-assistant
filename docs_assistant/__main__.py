"""Запуск: python -m docs_assistant [--seed demo]"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from docs_assistant.api import create_app
from docs_assistant.config import Settings
from docs_assistant.ingest import chunk, extract
from docs_assistant.store import Store


def main() -> None:
    parser = argparse.ArgumentParser(description="ИИ-ассистент по документам компании")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--seed", help="загрузить все документы из папки перед стартом")
    args = parser.parse_args()

    settings = Settings()
    store = Store(Path(settings.data_dir) / "assistant.db")
    if args.seed:
        for path in sorted(Path(args.seed).iterdir()):
            if path.suffix.lower() in (".md", ".txt", ".pdf", ".docx"):
                store.replace_document(path.name, chunk(extract(path.name, path.read_bytes())))
    uvicorn.run(create_app(settings, store), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
