"""Извлечение текста из PDF, DOCX, Markdown и TXT и нарезка на фрагменты для поиска."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

from docx import Document as DocxDocument
from pypdf import PdfReader

SUPPORTED = (".pdf", ".docx", ".md", ".txt")
MAX_CHUNK = 900


class UnsupportedFile(ValueError):
    pass


@dataclass(frozen=True)
class Section:
    title: str
    text: str


@dataclass(frozen=True)
class Chunk:
    title: str
    text: str


def extract(filename: str, data: bytes) -> list[Section]:
    name = filename.lower()
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        return [Section(f"стр. {i}", page.extract_text() or "") for i, page in enumerate(reader.pages, 1)]
    if name.endswith(".docx"):
        return _docx_sections(data)
    if name.endswith((".md", ".txt")):
        return _markdown_sections(data.decode("utf-8-sig", errors="replace"))
    raise UnsupportedFile(f"Поддерживаются {', '.join(SUPPORTED)}")


def _docx_sections(data: bytes) -> list[Section]:
    sections: list[Section] = []
    title, lines = "", []
    for p in DocxDocument(io.BytesIO(data)).paragraphs:
        text = p.text.strip()
        if not text:
            continue
        if p.style is not None and p.style.name.lower().startswith(("heading", "заголовок", "title")):
            if lines:
                sections.append(Section(title, "\n".join(lines)))
            title, lines = text, []
        else:
            lines.append(text)
    if lines:
        sections.append(Section(title, "\n".join(lines)))
    return sections


def _markdown_sections(text: str) -> list[Section]:
    """Заголовок раздела — путь по иерархии: «Прайс-лист / Борода и бритьё»."""
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    lines: list[str] = []

    def flush() -> None:
        if any(line.strip() for line in lines):
            sections.append(Section(" / ".join(t for _, t in path), "\n".join(lines).strip()))
        lines.clear()

    for line in text.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.*)", line)
        if heading:
            flush()
            level = len(heading.group(1))
            path = [(lvl, t) for lvl, t in path if lvl < level] + [(level, heading.group(2).strip())]
        else:
            lines.append(line)
    flush()
    return sections


def chunk(sections: list[Section], max_chars: int = MAX_CHUNK) -> list[Chunk]:
    """Режет разделы по абзацам, не разрывая их, пока фрагмент не превышает max_chars."""
    chunks: list[Chunk] = []
    for section in sections:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", section.text) if p.strip()]
        buffer = ""
        for paragraph in paragraphs:
            for piece in _split_long(paragraph, max_chars):
                if buffer and len(buffer) + len(piece) + 2 > max_chars:
                    chunks.append(Chunk(section.title, buffer))
                    buffer = piece
                else:
                    buffer = f"{buffer}\n\n{piece}" if buffer else piece
        if buffer:
            chunks.append(Chunk(section.title, buffer))
    return chunks


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.!?…])\s+", paragraph):
        if current and len(current) + len(sentence) + 1 > max_chars:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    return parts
