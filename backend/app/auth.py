"""Benutzerverwaltung und Anmeldung.

- Passwörter: scrypt (Standardbibliothek), mit Salt
- Sitzungen: zufälliges Token im HttpOnly-Cookie, in der DB nur als SHA-256-Hash
- Rollen: ``admin`` (alles inkl. Benutzerverwaltung) und ``fitter``
- Schutz gegen Durchprobieren: Sperre nach mehreren Fehlversuchen
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from datetime import datetime, timedelta

from fastapi import HTTPException, Request, Response

from . import db

log = logging.getLogger(__name__)

COOKIE = "bikefit_session"
SESSION_DAYS = int(os.environ.get("BIKEFIT_SESSION_DAYS", "30"))
ROLES = ("admin", "fitter")
MIN_PASSWORD = 8

# --------------------------------------------------------------------------- Passwörter

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, dk = stored.split("$")
        calc = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt),
                              n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(8))  # gleiche Laufzeit bei unbekanntem Benutzer


def check_password_rules(password: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise HTTPException(400, f"Das Passwort muss mindestens {MIN_PASSWORD} Zeichen lang sein")


# --------------------------------------------------------------------------- Fehlversuche

_fail_lock = threading.Lock()
_failures: dict[str, list[float]] = {}
MAX_FAILURES, WINDOW, LOCKOUT = 5, 15 * 60, 5 * 60


def _too_many(key: str, limit: int = MAX_FAILURES) -> bool:
    now = time.time()
    with _fail_lock:
        hits = [t for t in _failures.get(key, []) if now - t < WINDOW]
        _failures[key] = hits
        return len(hits) >= limit and now - hits[-1] < LOCKOUT


def _register_failure(key: str) -> None:
    with _fail_lock:
        _failures.setdefault(key, []).append(time.time())


def _clear_failures(key: str) -> None:
    with _fail_lock:
        _failures.pop(key, None)


# --------------------------------------------------------------------------- Benutzer

def public_user(u: dict) -> dict:
    return {k: u[k] for k in ("id", "username", "display_name", "role", "active", "last_login", "created_at")}


def user_count() -> int:
    return db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"]


def create_user(username: str, password: str, display_name: str = "", role: str = "fitter") -> dict:
    username = (username or "").strip()
    if not username:
        raise HTTPException(400, "Benutzername fehlt")
    if role not in ROLES:
        raise HTTPException(400, "Unbekannte Rolle")
    check_password_rules(password)
    if db.fetch_one("SELECT id FROM users WHERE username = ?", (username,)):
        raise HTTPException(409, "Benutzername ist bereits vergeben")
    uid = db.insert("users", {
        "username": username, "display_name": (display_name or username).strip(),
        "password_hash": hash_password(password), "role": role, "active": 1, "created_at": db.now(),
    })
    return db.fetch_one("SELECT * FROM users WHERE id = ?", (uid,))


def bootstrap_admin() -> None:
    """Ersten Administrator aus Umgebungsvariablen anlegen (nur wenn noch kein Benutzer existiert)."""
    pw = os.environ.get("BIKEFIT_ADMIN_PASSWORD")
    if pw and user_count() == 0:
        name = os.environ.get("BIKEFIT_ADMIN_USER", "admin")
        create_user(name, pw, "Administrator", "admin")
        log.info("Administrator '%s' aus Umgebungsvariablen angelegt", name)


# --------------------------------------------------------------------------- Sitzungen

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(request: Request, response: Response, username: str, password: str) -> dict:
    ip = request.client.host if request.client else "?"
    key = f"{ip}|{(username or '').lower()}"
    ukey = f"user|{(username or '').lower()}"  # zusätzlich je Benutzer (falls IPs wechseln)
    if _too_many(key) or _too_many(ip, MAX_FAILURES * 2) or _too_many(ukey, MAX_FAILURES * 2):
        raise HTTPException(429, "Zu viele Fehlversuche – bitte in einigen Minuten erneut versuchen")
    u = db.fetch_one("SELECT * FROM users WHERE username = ?", ((username or "").strip(),))
    ok = verify_password(password or "", u["password_hash"] if u else _DUMMY_HASH)
    if not u or not ok or not u["active"]:
        for k in (key, ip, ukey):
            _register_failure(k)
        log.warning("Fehlgeschlagene Anmeldung für '%s' von %s", username, ip)
        raise HTTPException(401, "Benutzername oder Passwort falsch")
    _clear_failures(key)
    start_session(request, response, u["id"])
    db.update("users", u["id"], {"last_login": db.now()})
    return public_user(u)


def start_session(request: Request, response: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    expires = datetime.now() + timedelta(days=SESSION_DAYS)
    with db.cursor() as cur:
        cur.execute("DELETE FROM sessions WHERE expires_at < ?", (db.now(),))
        cur.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at, user_agent) VALUES (?, ?, ?, ?, ?)",
            (_token_hash(token), user_id, db.now(), expires.isoformat(timespec="seconds"),
             request.headers.get("user-agent", "")[:200]))
    response.set_cookie(
        COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax",
        secure=request.url.scheme == "https", path="/")


def logout(request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        with db.cursor() as cur:
            cur.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
    response.delete_cookie(COOKIE, path="/")


def end_sessions(user_id: int, keep_token: str | None = None) -> None:
    with db.cursor() as cur:
        if keep_token:
            cur.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (user_id, _token_hash(keep_token)))
        else:
            cur.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def current_user(request: Request) -> dict | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    row = db.fetch_one(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.expires_at > ? AND u.active = 1""",
        (_token_hash(token), db.now()))
    return row


# --------------------------------------------------------------------------- Abhängigkeiten

def require_user(request: Request) -> dict:
    u = getattr(request.state, "user", None) or current_user(request)
    if not u:
        raise HTTPException(401, "Nicht angemeldet")
    request.state.user = u
    return u


def require_admin(request: Request) -> dict:
    u = require_user(request)
    if u["role"] != "admin":
        raise HTTPException(403, "Nur für Administratoren")
    return u
