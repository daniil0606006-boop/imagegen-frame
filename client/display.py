"""Клиент отображения: получает картинки с сервера и показывает на экране."""

import glob
import os
import queue
import threading
import time

import pygame
import requests

import config

VALID_IMAGE_FIT = {"fit", "cover", "fill"}
VALID_TRANSITION = {"crossfade", "fade", "none"}

_display_config = {
    "running": False,
    "image_fit": "fit",
    "transition_type": "crossfade",
    "transition_duration": 1.0,
}
_state_lock = threading.Lock()
_last_image_id = 0
_pending_paths = queue.Queue()
_stop_event = threading.Event()


def _api_url(path):
    return f"{config.SERVER_URL}{path}"


def _parse_config(data):
    fit = data.get("image_fit", "fit")
    transition = data.get("transition_type", "crossfade")
    try:
        duration = float(data.get("transition_duration", 1.0))
    except (TypeError, ValueError):
        duration = 1.0
    duration = max(0.0, min(duration, 10.0))
    return {
        "running": bool(data.get("running")),
        "image_fit": fit if fit in VALID_IMAGE_FIT else "fit",
        "transition_type": transition if transition in VALID_TRANSITION else "crossfade",
        "transition_duration": duration,
    }


def _update_config(data):
    with _state_lock:
        _display_config.update(_parse_config(data))


def _get_config():
    with _state_lock:
        return dict(_display_config)


def _set_last_image_id(image_id):
    global _last_image_id
    with _state_lock:
        _last_image_id = image_id


def _get_last_image_id():
    with _state_lock:
        return _last_image_id


def _cleanup_client_cache(keep=None):
    keep = keep if keep is not None else config.CLIENT_CACHE_KEEP
    pattern = os.path.join(config.CLIENT_CACHE_DIR, "img_*")
    files = sorted(glob.glob(pattern), key=os.path.getmtime)
    for path in files[:-keep]:
        try:
            os.remove(path)
        except OSError:
            pass


def _drain_pending_paths():
    while True:
        try:
            _pending_paths.get_nowait()
        except queue.Empty:
            break


def _network_loop():
    session = requests.Session()

    def fetch_config():
        try:
            resp = session.get(_api_url("/api/v1/config"), timeout=5)
            resp.raise_for_status()
            _update_config(resp.json())
        except Exception as e:
            print(f"[CLIENT] Не удалось получить конфиг: {e}")

    def ping():
        try:
            resp = session.post(
                _api_url("/api/v1/clients/ping"),
                json={
                    "name": config.CLIENT_NAME,
                    "monitor_index": config.CLIENT_MONITOR_INDEX,
                    "last_image_id": _get_last_image_id(),
                },
                timeout=5,
            )
            resp.raise_for_status()
            data = resp.json()
            if "config" in data:
                _update_config(data["config"])
        except Exception as e:
            print(f"[CLIENT] Ping ошибка: {e}")

    def download_image(image):
        url = image["url"]
        if url.startswith("/"):
            url = _api_url(url)
        resp = session.get(url, timeout=60)
        resp.raise_for_status()
        ext = ".png" if resp.headers.get("content-type", "").startswith("image/png") else ".jpg"
        path = os.path.join(config.CLIENT_CACHE_DIR, f"img_{image['id']}{ext}")
        with open(path, "wb") as f:
            f.write(resp.content)
        _cleanup_client_cache()
        return path

    def wait_for_image():
        try:
            resp = session.get(
                _api_url("/api/v1/image/wait"),
                params={
                    "after": _get_last_image_id(),
                    "timeout": config.CLIENT_POLL_TIMEOUT,
                },
                timeout=config.CLIENT_POLL_TIMEOUT + 10,
            )
            if resp.status_code == 204:
                return None
            resp.raise_for_status()
            return resp.json().get("image")
        except Exception as e:
            print(f"[CLIENT] Ошибка ожидания изображения: {e}")
            return None

    fetch_config()
    last_ping = 0
    was_running = False

    while not _stop_event.is_set():
        now = time.time()
        if now - last_ping >= 10:
            ping()
            last_ping = now

        cfg = _get_config()
        running = cfg.get("running")

        if not running:
            if was_running:
                _drain_pending_paths()
            was_running = False
            time.sleep(0.3)
            continue

        was_running = True
        image = wait_for_image()
        if not image or _stop_event.is_set():
            continue

        _set_last_image_id(image["id"])
        try:
            path = download_image(image)
            _pending_paths.put(path)
            print(f"[CLIENT] Получено #{image['id']}: {image.get('prompt', '')[:40]}")
        except Exception as e:
            print(f"[CLIENT] Ошибка загрузки #{image['id']}: {e}")


