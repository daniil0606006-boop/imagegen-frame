import database as db

VALID_IMAGE_FIT = {"fit", "cover", "fill"}
VALID_TRANSITION = {"crossfade", "fade", "none"}


def _parse_int(raw, default, minimum=None, maximum=None):
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError, AttributeError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _parse_float(raw, default, minimum=None, maximum=None):
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError, AttributeError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def get_int_setting(key, default, minimum=None, maximum=None):
    return _parse_int(db.get_setting(key, default), default, minimum, maximum)


def get_float_setting(key, default, minimum=None, maximum=None):
    return _parse_float(db.get_setting(key, default), default, minimum, maximum)


def client_config():
    fit = db.get_setting("image_fit", "fit")
    transition = db.get_setting("transition_type", "crossfade")
    return {
        "running": db.get_setting("running") == "1",
        "delay_seconds": get_int_setting("delay_seconds", 5, 1),
        "image_fit": fit if fit in VALID_IMAGE_FIT else "fit",
        "transition_type": transition if transition in VALID_TRANSITION else "crossfade",
        "transition_duration": get_float_setting("transition_duration", 1.0, 0, 10),
    }


def normalize_form_settings(form):
    """Валидирует значения из формы перед сохранением в БД."""
    return {
        "delay_seconds": str(_parse_int(form.get("delay_seconds"), 5, 1)),
        "buffer_size": str(_parse_int(form.get("buffer_size"), 5, 1, 50)),
        "gen_limit": str(_parse_int(form.get("gen_limit"), 0, 0)),
        "cache_keep_count": str(_parse_int(form.get("cache_keep_count"), 30, 5, 500)),
        "image_width": str(_parse_int(form.get("image_width"), 1344, 64, 4096)),
        "image_height": str(_parse_int(form.get("image_height"), 768, 64, 4096)),
        "transition_duration": str(_parse_float(form.get("transition_duration"), 1.0, 0, 10)),
        "sd_steps": str(_parse_int(form.get("sd_steps"), 20, 1, 150)),
        "sd_cfg_scale": str(_parse_float(form.get("sd_cfg_scale"), 7, 1, 30)),
        "image_fit": form.get("image_fit") if form.get("image_fit") in VALID_IMAGE_FIT else "fit",
        "transition_type": (
            form.get("transition_type")
            if form.get("transition_type") in VALID_TRANSITION
            else "crossfade"
        ),
    }
