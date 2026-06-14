import sqlite3
from contextlib import contextmanager

import config


@contextmanager
def get_db():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS prompts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                negative_text TEXT NOT NULL DEFAULT '',
                enabled INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filepath TEXT NOT NULL,
                prompt_text TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        defaults = {
            "running": "0",
            "delay_seconds": "5",
            "pregenerate": "1",
            "buffer_size": "5",
            "gen_limit": "0",
            "cache_keep_count": "30",
            "image_size": "landscape_16_9",
            "image_size_mode": "preset",
            "image_width": "1344",
            "image_height": "768",
            "image_fit": "fit",
            "transition_type": "crossfade",
            "transition_duration": "1.0",
            "model": "fal-ai/flux-1/schnell",
            "gen_provider": "fal",
            "provider_url": "http://192.168.1.100:7860",
            "sd_steps": "20",
            "sd_cfg_scale": "7",
            "sd_sampler": "Euler a",
            "comfyui_checkpoint": "flux1-dev-fp8.safetensors",
            "fal_api_key": "",
            "admin_password_hash": "",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, v),
            )


# --- Настройки ---
def get_setting(key, default=None):
    with get_db() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default


def set_setting(key, value):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = ?",
            (key, str(value), str(value)),
        )


# --- Промпты ---
def get_prompts(only_enabled=False):
    with get_db() as conn:
        q = "SELECT * FROM prompts"
        if only_enabled:
            q += " WHERE enabled = 1"
        q += " ORDER BY id"
        return [dict(r) for r in conn.execute(q).fetchall()]


def add_prompt(text, negative_text=""):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO prompts (text, negative_text) VALUES (?, ?)",
            (text, negative_text),
        )


def update_prompt(prompt_id, text, negative_text=""):
    with get_db() as conn:
        conn.execute(
            "UPDATE prompts SET text = ?, negative_text = ? WHERE id = ?",
            (text, negative_text, prompt_id),
        )


def delete_prompt(prompt_id):
    with get_db() as conn:
        conn.execute("DELETE FROM prompts WHERE id = ?", (prompt_id,))


def toggle_prompt(prompt_id):
    with get_db() as conn:
        conn.execute(
            "UPDATE prompts SET enabled = 1 - enabled WHERE id = ?",
            (prompt_id,),
        )


# --- Изображения (очередь для клиентов) ---
def add_image(filepath, prompt_text=""):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO images (filepath, prompt_text) VALUES (?, ?)",
            (filepath, prompt_text),
        )
        return cur.lastrowid


def get_image(image_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM images WHERE id = ?", (image_id,)
        ).fetchone()
        return dict(row) if row else None


def get_latest_image_id():
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM images ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row["id"] if row else 0
