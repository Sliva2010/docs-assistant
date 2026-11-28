"""Хранилище документов, фрагментов и заявок в SQLite. Индекс поиска пересобирается при изменениях."""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from docs_assistant.ingest import Chunk
from docs_assistant.search import Bm25, Hit

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, chars INTEGER NOT NULL, uploaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ord INTEGER NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL, question TEXT NOT NULL, created_at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class StoredChunk:
    doc_id: int
    doc_name: str
    title: str
    text: str


@dataclass(frozen=True)
class Found:
    chunk: StoredChunk
    score: float
    coverage: float


class Store:
    def __init__(self, path: str | Path) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()
        self._reindex()

    def _reindex(self) -> None:
        rows = self._db.execute(
            "SELECT c.doc_id, d.name, c.title, c.text FROM chunks c JOIN documents d ON d.id = c.doc_id ORDER BY c.id"
        ).fetchall()
        self._chunks = [StoredChunk(r[0], r[1], r[2], r[3]) for r in rows]
        # Заголовок раздела участвует в поиске: «Цены» находит прайс, даже если в тексте только цифры
        self._index = Bm25([f"{c.title}\n{c.title}\n{c.text}" for c in self._chunks])

    def add_document(self, name: str, chunks: list[Chunk]) -> int:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO documents (name, chars, uploaded_at) VALUES (?, ?, ?)",
                (name, sum(len(c.text) for c in chunks), now),
            )
            doc_id = int(cur.lastrowid or 0)
            self._db.executemany(
                "INSERT INTO chunks (doc_id, ord, title, text) VALUES (?, ?, ?, ?)",
                [(doc_id, i, c.title, c.text) for i, c in enumerate(chunks)],
            )
            self._reindex()
        return doc_id

    def replace_document(self, name: str, chunks: list[Chunk]) -> int:
        """Повторная загрузка файла с тем же именем заменяет старую версию."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM documents WHERE name = ?", (name,))
        return self.add_document(name, chunks)

    def delete_document(self, doc_id: int) -> bool:
        with self._lock, self._db:
            deleted = self._db.execute("DELETE FROM documents WHERE id = ?", (doc_id,)).rowcount > 0
            self._reindex()
        return deleted

    def documents(self) -> list[dict[str, object]]:
        rows = self._db.execute(
            "SELECT d.id, d.name, d.chars, d.uploaded_at, COUNT(c.id) AS chunks "
            "FROM documents d LEFT JOIN chunks c ON c.doc_id = d.id GROUP BY d.id ORDER BY d.id"
        ).fetchall()
        return [dict(r) for r in rows]

    def search(self, query: str, limit: int = 4) -> list[Found]:
        hits: list[Hit] = self._index.search(query, limit)
        return [Found(self._chunks[h.index], h.score, h.coverage) for h in hits]

    def add_lead(self, name: str, contact: str, question: str) -> int:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO leads (name, contact, question, created_at) VALUES (?, ?, ?, ?)",
                (name, contact, question, now),
            )
        return int(cur.lastrowid or 0)

    def leads(self) -> list[dict[str, object]]:
        return [dict(r) for r in self._db.execute("SELECT * FROM leads ORDER BY id DESC").fetchall()]
