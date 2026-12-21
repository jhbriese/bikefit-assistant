"""Background processing: analyse videos one after the other (one CPU-intensive task at a time)."""
from __future__ import annotations

import logging
import queue
import threading
import time

from . import db
from .analysis import pipeline

log = logging.getLogger(__name__)

_queue: "queue.Queue[int]" = queue.Queue()
_thread: threading.Thread | None = None


def enqueue(video_id: int) -> None:
    db.update("videos", video_id, {"status": "queued", "progress": 0, "error": ""})
    _queue.put(video_id)


def start() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    # resume jobs interrupted by a restart
    for row in db.fetch_all("SELECT id FROM videos WHERE status IN ('queued', 'processing') ORDER BY id"):
        _queue.put(row["id"])
    _thread = threading.Thread(target=_run, name="video-worker", daemon=True)
    _thread.start()


def _run() -> None:
    while True:
        vid = _queue.get()
        if not db.fetch_one("SELECT id FROM videos WHERE id = ?", (vid,)):
            continue  # deleted in the meantime
        log.info("Analysing video %s", vid)
        db.update("videos", vid, {"status": "processing", "progress": 0, "error": ""})
        last = [0.0]

        def progress(p: float) -> None:
            if not db.fetch_one("SELECT id FROM videos WHERE id = ?", (vid,)):
                raise RuntimeError("video deleted during the analysis")
            now = time.monotonic()
            if p >= 1.0 or now - last[0] > 0.5:
                last[0] = now
                db.update("videos", vid, {"progress": round(p, 3)})

        try:
            pipeline.process_video(vid, progress)
            db.update("videos", vid, {"status": "done", "progress": 1.0})
            log.info("Video %s done", vid)
        except Exception as exc:  # noqa: BLE001
            if db.fetch_one("SELECT id FROM videos WHERE id = ?", (vid,)):
                log.exception("Analysis of video %s failed", vid)
                db.update("videos", vid, {"status": "error", "error": str(exc)[:500]})
