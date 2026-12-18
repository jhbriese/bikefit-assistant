"""API für Display-PCs.

/api/display/...        das Display selbst (angemeldet per API-Key -> Cookie)
/api/displays/...       Tablet/Analyse-PC: Displays auflisten und steuern (Benutzer-Anmeldung)
/api/admin/displays/... Displays anlegen, Schlüssel erneuern, löschen (nur Admins)
"""
from __future__ import annotations

import asyncio
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import auth, config, db
from ..display import COOKIE, find_by_key, hub, key_hash, new_key, public
from . import routes as data

display_router = APIRouter(prefix="/api/display")
control_router = APIRouter(prefix="/api/displays", dependencies=[Depends(auth.require_user)])
admin_router = APIRouter(prefix="/api/admin/displays", dependencies=[Depends(auth.require_admin)])

KEEPALIVE = 15  # Sekunden – hält die Verbindung durch Proxys (Nginx Proxy Manager) offen


# --------------------------------------------------------------------------- Display selbst

def require_display(request: Request) -> dict:
    d = find_by_key(request.cookies.get(COOKIE))
    if not d:
        raise HTTPException(401, "Display-Schlüssel ungültig")
    return d


class KeyIn(BaseModel):
    key: str


@display_router.post("/login")
def display_login(data: KeyIn, request: Request, response: Response):
    ip = request.client.host if request.client else "?"
    rk = f"display|{ip}"
    if auth._too_many(rk):
        raise HTTPException(429, "Zu viele Fehlversuche – bitte in einigen Minuten erneut versuchen")
    d = find_by_key(data.key.strip())
    if not d:
        auth._register_failure(rk)
        raise HTTPException(401, "Display-Schlüssel ungültig")
    auth._clear_failures(rk)
    response.set_cookie(COOKIE, data.key.strip(), max_age=400 * 86400, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/api/display")
    db.update("displays", d["id"], {"last_seen": db.now()})
    return {"id": d["id"], "name": d["name"]}


@display_router.post("/logout")
def display_logout(response: Response):
    response.delete_cookie(COOKIE, path="/api/display")
    return {"ok": True}


@display_router.get("/me")
def display_me(d: dict = Depends(require_display)):
    shop = config.settings().get("shop", {})
    return {"id": d["id"], "name": d["name"], "shop": {"name": shop.get("name", ""), "logo": shop.get("logo", "")}}


@display_router.get("/stream")
async def display_stream(request: Request, d: dict = Depends(require_display)):
    did = d["id"]
    db.update("displays", did, {"last_seen": db.now()})

    async def events():
        q = hub.subscribe(did)
        try:
            yield _sse("state", hub.state(did))
            while True:
                try:
                    kind, payload = await asyncio.wait_for(q.get(), KEEPALIVE)
                except asyncio.TimeoutError:
                    if await request.is_disconnected():
                        break
                    yield ": ping\n\n"
                    continue
                yield _sse(kind, payload)
                if kind == "revoked":
                    break
        finally:
            hub.unsubscribe(did, q)

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no",  # Nginx: nicht puffern
    })


def _sse(kind: str, payload: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


def _allowed(d: dict, vid: int) -> None:
    """Ein Display darf nur die Videos lesen, die gerade darauf gezeigt werden."""
    if vid not in hub.video_ids(d["id"]):
        raise HTTPException(403, "Video wird auf diesem Display nicht gezeigt")


@display_router.get("/videos/{vid}")
def display_video(vid: int, d: dict = Depends(require_display)):
    _allowed(d, vid)
    v = data._get("videos", vid)
    return {k: v[k] for k in ("id", "label", "notes", "fps", "width", "height", "frame_count", "side", "status")}


@display_router.get("/videos/{vid}/{name}")
def display_video_file(vid: int, name: Literal["video.mp4", "pose.json", "analysis.json"],
                       d: dict = Depends(require_display)):
    _allowed(d, vid)
    media = {"video.mp4": "video/mp4", "pose.json": "application/json", "analysis.json": "application/json"}[name]
    return data._file(vid, name, media)


# --------------------------------------------------------------------------- Steuerung (Tablet/PC)

class CastVideo(BaseModel):
    id: int
    frame: int = 0
    t: float = 0
    rev: int = 0


class CastState(BaseModel):
    mode: Literal["idle", "video", "compare"]
    videos: list[CastVideo] = Field(default_factory=list, max_length=4)
    playing: bool = False
    rate: float = Field(0.5, gt=0, le=4)
    overlay: bool = True


def _display(did: int) -> dict:
    d = db.fetch_one("SELECT * FROM displays WHERE id = ?", (did,))
    if not d:
        raise HTTPException(404, "Nicht gefunden")
    return d


@control_router.get("")
def list_displays():
    return [public(d) for d in db.fetch_all("SELECT * FROM displays ORDER BY name COLLATE NOCASE")]


@control_router.put("/{did}/state")
def set_state(did: int, state: CastState, request: Request):
    _display(did)
    if state.mode == "idle":
        state.videos = []
    for v in state.videos:
        row = db.fetch_one("SELECT status FROM videos WHERE id = ?", (v.id,))
        if not row or row["status"] != "done":
            raise HTTPException(400, "Video ist nicht analysiert")
    out = hub.publish(did, {**state.model_dump(), "by": request.state.user["display_name"]})
    return {"seq": out["seq"], "online": hub.online(did)}


# --------------------------------------------------------------------------- Verwaltung (Admin)

class DisplayIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


def _with_key(did: int) -> dict:
    key = new_key()
    db.update("displays", did, {"key_hash": key_hash(key), "key_hint": key[:8] + "…"})
    return {"display": public(_display(did)), "key": key}


@admin_router.get("")
def admin_list():
    return list_displays()


@admin_router.post("")
def admin_create(data_in: DisplayIn):
    key = new_key()
    did = db.insert("displays", {"name": data_in.name.strip(), "key_hash": key_hash(key),
                                 "key_hint": key[:8] + "…", "created_at": db.now()})
    return {"display": public(_display(did)), "key": key}


@admin_router.put("/{did}")
def admin_rename(did: int, data_in: DisplayIn):
    _display(did)
    db.update("displays", did, {"name": data_in.name.strip()})
    return public(_display(did))


@admin_router.post("/{did}/key")
def admin_new_key(did: int):
    _display(did)
    out = _with_key(did)
    hub.kick(did)
    return out


@admin_router.delete("/{did}")
def admin_delete(did: int):
    _display(did)
    db.delete("displays", did)
    hub.kick(did)
    return {"ok": True}
