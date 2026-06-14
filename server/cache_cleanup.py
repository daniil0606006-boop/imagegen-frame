import os
import time

import config
import database as db
import settings_util


def cleanup_published_images():
    """Удаляет старые опубликованные изображения, оставляя последние N."""
    keep = settings_util.get_int_setting("cache_keep_count", 30, 5, 500)
    removed = 0

    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT id, filepath FROM images ORDER BY id DESC"
        ).fetchall()
        for row in rows[keep:]:
            filepath = row["filepath"]
            if filepath and os.path.isfile(filepath):
                try:
                    os.remove(filepath)
                except OSError as e:
                    print(f"[CACHE] Не удалось удалить {filepath}: {e}")
            conn.execute("DELETE FROM images WHERE id = ?", (row["id"],))
            removed += 1

    if removed:
        print(f"[CACHE] Удалено старых изображений: {removed} (храним {keep})")

    _cleanup_orphan_files()


def _cleanup_orphan_files():
    """Удаляет старые файлы в cache/, которых нет в БД (не трогает свежие из буфера)."""
    with db.get_db() as conn:
        known = {
            os.path.normpath(row["filepath"])
            for row in conn.execute("SELECT filepath FROM images").fetchall()
            if row["filepath"]
        }

    if not os.path.isdir(config.CACHE_DIR):
        return

    min_age = 3600  # не удалять файлы из буфера генерации
    now = time.time()

    for name in os.listdir(config.CACHE_DIR):
        if not name.startswith("img_"):
            continue
        path = os.path.join(config.CACHE_DIR, name)
        if not os.path.isfile(path):
            continue
        if now - os.path.getmtime(path) < min_age:
            continue
        if os.path.normpath(path) not in known:
            try:
                os.remove(path)
                print(f"[CACHE] Удалён старый файл без записи в БД: {path}")
            except OSError as e:
                print(f"[CACHE] Не удалось удалить {path}: {e}")
