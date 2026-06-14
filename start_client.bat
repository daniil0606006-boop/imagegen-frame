@echo off
setlocal
set "ROOT=%~dp0"
cd /d "%ROOT%"

set "REQ=requirements-client.txt"
if not exist "%REQ%" set "REQ=requirements.txt"

if not exist venv (
    echo [setup] Создаю виртуальное окружение...
    py -3 -m venv venv 2>nul || python -m venv venv
    call venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r %REQ%
) else (
    call venv\Scripts\activate.bat
)

cd /d "%ROOT%client"
if not exist .env (
    echo [setup] Копирую .env.example -^> .env
    copy .env.example .env >nul
    echo [setup] Укажите SERVER_URL в файле client\.env
)

echo [client] Запуск...
python display.py
if errorlevel 1 pause
