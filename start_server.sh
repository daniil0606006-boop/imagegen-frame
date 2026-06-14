#!/usr/bin/env bash
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [ ! -d venv ]; then
    echo "[setup] Создаю виртуальное окружение..."
    python3 -m venv venv
    # shellcheck disable=SC1091
    source venv/bin/activate
    python -m pip install --upgrade pip
    pip install -r requirements.txt
else
    # shellcheck disable=SC1091
    source venv/bin/activate
fi

cd "$ROOT/server"

if [ ! -d templates ] || [ ! -f templates/setup.html ]; then
    echo "[ERROR] Не найдена папка server/templates/ — скопируйте проект полностью"
    exit 1
fi

if [ ! -f .env ]; then
    echo "[setup] Копирую .env.example -> .env"
    cp .env.example .env
fi

echo "[server] Запуск..."
exec python server.py
