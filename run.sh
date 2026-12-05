#!/usr/bin/env bash
# Запуск на Linux / macOS:  bash run.sh
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
if [ ! -f .venv/deps_ok.txt ]; then
  pip install --upgrade pip
  pip install -r requirements.txt
  echo ok > .venv/deps_ok.txt
fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Создан файл .env. Впиши GIGACHAT_AUTH_KEY и запусти скрипт снова."
  exit 0
fi
python setup_cert.py || true
[ -d db ] || python ingest.py
echo "Открой в браузере: http://127.0.0.1:8000"
python -m uvicorn server:app --host 127.0.0.1 --port 8000
