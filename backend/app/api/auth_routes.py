"""API for sign-in and user management."""
from __future__ import annotations

import threading
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from .. import auth, config, db, i18n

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
        "language": i18n.default_lang(),
        "languages": i18n.languages(),
    }


@router.get("/i18n/{code}")
def ui_texts(code: str):
    """Texts of the user interface; public because the sign-in page needs them."""
    return {**i18n.language(code), "messages": i18n.messages(code)}


@router.post("/auth/setup")
def setup(data: SetupIn, request: Request, response: Response):
    """Create the first administrator – only possible while there are no users."""
    with _setup_lock:
        if auth.user_count() > 0:
            raise i18n.error(403, "error.setup_done")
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
        raise i18n.error(400, "error.password_wrong")
    auth.check_password_rules(data.new)
    db.update("users", user["id"], {"password_hash": auth.hash_password(data.new)})
    auth.end_sessions(user["id"], keep_token=request.cookies.get(auth.COOKIE))  # sign out other devices
    return {"ok": True}


# --------------------------------------------------------------------------- administration (admin)

class UserIn(BaseModel):
    username: Optional[str] = None
    display_name: Optional[str] = None
    role: Optional[Literal["admin", "fitter"]] = None
    active: Optional[bool] = None
    password: Optional[str] = None


def _get_user(uid: int) -> dict:
    u = db.fetch_one("SELECT * FROM users WHERE id = ?", (uid,))
    if not u:
        raise i18n.error(404, "error.user_not_found")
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
            raise i18n.error(409, "error.username_taken")
        values["username"] = data.username.strip()
    losing_admin = (data.role is not None and data.role != "admin") or data.active is False
    if u["role"] == "admin" and losing_admin and _other_active_admins(uid) == 0:
        raise i18n.error(400, "error.last_admin")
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
        raise i18n.error(400, "error.delete_self")
    if u["role"] == "admin" and _other_active_admins(uid) == 0:
        raise i18n.error(400, "error.last_admin")
    db.delete("users", uid)
    return {"ok": True}
