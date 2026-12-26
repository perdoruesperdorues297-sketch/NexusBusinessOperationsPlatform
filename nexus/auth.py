import secrets
from functools import wraps
from flask import session, redirect, url_for, flash, request, abort
from werkzeug.security import check_password_hash
from .db import get_db

def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return get_db().execute("SELECT id, name, email, role FROM users WHERE id = ?", (user_id,)).fetchone()

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("main.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            return redirect(url_for("main.login"))
        if user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped

def csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(24)
    return session["_csrf_token"]

def validate_csrf():
    token = request.form.get("_csrf_token", "")
    expected = session.get("_csrf_token", "")
    if not token or not expected or not secrets.compare_digest(token, expected):
        abort(400, description="The form expired or could not be verified. Please go back and try again.")