def fetch_latest_image():
    session = requests.Session()
    try:
        resp = session.get(_api_url("/api/v1/image/latest"), timeout=5)
        resp.raise_for_status()
        image = resp.json().get("image")
        if not image:
            return None
        _set_last_image_id(image["id"])
        url = image["url"]
        if url.startswith("/"):
            url = _api_url(url)
        resp = session.get(url, timeout=60)
        resp.raise_for_status()
        ext = ".png" if resp.headers.get("content-type", "").startswith("image/png") else ".jpg"
        path = os.path.join(config.CLIENT_CACHE_DIR, f"img_{image['id']}{ext}")
        with open(path, "wb") as f:
            f.write(resp.content)
        _cleanup_client_cache()
        print(f"[CLIENT] Синхронизация с сервером: #{image['id']}")
        return path
    except Exception as e:
        print(f"[CLIENT] Синхронизация не удалась: {e}")
        return None


def get_monitor_size(monitor_index):
    sizes = pygame.display.get_desktop_sizes()
    if monitor_index < len(sizes):
        return sizes[monitor_index]
    return sizes[0]


def _compute_render_size(monitor_size):
    """Размер буфера отрисовки (может быть меньше монитора для Pi)."""
    mw, mh = monitor_size
    max_w = config.CLIENT_RENDER_WIDTH
    if max_w <= 0 or mw <= max_w:
        return mw, mh
    return max_w, max(1, int(mh * max_w / mw))


def _create_display(monitor_index, render_size, monitor_size):
    flags = pygame.FULLSCREEN
    if render_size != monitor_size and hasattr(pygame, "SCALED"):
        flags |= pygame.SCALED
        print(f"[CLIENT] Рендер {render_size[0]}x{render_size[1]} → монитор {monitor_size[0]}x{monitor_size[1]} (SCALED)")
    else:
        print(f"[CLIENT] Рендер {render_size[0]}x{render_size[1]}")

    return pygame.display.set_mode(render_size, flags, display=monitor_index)


