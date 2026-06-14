import os

from dotenv import load_dotenv

load_dotenv()

SERVER_URL = os.getenv("SERVER_URL", "http://127.0.0.1:5000").rstrip("/")
CLIENT_NAME = os.getenv("CLIENT_NAME", "").strip() or os.getenv(
    "COMPUTERNAME", os.getenv("HOSTNAME", "client")
)
CLIENT_MONITOR_INDEX = int(os.getenv("CLIENT_MONITOR_INDEX", "0"))
CLIENT_CACHE_DIR = os.getenv("CLIENT_CACHE_DIR", "cache")
CLIENT_CACHE_KEEP = int(os.getenv("CLIENT_CACHE_KEEP", "5"))
CLIENT_POLL_TIMEOUT = int(os.getenv("CLIENT_POLL_TIMEOUT", "15"))

# Ширина внутреннего буфера отрисовки (0 = нативное разрешение монитора).
# 1280 с pygame.SCALED — хороший баланс для Pi + 2K монитор.
CLIENT_RENDER_WIDTH = int(os.getenv("CLIENT_RENDER_WIDTH", "1280"))

# Максимум кадров за один переход (меньше = быстрее на слабом CPU).
CLIENT_TRANSITION_STEPS = int(os.getenv("CLIENT_TRANSITION_STEPS", "8"))

os.makedirs(CLIENT_CACHE_DIR, exist_ok=True)
