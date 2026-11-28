"""BM25 с русским стеммингом: «бороды», «бородой», «борода» находят друг друга."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

import snowballstemmer

_stemmer = snowballstemmer.stemmer("russian")
_WORD = re.compile(r"[0-9a-zа-яё]+", re.IGNORECASE)
STOPWORDS = frozenset(
    [
        "и",
        "в",
        "во",
        "не",
        "что",
        "он",
        "на",
        "я",
        "с",
        "со",
        "как",
        "а",
        "то",
        "все",
        "она",
        "так",
        "его",
        "но",
        "да",
        "ты",
        "к",
        "у",
        "же",
        "вы",
        "за",
        "бы",
        "по",
        "только",
        "ее",
        "мне",
        "было",
        "вот",
        "от",
        "меня",
        "еще",
        "нет",
        "о",
        "из",
        "ему",
        "теперь",
        "когда",
        "даже",
        "ну",
        "вдруг",
        "ли",
        "если",
        "уже",
        "или",
        "ни",
        "быть",
        "был",
        "него",
        "до",
        "вас",
        "нибудь",
        "опять",
        "уж",
        "вам",
        "ведь",
        "там",
        "потом",
        "себя",
        "ничего",
        "ей",
        "может",
        "они",
        "тут",
        "где",
        "есть",
        "надо",
        "ней",
        "для",
        "мы",
        "тебя",
        "их",
        "чем",
        "была",
        "сам",
        "чтоб",
        "без",
        "будто",
        "чего",
        "раз",
        "тоже",
        "себе",
        "под",
        "будет",
        "ж",
        "тогда",
        "кто",
        "этот",
        "того",
        "потому",
        "этого",
        "какой",
        "совсем",
        "ним",
        "здесь",
        "этом",
        "один",
        "почти",
        "мой",
        "тем",
        "чтобы",
        "нее",
        "сейчас",
        "были",
        "куда",
        "зачем",
        "всех",
        "никогда",
        "можно",
        "при",
        "наконец",
        "два",
        "об",
        "другой",
        "хоть",
        "после",
        "над",
        "больше",
        "тот",
        "через",
        "эти",
        "нас",
        "про",
        "всего",
        "них",
        "какая",
        "много",
        "разве",
        "три",
        "эту",
        "моя",
        "впрочем",
        "хорошо",
        "свою",
        "этой",
        "перед",
        "иногда",
        "лучше",
        "чуть",
        "том",
        "нельзя",
        "такой",
        "им",
        "более",
        "всегда",
        "конечно",
        "всю",
        "между",
        "это",
        "мне",
        "вы",
        "ли",
        "минут",
        "мин",
        "руб",
        "час",
        "часа",
        "делаете",
        "делает",
        "делать",
        "хочу",
        "хотел",
        "хотела",
        "нужно",
        "подскажите",
        "скажите",
        "расскажите",
        "пожалуйста",
        "здравствуйте",
        "добрый",
        "день",
        "вечер",
        "утро",
        "спасибо",
    ]
)

# Бытовые формулировки клиента -> слова, которыми это обычно названо в документах компании
EXPANSIONS: dict[frozenset[str], str] = {
    frozenset({"сколько", "стоит", "стоимость", "цена", "цены", "почем", "прайс"}): "цены прайс",
    frozenset({"работаете", "открываетесь", "открыты", "график", "режим", "закрываетесь"}): "часы работы",
    frozenset({"где", "адрес", "находитесь", "добраться", "доехать"}): "адрес как добраться",
    frozenset({"оплатить", "оплата", "картой", "наличными", "сбп"}): "оплата",
    frozenset({"припарковаться", "парковаться", "парковка", "машину", "автомобиль"}): "парковка",
}


def tokens(text: str) -> list[str]:
    words = [w.lower().replace("ё", "е") for w in _WORD.findall(text)]
    return _stemmer.stemWords([w for w in words if w not in STOPWORDS and len(w) > 1 and not w.isdigit()])


# Слова-намерения: говорят, ЧТО хотят узнать, но не О ЧЁМ. Вопрос только из них — уточнение к прошлому.
INTENT_STEMS = frozenset(
    tokens("сколько стоит стоимость цена цены почем прайс где адрес находитесь работаете открываетесь график режим")
)


def meaningful(query: str) -> set[str]:
    """Смысловые основы вопроса без слов-намерений («сколько стоит», «где»)."""
    return set(tokens(query)) - INTENT_STEMS


def expand(query: str) -> str:
    words = {w.lower() for w in _WORD.findall(query)}
    return " ".join([query, *(extra for keys, extra in EXPANSIONS.items() if words & keys)])


@dataclass(frozen=True)
class Hit:
    index: int
    score: float
    # Доля смысловых слов вопроса, найденных во фрагменте. Не зависит от размера базы, в отличие от score.
    coverage: float


class Bm25:
    def __init__(self, documents: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(d)) for d in documents]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        df: Counter[str] = Counter()
        for doc in self.docs:
            df.update(doc.keys())
        n = len(self.docs)
        self.idf = {term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()}

    def _related(self, term: str) -> set[str]:
        """Сама основа и родственные по префиксу: «опозда» ~ «опоздан», «стриж» ~ «стрижк»."""
        if len(term) < 4:
            return {term}
        return {term} | {k for k in self.idf if len(k) >= 4 and (k.startswith(term) or term.startswith(k))}

    def search(self, query: str, limit: int = 4) -> list[Hit]:
        weights: dict[str, float] = {}
        for term in set(tokens(expand(query))):
            for related in self._related(term):
                weights[related] = max(weights.get(related, 0.0), 1.0 if related == term else 0.7)
        required = [self._related(t) for t in meaningful(query)]
        hits = []
        for i, doc in enumerate(self.docs):
            score = 0.0
            for term in weights.keys() & doc.keys():
                tf = doc[term]
                norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / (self.avg or 1))
                score += weights[term] * self.idf[term] * tf * (self.k1 + 1) / (tf + norm)
            if score > 0:
                covered = sum(1 for rel in required if rel & doc.keys())
                hits.append(Hit(i, score, covered / len(required) if required else 1.0))
        return sorted(hits, key=lambda h: h.score, reverse=True)[:limit]
