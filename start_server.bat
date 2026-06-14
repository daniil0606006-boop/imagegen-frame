@echo off
setlocal
set "ROOT=%~dp0"
cd /d "%ROOT%"

if not exist venv (
    echo [setup] Создаю виртуальное окружение...
    py -3 -m venv venv 2>nul || python -m venv venv
    call venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r requirements.txt
) else (
    call venv\Scripts\activate.bat
)

cd /d "%ROOT%server"
if not exist .env (
    echo [setup] Копирую .env.example -^> .env
    copy .env.example .env >nul
)

echo [server] Запуск...
python server.py
if errorlevel 1 pause
