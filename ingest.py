"""Индексация главы 2: нарезка на чанки -> эмбеддинги -> ChromaDB.

Запуск:  python ingest.py
Повторный запуск пересоздаёт базу с нуля (нужно после правок data/glava2.txt).
"""
import re
import shutil
import sys

import chromadb

import config
from embed import get_embedder

PARAGRAPH_RE = re.compile(r"^2\.([123])\.\s")  # заголовки параграфов 2.1 / 2.2 / 2.3
SUBSECTION_RE = re.compile(r"^(\d)\.\s+(.{3,120})$")  # «1. Введение в проблему: ...»
NAMED_SUB_RE = re.compile(
    r"^(Протокол .{3,100}|Шаблон системного промпта .{3,100}|Модифицированный алгоритм .{3,100}|"
    r"Математическая модель .{3,100}|Пайплайн .{3,100}|Контур Human-in-the-Loop|"
    r"Вопросы для академической дискуссии.*|Практические задания для преподавателей.*|"
    r"Список рекомендуемых первоисточников|Спецификация серверного стека.*)$"
)


def split_long(par: str, limit: int) -> list[str]:
    """Режет слишком длинный абзац по предложениям."""
    words = par.split()
    if len(words) <= limit:
        return [par]
    sentences = re.split(r"(?<=[.!?;:])\s+", par)
    parts, cur = [], []
    for s in sentences:
        if cur and len(" ".join(cur + [s]).split()) > limit:
            parts.append(" ".join(cur))
            cur = []
        cur.append(s)
    if cur:
        parts.append(" ".join(cur))
    return parts


def parse_blocks(text: str) -> list[dict]:
    """Разбивает главу на блоки: {section, title, paragraphs[]}."""
    blocks, section, title = [], "2", "Глава 2"
    cur = {"section": section, "title": title, "paragraphs": []}

    def flush():
        nonlocal cur
        if any(p.strip() for p in cur["paragraphs"]):
            blocks.append(cur)

    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        m = PARAGRAPH_RE.match(line)
        if m:
            flush()
            section = f"2.{m.group(1)}"
            title = line
            cur = {"section": section, "title": title, "paragraphs": []}
            continue
        if line.startswith("ГЛАВА 2"):
            continue
        sm = SUBSECTION_RE.match(line)
        # «1.  Инициация запроса...» внутри списков — это не подраздел: у подраздела нет точки в конце предложения
        if sm and not line.endswith(".") and len(line.split()) <= 18:
            flush()
            title = f"п. {section}: {sm.group(2)}"
            cur = {"section": section, "title": title, "paragraphs": []}
            continue
        if NAMED_SUB_RE.match(line) and len(line.split()) <= 18:
            flush()
            title = f"п. {section}: {line}"
            cur = {"section": section, "title": title, "paragraphs": []}
            continue
        cur["paragraphs"].append(line)
    flush()
    return blocks


def chunk_block(block: dict, size: int, overlap: int) -> list[str]:
    """Собирает абзацы блока в чанки по ~size слов с перекрытием overlap слов."""
    pieces = []
    for p in block["paragraphs"]:
        pieces.extend(split_long(p, size))
    chunks, cur_words = [], []
    for piece in pieces:
        pw = piece.split()
        if cur_words and len(cur_words) + len(pw) > size:
            chunks.append(" ".join(cur_words))
            cur_words = cur_words[-overlap:] if overlap else []
        cur_words.extend(pw if not cur_words else ["\n"] + pw)
    if cur_words:
        tail = " ".join(cur_words)
        # не создаём чанк, который целиком состоит из перекрытия предыдущего
        if not chunks or len(tail.split()) > overlap + 5:
            chunks.append(tail)
    return [c.replace(" \n ", "\n").strip() for c in chunks if c.strip()]


def build_chunks() -> list[dict]:
    text = config.CHAPTER_FILE.read_text(encoding="utf-8")
    out = []
    for block in parse_blocks(text):
        for i, body in enumerate(chunk_block(block, config.CHUNK_WORDS, config.OVERLAP_WORDS)):
            out.append(
                {
                    "id": f"c{len(out) + 1:03d}",
                    "section": block["section"],
                    "title": block["title"],
                    "text": body,
                    "part": i + 1,
                }
            )
    return out


def main() -> int:
    if not config.CHAPTER_FILE.exists():
        print(f"Нет файла {config.CHAPTER_FILE}")
        return 1
    chunks = build_chunks()
    print(f"Нарезано чанков: {len(chunks)}")
    by_sec = {}
    for c in chunks:
        by_sec[c["section"]] = by_sec.get(c["section"], 0) + 1
    print("По параграфам:", ", ".join(f"{k}: {v}" for k, v in sorted(by_sec.items())))

    print(f"Загружаю модель эмбеддингов ({config.EMBED_BACKEND}: {config.EMBED_MODEL}). "
          "При первом запуске скачивание может занять несколько минут...")
    embedder = get_embedder()
    # В текст для эмбеддинга добавляем заголовок — так поиск лучше «понимает», о чём фрагмент
    docs_for_embed = [f"{c['title']}\n{c['text']}" for c in chunks]
    vectors = embedder.embed(docs_for_embed)

    if config.DB_DIR.exists():
        shutil.rmtree(config.DB_DIR)
    client = chromadb.PersistentClient(path=str(config.DB_DIR))
    col = client.create_collection(config.COLLECTION, metadata={"hnsw:space": "cosine"})
    col.add(
        ids=[c["id"] for c in chunks],
        embeddings=vectors,
        documents=[c["text"] for c in chunks],
        metadatas=[{"section": c["section"], "title": c["title"], "part": c["part"]} for c in chunks],
    )
    print(f"Готово: {col.count()} чанков записано в {config.DB_DIR}")

    # Задания-опыты: ищутся по теме, чтобы тьютор предлагал подходящий опыт
    import moves

    tasks = moves.load_tasks()
    t_vectors = embedder.embed([f"{t['title']}\n{t['topics']}\n{t['predict']}" for t in tasks])
    tcol = client.create_collection(config.TASKS_COLLECTION, metadata={"hnsw:space": "cosine"})
    tcol.add(
        ids=[t["id"] for t in tasks],
        embeddings=t_vectors,
        documents=[t["title"] for t in tasks],
        metadatas=[{"section": t["section"]} for t in tasks],
    )
    print(f"Заданий-опытов записано: {tcol.count()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
