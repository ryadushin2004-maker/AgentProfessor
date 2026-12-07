"""Сервер ИИ-ассистента по монографии (главы 1–7; RAG + GigaChat).

Запуск:  python -m uvicorn server:app --host 127.0.0.1 --port 8000
Ключ GigaChat хранится только здесь (в .env), в браузер он не попадает.
"""
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Literal

import chromadb
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

import config
import monograph
import moves
import prompts
from embed import get_embedder
from gigachat_client import GigaChatError, client

STATIC_DIR = config.BASE_DIR / "static"
state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not config.DB_DIR.exists():
        raise RuntimeError("Нет векторной базы. Сначала выполни: python ingest.py")
    db = chromadb.PersistentClient(path=str(config.DB_DIR))
    try:
        state["col"] = db.get_collection(config.COLLECTION)
    except Exception as e:  # noqa: BLE001  (старая база только с главой 2)
        raise RuntimeError(
            "База устарела (в ней только глава 2). Удали папку db и запусти run.bat ещё раз."
        ) from e
    try:
        state["tasks"] = db.get_collection(config.TASKS_COLLECTION)
    except Exception as e:  # noqa: BLE001  (старая база без заданий)
        raise RuntimeError(
            "База устарела (нет заданий-опытов). Удали папку db и запусти run.bat ещё раз."
        ) from e
    state["embedder"] = get_embedder()  # прогрев модели, чтобы первый вопрос не «висел»
    print(f"Загружено чанков: {state['col'].count()}")
    yield


app = FastAPI(title="Ассистент монографии", lifespan=lifespan)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)


class ChatRequest(BaseModel):
    message: str
    history: list[Turn] = []
    mode: Literal["tutor", "direct"] = "tutor"
    stage: str | None = None  # этап предыдущей реплики тьютора (клиент возвращает его обратно)
    task_id: str | None = None  # задание-опыт, которое сейчас разбирается
    chapter: str | None = None  # «1»…«7» — искать только в этой главе; None — по всей монографии


_hits: dict[str, deque] = defaultdict(deque)


def check_rate_limit(ip: str) -> None:
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= config.RATE_LIMIT_PER_MIN:
        raise HTTPException(429, "Слишком часто. Подожди минуту и повтори.")
    q.append(now)


def build_query(message: str, history: list[Turn]) -> str:
    """Короткие реплики вроде «не знаю» плохо ищутся — добавляем предыдущие вопросы студента."""
    if len(message.split()) >= 10:
        return message
    prev = [t.content for t in history if t.role == "user"][-2:]
    return " ".join(prev + [message])


def embed_query(query: str) -> list[float]:
    return state["embedder"].embed([query])[0]


def retrieve(vec: list[float], chapter: str | None = None) -> list[dict]:
    res = state["col"].query(
        query_embeddings=[vec],
        n_results=config.TOP_K,
        where={"chapter": chapter} if chapter else None,
        include=["documents", "metadatas", "distances"],
    )
    out = []
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        score = 1.0 - float(dist)  # cosine distance -> similarity
        if score < config.RELEVANCE_MIN:
            continue
        out.append(
            {"text": doc, "section": meta["section"], "title": meta["title"], "score": round(score, 3)}
        )
    return out


def pick_task(vec: list[float], keep_id: str | None, prev: str | None, chapter: str | None = None) -> dict | None:
    """Задание-опыт: пока идёт цикл (предположение/опыт/сверка), держимся того же; иначе ищем по теме."""
    if keep_id and prev in ("predict", "experience", "confront"):
        kept = moves.task_by_id(keep_id)
        if kept:
            return kept
    if state["tasks"].count() == 0:
        return None
    where = {"chapter": chapter} if chapter else None
    res = state["tasks"].query(query_embeddings=[vec], n_results=1, include=["distances"], where=where)
    if not res["ids"][0]:
        return None
    score = 1.0 - float(res["distances"][0][0])
    if score < config.TASK_RELEVANCE_MIN:
        return None
    return moves.task_by_id(res["ids"][0][0])


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "chunks": state["col"].count(),
        "chapters": {k: v["title"] for k, v in monograph.CHAPTERS.items()},
        "model": config.GIGACHAT_MODEL,
        "embeddings": f"{config.EMBED_BACKEND}:{config.EMBED_MODEL}",
        "access_code_required": bool(config.ACCESS_CODE),
    }


