"""Минимальный клиент GigaChat API (OAuth + chat/completions) без сторонних SDK."""
import asyncio
import base64
import time
import uuid

import httpx

import config


class GigaChatError(Exception):
    """Ошибка с понятным для пользователя текстом."""

    def __init__(self, user_message: str, status: int = 502):
        super().__init__(user_message)
        self.user_message = user_message
        self.status = status


def _verify_param():
    if config.GIGACHAT_CA_FILE.exists():
        return str(config.GIGACHAT_CA_FILE)
    if not config.GIGACHAT_VERIFY_SSL:
        return False
    return True  # системные сертификаты; для Сбера почти наверняка нужен setup_cert.py


class GigaChatClient:
    def __init__(self):
        self._token = None
        self._exp = 0.0
        self._lock = asyncio.Semaphore(1)  # тариф: генерация в один поток
        self._token_lock = asyncio.Lock()

    def _basic_key(self) -> str:
        if config.GIGACHAT_AUTH_KEY:
            return config.GIGACHAT_AUTH_KEY
        if config.GIGACHAT_CLIENT_ID and config.GIGACHAT_CLIENT_SECRET:
            raw = f"{config.GIGACHAT_CLIENT_ID}:{config.GIGACHAT_CLIENT_SECRET}".encode()
            return base64.b64encode(raw).decode()
        raise GigaChatError(
            "Не задан ключ GigaChat. Впиши GIGACHAT_AUTH_KEY в файл .env и перезапусти сервер.", 500
        )

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(verify=_verify_param(), timeout=httpx.Timeout(60.0, connect=15.0))

    async def _get_token(self, force: bool = False) -> str:
        async with self._token_lock:
            if not force and self._token and time.time() < self._exp - 60:
                return self._token
            headers = {
                "Authorization": f"Basic {self._basic_key()}",
                "RqUID": str(uuid.uuid4()),
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            }
            try:
                async with self._http() as http:
                    r = await http.post(
                        config.GIGACHAT_OAUTH_URL, headers=headers, data={"scope": config.GIGACHAT_SCOPE}
                    )
            except httpx.HTTPError as e:
                raise GigaChatError(_net_hint(e), 502)
            if r.status_code in (400, 401, 403):
                raise GigaChatError(
                    "GigaChat отклонил ключ (проверь GIGACHAT_AUTH_KEY и scope в .env).", 502
                )
            if r.status_code != 200:
                raise GigaChatError(f"Не удалось получить токен GigaChat (код {r.status_code}).", 502)
            data = r.json()
            self._token = data["access_token"]
            exp = float(data.get("expires_at", 0))
            if exp > 1e11:  # миллисекунды -> секунды
                exp /= 1000.0
            self._exp = exp if exp else time.time() + 25 * 60
            return self._token

    async def chat(self, messages: list[dict], temperature: float = 0.4, max_tokens: int | None = None) -> dict:
        payload = {
            "model": config.GIGACHAT_MODEL,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens or config.MAX_ANSWER_TOKENS,
            "stream": False,
        }
        async with self._lock:
            refreshed = False
            for attempt in range(3):
                token = await self._get_token(force=refreshed)
                headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
                last_net_error = None
                for base in config.GIGACHAT_BASE_URLS:
                    try:
                        async with self._http() as http:
                            r = await http.post(f"{base}/chat/completions", headers=headers, json=payload)
                    except httpx.HTTPError as e:  # адрес недоступен -> пробуем следующий
                        last_net_error = e
                        continue
                    break
                else:
                    raise GigaChatError(_net_hint(last_net_error), 502)

                if r.status_code == 200:
                    data = r.json()
                    return {
                        "text": data["choices"][0]["message"]["content"],
                        "usage": data.get("usage", {}),
                    }
                if r.status_code == 401 and not refreshed:
                    refreshed = True
                    continue
                if r.status_code == 429 and attempt < 2:
                    await asyncio.sleep(2 + attempt * 2)
                    continue
                raise GigaChatError(_status_hint(r.status_code), 502)
        raise GigaChatError("GigaChat не ответил. Попробуй ещё раз.", 502)


def _status_hint(code: int) -> str:
    return {
        401: "GigaChat не принял токен. Перезапусти сервер и проверь ключ.",
        402: "В GigaChat закончились токены или не оплачен пакет. Проверь баланс в кабинете Сбера.",
        403: "Нет доступа к выбранной модели GigaChat. Смени GIGACHAT_MODEL в .env (например, GigaChat-2).",
        404: "Модель не найдена. Проверь GIGACHAT_MODEL в .env.",
        413: "Запрос слишком длинный. Начни новую тему.",
        429: "GigaChat занят (лимит запросов). Подожди несколько секунд и повтори.",
    }.get(code, f"GigaChat вернул ошибку {code}. Попробуй позже.")


def _net_hint(e: Exception | None) -> str:
    text = str(e) if e else ""
    if "CERTIFICATE" in text.upper() or "SSL" in text.upper():
        return (
            "Не прошла проверка сертификата Сбера. Запусти python setup_cert.py "
            "(скачает корневой сертификат Минцифры) и перезапусти сервер."
        )
    return "Нет связи с GigaChat. Проверь интернет и перезапусти сервер."


client = GigaChatClient()
