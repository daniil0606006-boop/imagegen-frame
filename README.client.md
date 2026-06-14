# ImageGen — клиент отображения

Показ кадров с сервера ImageGen на мониторе (Raspberry Pi / ПК).

## Скачать

```bash
git clone -b client https://github.com/daniil0606006-boop/imagegen-frame.git
```

Python **3.10+**. При первом запуске `start_client` создаст `venv` и установит зависимости.

## Запуск

В `client/.env` укажите адрес сервера:

```
SERVER_URL=http://192.168.1.50:5000
CLIENT_NAME=pi-living-room
```

```bash
cd imagegen-frame
./start_client.sh      # Linux / Pi
start_client.bat       # Windows
```

Сервер и веб-панель — в ветке `main` того же репозитория.
