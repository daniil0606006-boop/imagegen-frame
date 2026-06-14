import queue
import threading
import time

import cache_cleanup
import database as db
import generator
import settings_util

stop_event = threading.Event()
image_cond = threading.Condition()
gen_queue = queue.Queue()

latest_published_id = 0


def _producer():
    prompt_index = 0
    generated_count = 0

    while not stop_event.is_set():
        running = db.get_setting("running") == "1"
        pregenerate = db.get_setting("pregenerate") == "1"
        buffer_size = settings_util.get_int_setting("buffer_size", 5, 1, 50)
        gen_limit = settings_util.get_int_setting("gen_limit", 0, 0)

        if not running:
            time.sleep(1)
            continue

        if gen_limit > 0 and generated_count >= gen_limit:
            time.sleep(1)
            continue

        max_buffer = buffer_size if pregenerate else 1
        if gen_queue.qsize() >= max_buffer:
            time.sleep(0.5)
            continue

        prompts = db.get_prompts(only_enabled=True)
        if not prompts:
            time.sleep(1)
            continue

        prompt = prompts[prompt_index % len(prompts)]
        prompt_index += 1

        try:
            print(f"[GEN] Генерирую: {prompt['text'][:50]}...")
            path = generator.generate_image(
                prompt["text"],
                prompt.get("negative_text") or "",
            )
            gen_queue.put((path, prompt["text"]))
            generated_count += 1
            print(f"[GEN] Готово ({generated_count}): {path}")
        except Exception as e:
            print(f"[GEN] Ошибка генерации: {e}")
            time.sleep(2)


def _publisher():
    global latest_published_id

    while not stop_event.is_set():
        running = db.get_setting("running") == "1"
        if not running:
            time.sleep(0.5)
            continue

        try:
            path, prompt_text = gen_queue.get(timeout=1)
        except queue.Empty:
            continue

        image_id = db.add_image(path, prompt_text)
        with image_cond:
            latest_published_id = image_id
            image_cond.notify_all()
        print(f"[PUB] Опубликовано изображение #{image_id}")
        try:
            cache_cleanup.cleanup_published_images()
        except Exception as e:
            print(f"[CACHE] Ошибка очистки: {e}")

        delay = settings_util.get_int_setting("delay_seconds", 5, 1)
        deadline = time.time() + delay
        while time.time() < deadline and not stop_event.is_set():
            if db.get_setting("running") != "1":
                break
            time.sleep(0.2)


def wait_for_image(after_id, timeout=60):
    deadline = time.time() + timeout
    with image_cond:
        while not stop_event.is_set():
            if latest_published_id > after_id:
                return db.get_image(latest_published_id)
            remaining = deadline - time.time()
            if remaining <= 0:
                return None
            image_cond.wait(timeout=min(remaining, 1.0))
    return None


def get_latest_published_id():
    return latest_published_id


def start():
    global latest_published_id
    latest_published_id = db.get_latest_image_id()
    stop_event.clear()
    threading.Thread(target=_producer, daemon=True, name="gen-producer").start()
    threading.Thread(target=_publisher, daemon=True, name="gen-publisher").start()
    print("[WORKER] Генератор и публикатор запущены.")


def stop():
    stop_event.set()
    with image_cond:
        image_cond.notify_all()
