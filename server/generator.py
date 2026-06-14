import base64
import os
import random
import time

import fal_client
import requests

import config
import database as db

PRESET_SIZES = {
    "landscape_16_9": (1344, 768),
    "landscape_4_3": (1024, 768),
    "square_hd": (1024, 1024),
    "portrait_16_9": (768, 1344),
    "square": (512, 512),
    "portrait_4_3": (768, 1024),
}


def _get_fal_key():
    key = db.get_setting("fal_api_key", "").strip()
    if key:
        os.environ["FAL_KEY"] = key
    else:
        os.environ.pop("FAL_KEY", None)
    return key


def _fal_supports_negative_prompt(model_id):
    """Flux на fal.ai не поддерживает negative_prompt; SD-модели — поддерживают."""
    m = model_id.lower()
    return "flux" not in m


def get_image_dimensions():
    mode = db.get_setting("image_size_mode", "preset")
    if mode == "custom":
        w = int(db.get_setting("image_width", "1024"))
        h = int(db.get_setting("image_height", "768"))
        return w, h
    preset = db.get_setting("image_size", "landscape_16_9")
    return PRESET_SIZES.get(preset, (1344, 768))


def _save_image_bytes(data, ext="jpg"):
    filename = f"img_{int(time.time() * 1000)}.{ext}"
    filepath = os.path.join(config.CACHE_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(data)
    return filepath


def _save_from_data_uri(uri):
    if not uri.startswith("data:"):
        raise ValueError("Не data URI")
    header, payload = uri.split(",", 1)
    ext = "png" if "png" in header else "jpg"
    return _save_image_bytes(base64.b64decode(payload), ext)


def _save_from_url(url):
    timeout = config.FAL_DOWNLOAD_TIMEOUT
    last_error = None
    for attempt in range(3):
        try:
            resp = requests.get(url, timeout=timeout)
            resp.raise_for_status()
            return _save_image_bytes(resp.content)
        except requests.RequestException as e:
            last_error = e
            if attempt < 2:
                print(f"[GEN] Скачивание с CDN не удалось ({attempt + 1}/3): {e}")
                time.sleep(2)
    raise last_error


def _save_fal_image(image_info):
    url = image_info.get("url", "")
    if url.startswith("data:"):
        return _save_from_data_uri(url)
    if not url:
        raise Exception("fal.ai не вернул URL изображения.")
    return _save_from_url(url)


def _fal_speed_arguments(model_id):
    """Параметры для быстрой генерации и обхода медленного CDN."""
    m = model_id.lower()
    extra = {"sync_mode": True}
    if "schnell" in m:
        extra["num_inference_steps"] = 4
        extra["acceleration"] = "high"
    elif "fast-sdxl" in m:
        extra["num_inference_steps"] = 20
        extra["format"] = "jpeg"
    return extra


def generate_fal(prompt_text, negative_prompt=""):
    if not _get_fal_key():
        raise Exception("API-ключ fal.ai не задан. Укажите его в веб-панели.")

    model = db.get_setting("model", "fal-ai/flux-1/schnell")
    width, height = get_image_dimensions()
    mode = db.get_setting("image_size_mode", "preset")

    if mode == "preset":
        image_size = db.get_setting("image_size", "landscape_16_9")
    else:
        image_size = {"width": width, "height": height}

    arguments = {
        "prompt": prompt_text,
        "image_size": image_size,
        "num_images": 1,
        **_fal_speed_arguments(model),
    }
    if negative_prompt:
        if _fal_supports_negative_prompt(model):
            arguments["negative_prompt"] = negative_prompt
        else:
            print(
                f"[GEN] Модель {model} (Flux) не поддерживает negative_prompt на fal.ai — "
                "используйте SD-модель (например fal-ai/fast-sdxl) или опишите желаемое в позитивном промпте"
            )

    t0 = time.time()
    result = fal_client.subscribe(
        model,
        arguments=arguments,
        client_timeout=config.FAL_CLIENT_TIMEOUT,
    )
    print(f"[GEN] fal.ai: ответ за {time.time() - t0:.1f}с (модель {model})")

    t1 = time.time()
    path = _save_fal_image(result["images"][0])
    print(f"[GEN] fal.ai: сохранение за {time.time() - t1:.1f}с")
    return path


def generate_sdwebui(prompt_text, negative_prompt=""):
    base_url = db.get_setting("provider_url", "").rstrip("/")
    if not base_url:
        raise Exception("URL локального сервера не задан.")

    width, height = get_image_dimensions()
    payload = {
        "prompt": prompt_text,
        "negative_prompt": negative_prompt,
        "width": width,
        "height": height,
        "steps": int(db.get_setting("sd_steps", "20")),
        "cfg_scale": float(db.get_setting("sd_cfg_scale", "7")),
        "sampler_name": db.get_setting("sd_sampler", "Euler a"),
        "batch_size": 1,
        "n_iter": 1,
    }

    resp = requests.post(
        f"{base_url}/sdapi/v1/txt2img",
        json=payload,
        timeout=300,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("images"):
        raise Exception("SD WebUI не вернул изображение.")

    img_b64 = data["images"][0]
    if img_b64.startswith("data:"):
        img_b64 = img_b64.split(",", 1)[1]
    return _save_image_bytes(base64.b64decode(img_b64), "png")


def generate_comfyui(prompt_text, negative_prompt=""):
    base_url = db.get_setting("provider_url", "").rstrip("/")
    if not base_url:
        raise Exception("URL ComfyUI не задан.")

    width, height = get_image_dimensions()
    workflow = _build_comfyui_workflow(prompt_text, width, height, negative_prompt)

    resp = requests.post(
        f"{base_url}/prompt",
        json={"prompt": workflow},
        timeout=30,
    )
    resp.raise_for_status()
    prompt_id = resp.json()["prompt_id"]

    for _ in range(120):
        time.sleep(2)
        hist = requests.get(f"{base_url}/history/{prompt_id}", timeout=30)
        hist.raise_for_status()
        history = hist.json()
        if prompt_id not in history:
            continue

        outputs = history[prompt_id].get("outputs", {})
        for node_out in outputs.values():
            images = node_out.get("images", [])
            if not images:
                continue
            img_info = images[0]
            img_resp = requests.get(
                f"{base_url}/view",
                params={
                    "filename": img_info["filename"],
                    "subfolder": img_info.get("subfolder", ""),
                    "type": img_info.get("type", "output"),
                },
                timeout=60,
            )
            img_resp.raise_for_status()
            return _save_image_bytes(img_resp.content, "png")

        status = history[prompt_id].get("status", {})
        if status.get("status_str") == "error":
            raise Exception("ComfyUI: ошибка генерации.")

    raise Exception("ComfyUI: таймаут ожидания результата.")


def _build_comfyui_workflow(prompt, width, height, negative_prompt=""):
    ckpt = db.get_setting("comfyui_checkpoint", "flux1-dev-fp8.safetensors")
    return {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": random.randint(0, 2**32 - 1),
                "steps": int(db.get_setting("sd_steps", "20")),
                "cfg": float(db.get_setting("sd_cfg_scale", "3.5")),
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "4": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": ckpt},
        },
        "5": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "6": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["4", 1]},
        },
        "7": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": negative_prompt, "clip": ["4", 1]},
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": "imagegen", "images": ["8", 0]},
        },
    }


PROVIDERS = {
    "fal": generate_fal,
    "sdwebui": generate_sdwebui,
    "comfyui": generate_comfyui,
}


def generate_image(prompt_text, negative_prompt=""):
    """Генерирует картинку, сохраняет в кэш, возвращает путь к файлу."""
    provider = db.get_setting("gen_provider", "fal")
    fn = PROVIDERS.get(provider)
    if not fn:
        raise Exception(f"Неизвестный провайдер: {provider}")
    return fn(prompt_text, negative_prompt)
