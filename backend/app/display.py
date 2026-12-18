"""Display-PC: zeigt die Analyse an, die ein Tablet/Analyse-PC gerade steuert.

- Jedes Display hat einen eigenen API-Key (in der DB nur als SHA-256-Hash).
- Der steuernde Client schickt seinen Zustand (Videos, Bild, Wiedergabe) an den Server,
  der ihn per Server-Sent Events an alle offenen Seiten dieses Displays verteilt.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
import threading
import time

from . import db

KEY_PREFIX = "bfd_"
COOKIE = "bikefit_display"
IDLE = {"mode": "idle", "videos": [], "playing": False, "rate": 0.5, "overlay": True}


def new_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(24)


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def find_by_key(key: str | None) -> dict | None:
    if not key or not key.startswith(KEY_PREFIX) or len(key) > 100:
        return None
    h = key_hash(key)
    row = db.fetch_one("SELECT * FROM displays WHERE key_hash = ?", (h,))
    return row if row and hmac.compare_digest(row["key_hash"], h) else None


def public(d: dict) -> dict:
    return {
        "id": d["id"], "name": d["name"], "key_hint": d["key_hint"], "created_at": d["created_at"],
        "last_seen": d["last_seen"], "online": hub.online(d["id"]),
    }


class Hub:
    """Aktueller Zustand je Display und offene Verbindungen (Queues der SSE-Streams)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[int, dict] = {}
        self._subs: dict[int, set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._seq = 0

    def state(self, did: int) -> dict:
        with self._lock:
            return self._states.get(did) or {**IDLE, "seq": 0}

    def video_ids(self, did: int) -> set[int]:
        return {v["id"] for v in self.state(did).get("videos", [])}

    def online(self, did: int) -> bool:
        with self._lock:
            return bool(self._subs.get(did))

    def subscribe(self, did: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=20)
        with self._lock:
            self._subs.setdefault(did, set()).add((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, did: int, q: asyncio.Queue) -> None:
        with self._lock:
            subs = self._subs.get(did, set())
            for item in [s for s in subs if s[1] is q]:
                subs.discard(item)

    def publish(self, did: int, state: dict) -> dict:
        with self._lock:
            self._seq += 1
            state = {**state, "seq": self._seq, "server_time": time.time()}
            self._states[did] = state
            subs = list(self._subs.get(did, ()))
        for loop, q in subs:
            loop.call_soon_threadsafe(_put, q, ("state", state))
        return state

    def kick(self, did: int) -> None:
        """Display wurde gelöscht oder hat einen neuen Schlüssel: Verbindungen beenden."""
        with self._lock:
            subs = list(self._subs.get(did, ()))
            self._states.pop(did, None)
        for loop, q in subs:
            loop.call_soon_threadsafe(_put, q, ("revoked", {}))


def _put(q: asyncio.Queue, item) -> None:
    try:
        q.put_nowait(item)
    except asyncio.QueueFull:  # langsamer Empfänger: ältesten Zustand verwerfen
        try:
            q.get_nowait()
        except asyncio.QueueEmpty:
            pass
        q.put_nowait(item)


hub = Hub()
