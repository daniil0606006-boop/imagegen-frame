# ImageGen — фоторамка с нейросетью

Генерация изображений по промптам (fal.ai / SD WebUI / ComfyUI) и показ на экранах по сети.

## Скачать (сервер + клиент)

```bash
git clone https://github.com/daniil0606006-boop/imagegen-frame.git
```

Только клиент для Raspberry Pi — ветка `client`:

```bash
git clone -b client https://github.com/daniil0606006-boop/imagegen-frame.git
```

Python **3.10+**. При первом запуске `start_*` сами создадут `venv`, установят зависимости и скопируют `.env`.

## Сервер

```bash
cd imagegen-frame
./start_server.sh      # Linux / Pi
start_server.bat       # Windows
```

Панель: `http://<ip>:5000`. Настройки: `server/.env`.

## Клиент

В `client/.env` укажите `SERVER_URL=http://<ip-сервера>:5000`, затем:

```bash
./start_client.sh      # Linux / Pi
start_client.bat       # Windows
```
