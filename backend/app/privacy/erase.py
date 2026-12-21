"""Permanent deletion. Nothing is kept: database rows are overwritten (secure_delete) and the
database file is rebuilt, video folders are removed including everything derived from them."""
from __future__ import annotations

import logging
import secrets
import shutil
import time
from pathlib import Path

from .. import config, db, i18n
from ..display import hub

log = logging.getLogger(__name__)

TRASH = ".trash-"


def _remove(folder: Path) -> bool:
    """Remove a folder even if the analysis is still writing to it: rename first, so that
    nothing new can be created under the old path."""
    if folder.exists():
        trash = folder.with_name(f"{TRASH}{folder.name}-{secrets.token_hex(4)}")
        folder.rename(trash)
        folder = trash
    for _ in range(5):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return True
        time.sleep(0.3)
    return False


def remove_video_files(video_ids: list[int]) -> None:
    hub.drop_videos(set(video_ids))
    failed = [v for v in video_ids if not _remove(config.VIDEOS_DIR / str(v))]
    if failed:
        log.error("Files of deleted videos could not be removed: %s", failed)
        raise i18n.error(500, "error.delete_incomplete")


def purge_trash() -> None:
    """Finish deletions interrupted by a crash."""
    for folder in config.VIDEOS_DIR.glob(f"{TRASH}*"):
        if not _remove(folder):
            log.error("Could not remove %s", folder)


def video(video_id: int) -> None:
    remove_video_files([video_id])
    db.delete("videos", video_id)
    db.compact()


def _videos(where: str, value: int) -> list[int]:
    return [r["id"] for r in db.fetch_all(
        f"SELECT v.id FROM videos v JOIN fittings f ON f.id = v.fitting_id WHERE {where} = ?", (value,))]


def fitting(fitting_id: int) -> None:
    remove_video_files(_videos("f.id", fitting_id))
    db.delete("fittings", fitting_id)
    db.compact()


def customer_videos(customer_id: int) -> None:
    remove_video_files(_videos("f.customer_id", customer_id))
    with db.cursor() as cur:
        cur.execute("DELETE FROM videos WHERE fitting_id IN (SELECT id FROM fittings WHERE customer_id = ?)", (customer_id,))
    db.compact()


def customer_measurements(customer_id: int) -> None:
    with db.cursor() as cur:
        cur.execute("UPDATE fittings SET measurements_before = '{}', measurements_after = '{}' WHERE customer_id = ?",
                    (customer_id,))
        cur.execute(f"UPDATE customers SET {', '.join(f'{c} = NULL' for c in db.BODY_FIELDS)} WHERE id = ?", (customer_id,))
    db.compact()


def customer(customer_id: int) -> None:
    """Customer with all fittings, videos, analyses, consents and links."""
    ids = _videos("f.customer_id", customer_id)
    remove_video_files(ids)   # first the files: if this fails, the customer stays visible and can be deleted again
    db.delete("customers", customer_id)
    db.compact()
    log.info("Customer %s permanently deleted (%s videos)", customer_id, len(ids))
