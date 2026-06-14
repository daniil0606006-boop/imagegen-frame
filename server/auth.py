from functools import wraps

from flask import redirect, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import database as db


def hash_password(password):
    return generate_password_hash(password)


def verify_password(password):
    stored = db.get_setting("admin_password_hash")
    if not stored:
        return False
    return check_password_hash(stored, password)


def is_password_set():
    stored = db.get_setting("admin_password_hash", "") or ""
    return bool(stored.strip())


def set_password(password):
    db.set_setting("admin_password_hash", hash_password(password))


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_password_set():
            return redirect(url_for("setup"))
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request_path()))
        return f(*args, **kwargs)

    return decorated


def request_path():
    from flask import request

    return request.full_path if request.query_string else request.path
