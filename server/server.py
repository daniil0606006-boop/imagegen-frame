"""Центральный сервер: веб-панель + генерация + API для клиентов."""

import os
import sys

import config
import database as db
import worker
from webpanel import _TEMPLATE_DIR, app

if __name__ == "__main__":
    if not os.path.isdir(_TEMPLATE_DIR):
        print(f"[ERROR] Папка шаблонов не найдена: {_TEMPLATE_DIR}")
        print("Убедитесь, что на Pi скопирована папка server/templates/")
        sys.exit(1)

    setup_html = os.path.join(_TEMPLATE_DIR, "setup.html")
    if not os.path.isfile(setup_html):
        print(f"[ERROR] Файл не найден: {setup_html}")
        sys.exit(1)

    db.init_db()
    worker.start()
    print(f"[SERVER] Панель и API: http://{config.WEB_HOST}:{config.WEB_PORT}")
    print(f"[SERVER] Шаблоны: {_TEMPLATE_DIR}")
    print(f"[SERVER] Проверка: http://127.0.0.1:{config.WEB_PORT}/health")
    app.run(host=config.WEB_HOST, port=config.WEB_PORT, threaded=True)