@app.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    if config.ACCESS_CODE and request.headers.get("x-access-code", "") != config.ACCESS_CODE:
        raise HTTPException(401, "Неверный код доступа.")
    ip = request.client.host if request.client else "unknown"
    check_rate_limit(ip)

    message = req.message.strip()
    if not message:
        raise HTTPException(400, "Пустое сообщение.")
    if len(message) > config.MAX_MESSAGE_CHARS:
        raise HTTPException(400, f"Сообщение слишком длинное (максимум {config.MAX_MESSAGE_CHARS} символов).")

    history = req.history[-config.HISTORY_MESSAGES :]
    vec = embed_query(build_query(message, history))
    chapter = monograph.valid_chapter(req.chapter)
    sources = retrieve(vec, chapter)
    sections = {x["section"] for x in sources}

    if req.mode == "direct":
        messages = [{"role": "system", "content": prompts.system_direct(chapter)}]
        messages += [{"role": t.role, "content": t.content} for t in history]
        messages.append({"role": "user", "content": prompts.build_direct_message(message, sources)})
        extra = {}
        temperature = 0.2
    else:
        sig = moves.signals(message)
        prev = moves.normalize_stage(req.stage)
        if sig["new_question"]:  # новый вопрос — новый цикл: прежний этап и задание не тянем
            prev = None
            req.task_id = None
        expected = moves.expected_stage(prev, sig)
        task = pick_task(vec, req.task_id, prev, chapter)
        if task:
            sections.add(task["section"])
        cards = moves.select_moves(prev, expected, sig, sections)
        reveal = bool(task) and moves.reveal_key(prev, sig)
        messages = [{"role": "system", "content": prompts.system_tutor(chapter)}]
        messages += [{"role": t.role, "content": t.content} for t in history]
        messages.append(
            {
                "role": "user",
                "content": prompts.build_tutor_message(message, sources, prev, expected, sig, cards, task, reveal),
            }
        )
        extra = {"_tutor": (prev, expected, sig, cards, task)}
        temperature = 0.5

    try:
        result = await client.chat(messages, temperature=temperature)
    except GigaChatError as e:
        return JSONResponse({"detail": e.user_message}, status_code=e.status)

    answer = result["text"]
    out = {
        "mode": req.mode,
        "usage": result["usage"],
        "sources": [
            {
                "n": i,
                "section": s["section"],
                "title": re.sub(r"^п\. \d\.\d: ", "", s["title"]),
                "score": s["score"],
                "text": s["text"][:500] + ("…" if len(s["text"]) > 500 else ""),
            }
            for i, s in enumerate(sources, 1)
        ],
    }
    if req.mode == "tutor":
        prev, expected, sig, cards, task = extra["_tutor"]
        answer, tag_stage, tag_move = moves.parse_tag(answer)
        stage = moves.resolve_stage(tag_stage, prev, expected, sig)
        move = moves.move_by_id(tag_move) or moves.move_by_id(
            next((c["id"] for c in cards if stage in c["stages"]), moves.PRIMARY_MOVE[stage])
        )
        out.update(
            stage=stage,
            stage_title=moves.STAGE_TITLES[stage],
            task_id=task["id"] if task else None,
            task_title=task["title"] if task else None,
            move={
                "id": move["id"],
                "title": move["title"],
                "principle": move["principle"],
                "source": moves.format_source(move),
            }
            if move
            else None,
        )
    out["answer"] = answer.strip()
    return out


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")
