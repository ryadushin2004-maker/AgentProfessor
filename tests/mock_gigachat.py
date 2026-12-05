"""Имитация GigaChat для проверки без настоящего ключа.

Запуск:  python -m uvicorn tests.mock_gigachat:app --port 9001
Отвечает эхом: показывает, какие сообщения получила бы модель.
"""
import time

from fastapi import FastAPI, Header, HTTPException, Request

app = FastAPI()
LAST = {}


@app.post("/oauth")
async def oauth(request: Request, authorization: str = Header(default=""), rquid: str = Header(default="")):
    if not authorization.startswith("Basic ") or not rquid:
        raise HTTPException(400, "bad auth request")
    body = (await request.body()).decode()
    if "scope=GIGACHAT_API_PERS" not in body:
        raise HTTPException(400, "no scope")
    return {"access_token": "mock-token", "expires_at": int((time.time() + 1800) * 1000)}


@app.post("/v1/chat/completions")
async def chat(request: Request, authorization: str = Header(default="")):
    if authorization != "Bearer mock-token":
        raise HTTPException(401, "bad token")
    data = await request.json()
    LAST["payload"] = data
    msgs = data["messages"]
    text = f"MOCK[{len(msgs)} msgs] " + msgs[-1]["content"]
    if "ТЕСТМЕТКА" in msgs[-1]["content"]:  # имитируем, что модель поставила служебную метку
        text += "\n[[этап: experience; ход: decenter]]"
    return {
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
    }


@app.get("/last")
async def last():
    return LAST.get("payload", {})
