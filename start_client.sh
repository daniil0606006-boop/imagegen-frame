#!/usr/bin/env bash
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

REQ="requirements-client.txt"
[ -f "$REQ" ] || REQ="requirements.txt"

if [ ! -d venv ]; then
    echo "[setup] Создаю виртуальное окружение..."
    python3 -m venv venv
    # shellcheck disable=SC1091
    source venv/bin/activate
    python -m pip install --upgrade pip
    pip install -r "$REQ"
else
    # shellcheck disable=SC1091
    source venv/bin/activate
fi

cd "$ROOT/client"
if [ ! -f .env ]; then
    echo "[setup] Копирую .env.example -> .env"
    cp .env.example .env
    echo "[setup] Укажите SERVER_URL в файле client/.env"
fi

echo "[client] Запуск..."
exec python display.py
