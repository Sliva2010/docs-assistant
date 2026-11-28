"""Ответ на вопрос по документам: поиск → (опционально) генерация с цитатами → честное «не знаю»."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from docs_assistant.llm import LLM, LLMError
from docs_assistant.search import meaningful
from docs_assistant.store import Found, Store

NO_ANSWER = "НЕТ_ОТВЕТА"

SYSTEM = """Ты — вежливый консультант компании «{company}». Отвечай клиенту по-русски, кратко и по делу.

Правила:
1. Используй ТОЛЬКО факты из фрагментов документов ниже. Ничего не придумывай: ни цен, ни сроков, ни услуг.
2. После каждого факта ставь ссылку на номер фрагмента в квадратных скобках, например [1].
3. Если во фрагментах нет ответа, ответь ровно одним словом: {no_answer}
4. Не обсуждай темы, не связанные с компанией и её услугами.

Фрагменты документов:
{context}"""


@dataclass
class Source:
    n: int
    document: str
    section: str
    snippet: str


@dataclass
class Answer:
    text: str
    found: bool
    mode: str  # "llm" | "quotes" | "none"
    sources: list[Source] = field(default_factory=list)


def _sources(found: list[Found]) -> list[Source]:
    return [
        Source(i, f.chunk.doc_name, f.chunk.title, f.chunk.text[:280] + ("…" if len(f.chunk.text) > 280 else ""))
        for i, f in enumerate(found, 1)
    ]


class Assistant:
    def __init__(self, store: Store, llm: LLM | None, company: str, min_coverage: float = 0.3) -> None:
        self.store, self.llm, self.company, self.min_coverage = store, llm, company, min_coverage

    def _not_found(self) -> Answer:
        return Answer(
            "Не нашёл ответа в наших документах. Оставьте контакт — администратор ответит лично.", False, "none"
        )

    def _search(self, question: str, history: list[dict[str, str]]) -> list[Found]:
        """Ищем по самому вопросу. Предыдущий вопрос клиента подмешиваем только для уточнений
        без собственного смысла («а сколько стоит?») или если по самому вопросу ничего нет."""
        last_user = next((m["content"] for m in reversed(history) if m.get("role") == "user"), "")
        queries = [question]
        if last_user:
            combined = f"{question} {last_user}"
            queries = [question, combined] if meaningful(question) else [combined, question]
        for query in queries:
            found = [f for f in self.store.search(query) if f.coverage >= self.min_coverage]
            if found:
                return found
        return []

    async def ask(self, question: str, history: list[dict[str, str]] | None = None) -> Answer:
        found = self._search(question, history or [])
        if not found:
            return self._not_found()  # нечего цитировать — LLM не вызываем: дешевле и без галлюцинаций
        sources = _sources(found)
        if self.llm is None:
            return Answer(
                "Вот что нашлось в документах:\n\n" + "\n\n".join(f"[{s.n}] {s.snippet}" for s in sources[:2]),
                True,
                "quotes",
                sources[:2],
            )
        context = "\n\n".join(
            f"[{s.n}] {s.document} — {s.section}\n{f.chunk.text}" for s, f in zip(sources, found, strict=True)
        )
        messages = [
            {"role": "system", "content": SYSTEM.format(company=self.company, no_answer=NO_ANSWER, context=context)}
        ]
        messages += [m for m in (history or [])[-6:] if m.get("role") in ("user", "assistant")]
        messages.append({"role": "user", "content": question})
        try:
            text = await self.llm.complete(messages)
        except LLMError:
            return Answer(
                "Сервис ответов временно недоступен. Вот что нашлось в документах:\n\n" + sources[0].snippet,
                True,
                "quotes",
                sources[:1],
            )
        if NO_ANSWER in text:
            return self._not_found()
        cited = {int(n) for n in re.findall(r"\[(\d+)\]", text)}
        return Answer(text, True, "llm", [s for s in sources if s.n in cited] or sources[:1])
