"""Проверка связи с GigaChat: берёт токен и задаёт один крошечный вопрос.

Запуск:  python check_gigachat.py
"""
import asyncio
import sys

import config
from gigachat_client import GigaChatError, client


async def main() -> int:
    print(f"Модель: {config.GIGACHAT_MODEL}, scope: {config.GIGACHAT_SCOPE}")
    try:
        res = await client.chat([{"role": "user", "content": "Ответь одним словом: работает?"}], 0.1, 20)
    except GigaChatError as e:
        print("ОШИБКА:", e.user_message)
        return 1
    print("Ответ модели:", res["text"].strip())
    print("Использовано токенов:", res.get("usage", {}))
    print("Всё работает.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
