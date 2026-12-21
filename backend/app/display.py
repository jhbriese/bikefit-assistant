"""Display PC: shows the analysis currently controlled by a tablet/analysis PC.

- Every display has its own API key (stored in the DB only as SHA-256 hash).
- The controlling client sends its state (videos, frame, playback) to the server,
  which distributes it to all open pages of this display via server-sent events.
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
    """Current state per display and open connections (queues of the SSE streams)."""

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

    def drop_videos(self, video_ids: set[int]) -> None:
        """Deleted videos must disappear from all displays."""
        with self._lock:
            hit = [d for d, s in self._states.items() if any(v["id"] in video_ids for v in s.get("videos", []))]
        for did in hit:
            self.publish(did, dict(IDLE))

    def kick(self, did: int) -> None:
        """Display was deleted or got a new key: close its connections."""
        with self._lock:
            subs = list(self._subs.get(did, ()))
            self._states.pop(did, None)
        for loop, q in subs:
            loop.call_soon_threadsafe(_put, q, ("revoked", {}))


def _put(q: asyncio.Queue, item) -> None:
    try:
        q.put_nowait(item)
    except asyncio.QueueFull:  # slow receiver: drop the oldest state
        try:
            q.get_nowait()
        except asyncio.QueueEmpty:
            pass
        q.put_nowait(item)


hub = Hub()
