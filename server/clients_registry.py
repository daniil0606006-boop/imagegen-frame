import threading
import time

_lock = threading.Lock()
_clients = {}


def ping(client_id, info=None):
    with _lock:
        _clients[client_id] = {
            "id": client_id,
            "last_seen": time.time(),
            "info": info or {},
        }


def list_clients(timeout=60):
    now = time.time()
    with _lock:
        return [
            c for c in _clients.values()
            if now - c["last_seen"] <= timeout
        ]
