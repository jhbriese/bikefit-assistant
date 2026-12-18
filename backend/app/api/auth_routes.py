"""API für Anmeldung und Benutzerverwaltung."""
from __future__ import annotations

import threading
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from .. import auth, config, db

router = APIRouter(prefix="/api")
_setup_lock = threading.Lock()


class LoginIn(BaseModel):
    username: str
    password: str


class SetupIn(BaseModel):
    username: str
    password: str
    display_name: str = ""


@router.get("/auth/status")
def status(request: Request):
    u = auth.current_user(request)
    shop = config.settings().get("shop", {})
    return {
        "user": auth.public_user(u) if u else None,
        "setup_required": auth.user_count() == 0,
        "shop": {"name": shop.get("name", ""), "logo": shop.get("logo", "")},
        "language": config.settings().get("language", "de"),
    }


@router.post("/auth/setup")
def setup(data: SetupIn, request: Request, response: Response):
    """Ersten Administrator anlegen – nur möglich, solange es keinen Benutzer gibt."""
    with _setup_lock:
        if auth.user_count() > 0:
            raise HTTPException(403, "Einrichtung bereits abgeschlossen")
        u = auth.create_user(data.username, data.password, data.display_name, "admin")
    auth.start_session(request, response, u["id"])
    return auth.public_user(u)


@router.post("/auth/login")
def login(data: LoginIn, request: Request, response: Response):
    return auth.login(request, response, data.username, data.password)


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    auth.logout(request, response)
    return {"ok": True}


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/auth/password")
def change_password(data: PasswordIn, request: Request, user=Depends(auth.require_user)):
    if not auth.verify_password(data.current, user["password_hash"]):
        raise HTTPException(400, "Aktuelles Passwort ist falsch")
    auth.check_password_rules(data.new)
    db.update("users", user["id"], {"password_hash": auth.hash_password(data.new)})
    auth.end_sessions(user["id"], keep_token=request.cookies.get(auth.COOKIE))  # andere Geräte abmelden
    return {"ok": True}


# --------------------------------------------------------------------------- Verwaltung (Admin)

class UserIn(BaseModel):
    username: Optional[str] = None
    display_name: Optional[str] = None
    role: Optional[Literal["admin", "fitter"]] = None
    active: Optional[bool] = None
    password: Optional[str] = None


def _get_user(uid: int) -> dict:
    u = db.fetch_one("SELECT * FROM users WHERE id = ?", (uid,))
    if not u:
        raise HTTPException(404, "Benutzer nicht gefunden")
    return u


def _other_active_admins(uid: int) -> int:
    return db.fetch_one(
        "SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND active = 1 AND id != ?", (uid,))["n"]


@router.get("/users")
def list_users(_admin=Depends(auth.require_admin)):
    return [auth.public_user(u) for u in db.fetch_all("SELECT * FROM users ORDER BY username COLLATE NOCASE")]


@router.post("/users")
def create_user(data: UserIn, _admin=Depends(auth.require_admin)):
    u = auth.create_user(data.username or "", data.password or "", data.display_name or "", data.role or "fitter")
    return auth.public_user(u)


@router.put("/users/{uid}")
def update_user(uid: int, data: UserIn, admin=Depends(auth.require_admin)):
    u = _get_user(uid)
    values: dict = {}
    if data.display_name is not None:
        values["display_name"] = data.display_name.strip() or u["username"]
    if data.username is not None and data.username.strip() and data.username.strip() != u["username"]:
        if db.fetch_one("SELECT id FROM users WHERE username = ? AND id != ?", (data.username.strip(), uid)):
            raise HTTPException(409, "Benutzername ist bereits vergeben")
        values["username"] = data.username.strip()
    losing_admin = (data.role is not None and data.role != "admin") or data.active is False
    if u["role"] == "admin" and losing_admin and _other_active_admins(uid) == 0:
        raise HTTPException(400, "Es muss mindestens ein aktiver Administrator bleiben")
    if data.role is not None:
        values["role"] = data.role
    if data.active is not None:
        values["active"] = 1 if data.active else 0
    if data.password:
        auth.check_password_rules(data.password)
        values["password_hash"] = auth.hash_password(data.password)
    db.update("users", uid, values)
    if data.password or data.active is False:
        auth.end_sessions(uid)
    return auth.public_user(_get_user(uid))


@router.delete("/users/{uid}")
def delete_user(uid: int, admin=Depends(auth.require_admin)):
    u = _get_user(uid)
    if u["id"] == admin["id"]:
        raise HTTPException(400, "Sie können sich nicht selbst löschen")
    if u["role"] == "admin" and _other_active_admins(uid) == 0:
        raise HTTPException(400, "Es muss mindestens ein aktiver Administrator bleiben")
    db.delete("users", uid)
    return {"ok": True}
