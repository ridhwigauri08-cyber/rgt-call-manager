"""Password hashing and signed session cookies (stdlib only)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

from .config import settings

ITERATIONS = 200_000
COOKIE_NAME = "rgt_session"


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or base64.urlsafe_b64encode(os.urandom(16)).decode()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt}${base64.urlsafe_b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split("$", 3)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    expected = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), int(iterations)
    )
    try:
        given = base64.urlsafe_b64decode(digest.encode())
    except Exception:
        return False
    return hmac.compare_digest(expected, given)


def _sign(payload: bytes) -> str:
    return hmac.new(settings.session_secret.encode(), payload, hashlib.sha256).hexdigest()


def make_session(username: str) -> str:
    payload = json.dumps(
        {"u": username, "exp": int(time.time()) + settings.session_hours * 3600}
    ).encode()
    body = base64.urlsafe_b64encode(payload).decode()
    return f"{body}.{_sign(payload)}"


def read_session(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    try:
        payload = base64.urlsafe_b64decode(body.encode())
    except Exception:
        return None
    if not hmac.compare_digest(_sign(payload), signature):
        return None
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return None
    if int(data.get("exp", 0)) < int(time.time()):
        return None
    return data


def check_credentials(username: str, password: str) -> bool:
    """DB users first, then the admin account from the environment."""
    from .db import q1

    row = q1("SELECT password_hash FROM users WHERE username = ?", (username,))
    if row:
        return verify_password(password, row["password_hash"])
    return (
        hmac.compare_digest(username, settings.admin_user)
        and hmac.compare_digest(password, settings.admin_password)
    )
