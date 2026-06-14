import os
import traceback

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

import auth
import clients_registry
import config
import database as db
import settings_util
import worker

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_TEMPLATE_DIR = os.path.join(_BASE_DIR, "templates")

app = Flask(__name__, template_folder=_TEMPLATE_DIR)
app.secret_key = config.SECRET_KEY


@app.errorhandler(500)
def handle_500(err):
    tb = traceback.format_exc()
    print(f"[WEB] Ошибка 500: {tb}")
    return (
        "<html><body style='font-family:sans-serif;padding:20px'>"
        "<h1>Ошибка сервера</h1>"
        f"<pre>{tb}</pre>"
        "</body></html>",
        500,
    )


@app.route("/health")
def health():
    templates_ok = os.path.isdir(_TEMPLATE_DIR) and os.path.isfile(
        os.path.join(_TEMPLATE_DIR, "setup.html")
    )
    return jsonify({
        "ok": True,
        "templates_dir": _TEMPLATE_DIR,
        "templates_ok": templates_ok,
        "cwd": os.getcwd(),
    })

def _all_settings():
    keys = [
        "running", "delay_seconds", "pregenerate", "buffer_size", "gen_limit",
        "cache_keep_count", "image_size", "image_size_mode", "image_width",
        "image_height", "image_fit", "transition_type", "transition_duration",
        "gen_provider", "provider_url", "model", "sd_steps", "sd_cfg_scale",
        "sd_sampler", "comfyui_checkpoint", "fal_api_key",
    ]
    return {k: db.get_setting(k, "") for k in keys}


def _client_config():
    return settings_util.client_config()


def _image_payload(image_row):
    return {
        "id": image_row["id"],
        "url": f"/api/v1/images/{image_row['id']}",
        "prompt": image_row.get("prompt_text") or "",
        "created_at": image_row.get("created_at"),
    }


@app.before_request
def check_auth():
    if request.path.startswith("/api/") or request.path == "/health":
        return
    allowed = {"setup", "login", "static", "health"}
    if request.endpoint in allowed:
        return
    if not auth.is_password_set():
        return redirect(url_for("setup"))
    if not session.get("logged_in"):
        return redirect(
            url_for("login", next=request.full_path if request.query_string else request.path)
        )


# --- API для клиентов display.py ---

@app.route("/api/v1/config")
def api_config():
    return jsonify(_client_config())


@app.route("/api/v1/image/latest")
def api_image_latest():
    image_id = worker.get_latest_published_id()
    if image_id <= 0:
        return jsonify({"image": None})
    row = db.get_image(image_id)
    if not row:
        return jsonify({"image": None})
    return jsonify({"image": _image_payload(row)})


@app.route("/api/v1/image/wait")
def api_image_wait():
    after = int(request.args.get("after", 0))
    timeout = min(int(request.args.get("timeout", 60)), 120)
    row = worker.wait_for_image(after, timeout=timeout)
    if not row:
        return jsonify({"status": "timeout", "latest": worker.get_latest_published_id()}), 204
    return jsonify({"image": _image_payload(row)})


@app.route("/api/v1/images/<int:image_id>")
def api_image_file(image_id):
    row = db.get_image(image_id)
    if not row or not os.path.isfile(row["filepath"]):
        return jsonify({"error": "not found"}), 404
    return send_file(row["filepath"])


@app.route("/api/v1/clients/ping", methods=["POST"])
def api_client_ping():
    data = request.get_json(silent=True) or {}
    client_id = data.get("name") or request.remote_addr
    clients_registry.ping(client_id, {
        "monitor_index": data.get("monitor_index"),
        "last_image_id": data.get("last_image_id"),
    })
    return jsonify({"ok": True, "config": _client_config()})


@app.route("/api/v1/clients")
def api_clients_list():
    return jsonify({"clients": clients_registry.list_clients()})


# --- Веб-панель ---

@app.route("/setup", methods=["GET", "POST"])
def setup():
    if auth.is_password_set():
        return redirect(url_for("login"))

    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        if len(password) < 4:
            error = "Пароль должен быть не короче 4 символов."
        elif password != confirm:
            error = "Пароли не совпадают."
        else:
            auth.set_password(password)
            session["logged_in"] = True
            flash("Пароль установлен. Добро пожаловать!")
            return redirect(url_for("index"))

    return render_template("setup.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    if not auth.is_password_set():
        return redirect(url_for("setup"))

    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        if auth.verify_password(password):
            session["logged_in"] = True
            nxt = request.args.get("next", "")
            if nxt and nxt.startswith("/"):
                return redirect(nxt)
            return redirect(url_for("index"))
        error = "Неверный пароль."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.pop("logged_in", None)
    return redirect(url_for("login"))


@app.route("/")
def index():
    return render_template(
        "index.html",
        prompts=db.get_prompts(),
        settings=_all_settings(),
        clients=clients_registry.list_clients(),
        server_url=f"http://127.0.0.1:{config.WEB_PORT}",
    )


@app.route("/prompt/add", methods=["POST"])
def prompt_add():
    text = request.form.get("text", "").strip()
    negative = request.form.get("negative_text", "").strip()
    if text:
        db.add_prompt(text, negative)
    return redirect(url_for("index"))


@app.route("/prompt/update/<int:pid>", methods=["POST"])
def prompt_update(pid):
    text = request.form.get("text", "").strip()
    negative = request.form.get("negative_text", "").strip()
    if text:
        db.update_prompt(pid, text, negative)
    return redirect(url_for("index"))


@app.route("/prompt/delete/<int:pid>", methods=["POST"])
def prompt_delete(pid):
    db.delete_prompt(pid)
    return redirect(url_for("index"))


@app.route("/prompt/toggle/<int:pid>", methods=["POST"])
def prompt_toggle(pid):
    db.toggle_prompt(pid)
    return redirect(url_for("index"))


@app.route("/settings", methods=["POST"])
def settings_save():
    normalized = settings_util.normalize_form_settings(request.form)
    for key, val in normalized.items():
        db.set_setting(key, val)

    text_keys = [
        "image_size", "image_size_mode",
        "gen_provider", "provider_url", "model",
        "sd_sampler", "comfyui_checkpoint",
    ]
    for key in text_keys:
        val = request.form.get(key)
        if val is not None:
            db.set_setting(key, val)

    db.set_setting("pregenerate", "1" if request.form.get("pregenerate") else "0")

    fal_key = request.form.get("fal_api_key", "").strip()
    db.set_setting("fal_api_key", fal_key)

    flash("Настройки сохранены.")
    return redirect(url_for("index"))


@app.route("/toggle_running", methods=["POST"])
def toggle_running():
    current = db.get_setting("running", "0")
    running = current != "1"
    db.set_setting("running", "1" if running else "0")
    return jsonify({"running": running})
