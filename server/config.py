import os
import secrets

from dotenv import load_dotenv

load_dotenv()

FAL_CLIENT_TIMEOUT = int(os.getenv("FAL_CLIENT_TIMEOUT", "180"))
FAL_DOWNLOAD_TIMEOUT = int(os.getenv("FAL_DOWNLOAD_TIMEOUT", "180"))
SECRET_KEY = os.getenv("SECRET_KEY", "").strip() or secrets.token_hex(32)

WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", "5000"))
DB_PATH = os.getenv("DB_PATH", "imagegen.db")
CACHE_DIR = os.getenv("CACHE_DIR", "cache")

os.makedirs(CACHE_DIR, exist_ok=True)
