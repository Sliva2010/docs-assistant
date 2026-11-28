from pathlib import Path

import pytest

from docs_assistant.ingest import Section, chunk, extract
from docs_assistant.search import Bm25, tokens
from docs_assistant.store import Store

DEMO = Path(__file__).resolve().parent.parent / "demo"


@pytest.fixture
def store():
    s = Store(":memory:")
    for path in sorted(DEMO.iterdir()):
        s.add_document(path.name, chunk(extract(path.name, path.read_bytes())))
    return s


def test_russian_stemming_matches_word_forms():
    assert set(tokens("бороды")) == set(tokens("бородой")) == set(tokens("борода"))
    assert "и" not in tokens("стрижка и борода")


def test_numbers_and_units_do_not_drive_ranking():
    index = Bm25(
        ["Камуфляж седины — 700 ₽, 20 минут.", "Если вы опоздали больше чем на 15 минут, мастер перенесёт запись."]
    )
    assert index.search("опоздал на 20 минут")[0].index == 1


def test_markdown_sections_keep_heading_path():
    sections = extract("p.md", "# Прайс\n\n## Борода\n\nМоделирование — 900 ₽\n".encode())
    assert sections == [Section("Прайс / Борода", "Моделирование — 900 ₽")]


def test_long_text_is_split_by_sentences():
    text = " ".join(f"Предложение номер {i}." for i in range(200))
    parts = chunk([Section("Раздел", text)], max_chars=300)
    assert len(parts) > 5
    assert all(len(p.text) <= 300 for p in parts)
    assert all(p.text.endswith(".") for p in parts)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Сколько стоит моделирование бороды?", "Борода и бритьё"),
        ("можно ли отменить запись", "Отмена и перенос"),
        ("стрижете детей?", "Дети"),
        ("во сколько открываетесь в субботу", "Часы работы"),
        ("опоздал на 20 минут", "Опоздания"),
        ("где вы находитесь", "Адрес"),
        ("чем мыть бороду", "Уход за бородой дома"),
    ],
)
def test_demo_questions_find_the_right_section(store, question, expected):
    titles = [f.chunk.title for f in store.search(question, limit=3)]
    assert any(expected in t for t in titles), titles


def test_off_topic_question_finds_nothing(store):
    assert store.search("какой сегодня курс доллара") == []


def test_replace_document_keeps_single_version(store):
    before = len(store.documents())
    store.replace_document("price.md", chunk([Section("Прайс", "Стрижка теперь 1700 ₽")]))
    assert len(store.documents()) == before
    assert "1700" in store.search("стрижка цена")[0].chunk.text
