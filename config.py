"""Настройки агента. Всё меняется через файл .env (см. .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def env_int(name: str, default: int) -> int:
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


def env_float(name: str, default: float) -> float:
    try:
        return float(env(name, str(default)))
    except ValueError:
        return default


# --- Данные и векторная база -------------------------------------------------
CORPUS_FILE = BASE_DIR / "data" / "monografiya.txt"  # вся монография, глава 1–7 (tools/prepare_monograph.py)
DB_DIR = Path(env("DB_DIR", str(BASE_DIR / "db")))
COLLECTION = "monografiya"
TASKS_COLLECTION = "tasks"  # задания-опыты (data/tasks.json), ищутся по теме вопроса

# --- Нарезка (как в п. 2.3 монографии: окно ~512 токенов, перекрытие ~64) ----
# Токены приближённо считаем словами: 512 токенов ~ 280 слов, 64 токена ~ 40 слов.
CHUNK_WORDS = env_int("CHUNK_WORDS", 280)
OVERLAP_WORDS = env_int("OVERLAP_WORDS", 40)

# --- Эмбеддинги (работают локально, бесплатно) -------------------------------
EMBED_BACKEND = env("EMBED_BACKEND", "local")  # local | hash (hash — только для тестов)
EMBED_MODEL = env("EMBED_MODEL", "BAAI/bge-m3")
EMBED_DEVICE = env("EMBED_DEVICE", "cpu")

# --- Поиск -------------------------------------------------------------------
TOP_K = env_int("TOP_K", 5)
# Минимальное косинусное сходство. Если ниже — фрагмент считается нерелевантным.
RELEVANCE_MIN = env_float("RELEVANCE_MIN", 0.30)
# Порог для подбора задания-опыта: если ниже, задание не предлагается (тьютор придумает ситуацию сам).
TASK_RELEVANCE_MIN = env_float("TASK_RELEVANCE_MIN", 0.40)

# --- GigaChat ----------------------------------------------------------------
GIGACHAT_AUTH_KEY = env("GIGACHAT_AUTH_KEY")  # «Ключ авторизации» из кабинета Сбера
GIGACHAT_CLIENT_ID = env("GIGACHAT_CLIENT_ID")  # альтернатива ключу
GIGACHAT_CLIENT_SECRET = env("GIGACHAT_CLIENT_SECRET")
GIGACHAT_SCOPE = env("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")  # для физлиц
GIGACHAT_MODEL = env("GIGACHAT_MODEL", "GigaChat-2-Max")
GIGACHAT_OAUTH_URL = env("GIGACHAT_OAUTH_URL", "https://ngw.devices.sberbank.ru:9443/api/v2/oauth")
# Адреса API пробуются по очереди, если первый недоступен.
GIGACHAT_BASE_URLS = [
    u.strip().rstrip("/")
    for u in env(
        "GIGACHAT_BASE_URLS",
        "https://gigachat.devices.sberbank.ru/api/v1,https://api.giga.chat/v1",
    ).split(",")
    if u.strip()
]
GIGACHAT_CA_FILE = Path(env("GIGACHAT_CA_FILE", str(BASE_DIR / "certs" / "russian_trusted_root_ca.pem")))
# false — отключить проверку сертификата (небезопасно, только если не вышло поставить сертификат)
GIGACHAT_VERIFY_SSL = env("GIGACHAT_VERIFY_SSL", "true").lower() != "false"
MAX_ANSWER_TOKENS = env_int("MAX_ANSWER_TOKENS", 700)

# --- Защита токенов ----------------------------------------------------------
MAX_MESSAGE_CHARS = env_int("MAX_MESSAGE_CHARS", 1200)
HISTORY_MESSAGES = env_int("HISTORY_MESSAGES", 6)  # сколько последних реплик помним
RATE_LIMIT_PER_MIN = env_int("RATE_LIMIT_PER_MIN", 12)  # запросов в минуту с одного IP
ACCESS_CODE = env("ACCESS_CODE")  # если задан — пользователь вводит код в интерфейсе

HOST = env("HOST", "127.0.0.1")
PORT = env_int("PORT", 8000)
