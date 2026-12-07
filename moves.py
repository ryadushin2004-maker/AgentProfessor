"""Цикл диалога тьютора и библиотека педагогических ходов (из книг по конструктивизму).

Этапы: диагностика -> предположение -> опыт -> сверка -> рефлексия.
Ходы лежат в data/moves.json, задания-опыты по главе 2 в data/tasks.json.
"""
import json
import re
from functools import lru_cache

import config

STAGES = ["diagnose", "predict", "experience", "confront", "reflect"]
STAGE_TITLES = {
    "diagnose": "Диагностика",
    "predict": "Предположение",
    "experience": "Опыт",
    "confront": "Сверка",
    "reflect": "Рефлексия",
}
NEXT_STAGE = {
    None: "diagnose",
    "diagnose": "predict",
    "predict": "experience",
    "experience": "confront",
    "confront": "reflect",
    "reflect": "diagnose",
}
_ALIASES = {v.lower(): k for k, v in STAGE_TITLES.items()}
_ALIASES.update({k: k for k in STAGES})

# Основной ход каждого этапа (показывается в интерфейсе, если модель не назвала свой)
PRIMARY_MOVE = {
    "diagnose": "prior-knowledge",
    "predict": "predict",
    "experience": "do-it",
    "confront": "perturbation",
    "reflect": "awareness",
}

STUCK_RE = re.compile(
    r"(не знаю|не понимаю|не уверен|затрудняюсь|без понятия|не могу|не получается|запутал|подскаж|помоги)",
    re.IGNORECASE,
)
ASKS_FOR_ANSWER_RE = re.compile(
    r"(покажи|дай|скажи|напиши)( мне)?( сразу| прямо)? (ответ|решение)|скажи прямо|объясни полностью|"
    r"сдаюсь|просто (ответь|объясни)|ответь прямо|объясни сам",
    re.IGNORECASE,
)
NEW_Q_START_RE = re.compile(
    r"(?<![\w-])(что|как|какие|какой|какая|какое|каких|зачем|почему|чем|где|когда|сколько|кто|откуда|куда|"
    r"расскажи|объясни|поясни)(?![\w-])",
    re.IGNORECASE,
)


def is_new_question(message: str) -> bool:
    """Студент задаёт новый вопрос (а не отвечает тьютору): вопросительное слово в начале и достаточно длинная реплика."""
    words = message.split()
    if len(words) < 4:
        return False
    head = " ".join(words[:4])
    return bool(NEW_Q_START_RE.search(head)) and ("?" in message or NEW_Q_START_RE.match(words[0]) is not None)


@lru_cache(maxsize=1)
def load_moves() -> list[dict]:
    return json.loads((config.BASE_DIR / "data" / "moves.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_tasks() -> list[dict]:
    return json.loads((config.BASE_DIR / "data" / "tasks.json").read_text(encoding="utf-8"))


def move_by_id(move_id: str | None) -> dict | None:
    return next((m for m in load_moves() if m["id"] == move_id), None)


def task_by_id(task_id: str | None) -> dict | None:
    return next((t for t in load_tasks() if t["id"] == task_id), None)


def format_source(move: dict) -> str:
    parts = []
    for s in move["sources"]:
        parts.append(f'{s["author"]}, «{s["work"]}», {s["where"]}')
    return "; ".join(parts)


def signals(message: str) -> dict:
    return {
        "wants_answer": bool(ASKS_FOR_ANSWER_RE.search(message)),
        "stuck": bool(STUCK_RE.search(message)),
        "new_question": is_new_question(message) and not ASKS_FOR_ANSWER_RE.search(message),
    }


def normalize_stage(value: str | None) -> str | None:
    if not value:
        return None
    return _ALIASES.get(value.strip().lower())


def expected_stage(prev: str | None, sig: dict) -> str:
    """Какой этап ожидается в этой реплике, если студент справился."""
    if sig["wants_answer"]:
        return "confront"  # показ + перенос
    if sig.get("new_question") and not sig["stuck"]:
        return "diagnose"  # новый вопрос: цикл начинается заново
    if sig["stuck"] and prev in ("predict", "experience", "confront"):
        return prev  # остаёмся и даём помощь порцией
    return NEXT_STAGE[prev]


def select_moves(prev: str | None, expected: str, sig: dict, sections: set[str], limit: int = 5) -> list[dict]:
    """Выбирает до `limit` карточек: приоритет ожидаемому этапу, затем помощь и тематические ходы."""
    chosen: list[dict] = []

    def add(card):
        if card and card not in chosen:
            chosen.append(card)

    cards = load_moves()

    def triggered(c) -> bool:  # ходы с триггером («застрял», «просит ответ») включаются только по сигналу
        return not c.get("trigger") or bool(sig.get(c["trigger"]))

    if sig["wants_answer"]:  # 1) сигнал студента важнее этапа
        add(move_by_id("model-then-transfer"))
    if sig["stuck"]:
        add(move_by_id("scaffold"))
    for c in cards:  # 2) ходы ожидаемого этапа (без тематических)
        if expected in c["stages"] and not c.get("sections") and triggered(c):
            add(c)
    for c in cards:  # 3) тематические ходы (роли, легитимация, привычка), если тема совпала
        if c.get("sections") and set(c["sections"]) & sections and (expected in c["stages"] or prev in c["stages"]):
            add(c)
    if prev and prev != expected:  # 4) ходы предыдущего этапа: вдруг студент не закончил его
        for c in cards:
            if prev in c["stages"] and not c.get("sections") and triggered(c):
                add(c)
    return chosen[:limit]


def reveal_key(prev: str | None, sig: dict) -> bool:
    """Ключ проверки раскрываем модели только на сверке или по прямой просьбе студента."""
    if sig["wants_answer"]:
        return True
    return prev in ("experience", "confront") and not sig["stuck"]


_TAG_RE = re.compile(
    r"\[{1,2}\s*(?:этап|stage|diagnose|predict|experience|confront|reflect|диагностика|предположение|опыт|сверка|рефлексия)\s*:[^\]]*\]{0,2}",
    re.IGNORECASE,
)
_DANGLING_RE = re.compile(r"\[{1,2}[^\]\n]*$")


def parse_tag(text: str) -> tuple[str, str | None, str | None]:
    """Вынимает служебную метку [[этап: X; ход: Y]] из ответа модели. Возвращает (чистый текст, этап, ход)."""
    stage = move = None
    for m in _TAG_RE.finditer(text):
        inner = m.group(0)
        s = re.search(r"(?:этап|stage)\s*:\s*([A-Za-zА-Яа-яёЁ]+)", inner, re.IGNORECASE) or re.search(
            r"\[{1,2}\s*([A-Za-zА-Яа-яёЁ]+)\s*:", inner
        )
        h = re.search(r"ход\s*:\s*([A-Za-z\-]+)", inner, re.IGNORECASE)
        stage = stage or (normalize_stage(s.group(1)) if s else None)
        move = move or (h.group(1).strip().lower() if h else None)
    clean = _TAG_RE.sub("", text)
    clean = _DANGLING_RE.sub("", clean).rstrip()
    if move and not move_by_id(move):
        move = None
    return clean, stage, move


def resolve_stage(tag_stage: str | None, prev: str | None, expected: str, sig: dict) -> str:
    """Этап реплики: то, что назвала модель; иначе то, что ожидали."""
    if tag_stage:
        return tag_stage
    return expected