def compose_frame(path, render_size, fit_mode):
    sw, sh = render_size
    frame = pygame.Surface((sw, sh))
    frame.fill((0, 0, 0))

    if not os.path.isfile(path):
        raise FileNotFoundError(path)

    img = pygame.image.load(path).convert()
    iw, ih = img.get_size()
    if iw <= 0 or ih <= 0:
        raise ValueError(f"некорректный размер изображения: {path}")

    if fit_mode == "fill":
        frame.blit(pygame.transform.scale(img, (sw, sh)), (0, 0))
        return frame

    if fit_mode == "cover":
        scale = max(sw / iw, sh / ih)
        new_size = (max(1, int(iw * scale)), max(1, int(ih * scale)))
        frame.blit(
            pygame.transform.scale(img, new_size),
            ((sw - new_size[0]) // 2, (sh - new_size[1]) // 2),
        )
        return frame

    scale = min(sw / iw, sh / ih)
    new_size = (max(1, int(iw * scale)), max(1, int(ih * scale)))
    frame.blit(
        pygame.transform.scale(img, new_size),
        ((sw - new_size[0]) // 2, (sh - new_size[1]) // 2),
    )
    return frame


def _pump_events():
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            return False
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return False
    return True


def _wait_until(deadline):
    while time.time() < deadline:
        if not _pump_events():
            return False
        time.sleep(0.005)
    return True


def _blit_frame(screen, frame):
    screen.blit(frame, (0, 0))
    pygame.display.flip()


def _run_transition(screen, new_frame, prev_frame, transition, duration):
    """Переход за duration секунд по wall-clock, не более N кадров."""
    steps = max(2, min(config.CLIENT_TRANSITION_STEPS, 16))
    start = time.time()
    end = start + duration

    if transition == "fade":
        overlay = new_frame.copy()
        for i in range(1, steps + 1):
            target = start + duration * i / steps
            if not _wait_until(target):
                return False
            alpha = int(255 * i / steps)
            overlay.set_alpha(alpha)
            screen.fill((0, 0, 0))
            screen.blit(overlay, (0, 0))
            pygame.display.flip()
        return True

    # crossfade — смешивание на уменьшенном буфере (без copy каждый кадр)
    for i in range(1, steps + 1):
        target = start + duration * i / steps
        if not _wait_until(target):
            return False
        t = i / steps
        screen.fill((0, 0, 0))
        if prev_frame is not None:
            prev_frame.set_alpha(int(255 * (1 - t)))
            screen.blit(prev_frame, (0, 0))
        new_frame.set_alpha(int(255 * t))
        screen.blit(new_frame, (0, 0))
        pygame.display.flip()

    new_frame.set_alpha(255)
    if prev_frame is not None:
        prev_frame.set_alpha(255)
    return True


def show_image(screen, path, render_size, prev_frame=None):
    cfg = _get_config()
    fit_mode = cfg.get("image_fit", "fit")
    transition = cfg.get("transition_type", "crossfade")
    duration = cfg.get("transition_duration", 1.0)

    try:
        new_frame = compose_frame(path, render_size, fit_mode)
    except Exception as e:
        print(f"[SHOW] Не удалось загрузить {path}: {e}")
        return prev_frame, True

    if transition == "none" or duration <= 0 or prev_frame is None:
        _blit_frame(screen, new_frame)
        return new_frame, True

    try:
        ok = _run_transition(screen, new_frame, prev_frame, transition, duration)
    except pygame.error as e:
        print(f"[SHOW] Ошибка перехода: {e}")
        ok = True

    _blit_frame(screen, new_frame)
    return new_frame, ok


def main():
    print(f"[CLIENT] {config.CLIENT_NAME} → {config.SERVER_URL}")
    pygame.init()

    monitor_size = get_monitor_size(config.CLIENT_MONITOR_INDEX)
    render_size = _compute_render_size(monitor_size)
    screen = _create_display(config.CLIENT_MONITOR_INDEX, render_size, monitor_size)
    pygame.mouse.set_visible(False)

    net_thread = threading.Thread(target=_network_loop, daemon=True, name="client-net")
    net_thread.start()

    current_frame = None
    running_loop = True

    sync_path = fetch_latest_image()
    if sync_path:
        try:
            current_frame, running_loop = show_image(screen, sync_path, render_size, None)
        except Exception as e:
            print(f"[CLIENT] Ошибка показа при старте: {e}")

    while running_loop:
        if not _pump_events():
            break

        cfg = _get_config()
        if not cfg.get("running"):
            screen.fill((0, 0, 0))
            pygame.display.flip()
            current_frame = None
            _drain_pending_paths()
            time.sleep(0.05)
            continue

        try:
            path = _pending_paths.get_nowait()
            current_frame, running_loop = show_image(
                screen, path, render_size, current_frame
            )
        except queue.Empty:
            time.sleep(0.05)
        except Exception as e:
            print(f"[CLIENT] Ошибка показа: {e}")

    _stop_event.set()
    pygame.quit()


if __name__ == "__main__":
    main()
