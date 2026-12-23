"""SQLite storage (standard library, no additional dependency)."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from . import config

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name TEXT NOT NULL DEFAULT '',
    last_name TEXT NOT NULL DEFAULT '',
    email TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    birth_year INTEGER,
    height_cm REAL,
    inseam_cm REAL,
    weight_kg REAL,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fittings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    fitter TEXT DEFAULT '',
    bike_brand TEXT DEFAULT '',
    bike_model TEXT DEFAULT '',
    bike_size TEXT DEFAULT '',
    bike_type TEXT DEFAULT '',
    goals TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    recommendations TEXT DEFAULT '',
    measurements_before TEXT NOT NULL DEFAULT '{}',
    measurements_after TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fitting_id INTEGER NOT NULL REFERENCES fittings(id) ON DELETE CASCADE,
    step INTEGER NOT NULL DEFAULT 0,
    label TEXT NOT NULL DEFAULT '',
    view TEXT NOT NULL DEFAULT 'side',
    notes TEXT DEFAULT '',
    original_name TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'queued',
    progress REAL NOT NULL DEFAULT 0,
    error TEXT DEFAULT '',
    fps REAL,
    width INTEGER,
    height INTEGER,
    frame_count INTEGER,
    duration REAL,
    side TEXT,
    side_override TEXT,
    report_frame INTEGER,
    summary TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS consents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    signed_on TEXT NOT NULL,
    method TEXT NOT NULL,
    signed_by TEXT NOT NULL DEFAULT '',
    recorded_by TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL,
    choices TEXT NOT NULL,
    wording TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS consents_customer ON consents(customer_id, id);

CREATE TABLE IF NOT EXISTS consent_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    on_site INTEGER NOT NULL DEFAULT 0,
    sent_to TEXT NOT NULL DEFAULT '',
    sent_at TEXT,
    answered_at TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'fitter',
    active INTEGER NOT NULL DEFAULT 1,
    last_login TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    user_agent TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS displays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    key_hint TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    last_seen TEXT
);
"""

# Body measurements taken with SMARTfit (body height, inseam and weight are part of the personal data)
BODY_FIELDS = ("sternum_height_cm", "arm_length_cm", "lower_leg_cm", "hip_height_cm", "knee_height_cm", "ankle_height_cm",
               "upper_arm_cm", "forearm_cm", "shoulder_width_cm", "sit_bone_mm")
# Columns added after version 1.0: (table, column, definition)
NEW_COLUMNS = [("videos", "view", "TEXT NOT NULL DEFAULT 'side'"), ("consents", "mailed_to", "TEXT NOT NULL DEFAULT ''"),
               ("consents", "mailed_at", "TEXT"), *(("customers", c, "REAL") for c in BODY_FIELDS)]

JSON_FIELDS = {"measurements_before", "measurements_after", "summary"}


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA secure_delete = ON")   # overwrite deleted data instead of just releasing it
    return con


_con: sqlite3.Connection | None = None


def init() -> None:
    global _con
    config.ensure_dirs()
    _con = _connect()
    with _lock:
        # one transaction instead of many single writes (faster on FUSE/network drives)
        _con.executescript(f"BEGIN;\n{SCHEMA}\nCOMMIT;")
        for table, column, definition in NEW_COLUMNS:
            if column not in {r["name"] for r in _con.execute(f"PRAGMA table_info({table})")}:
                _con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        _con.commit()
    if fetch_one("PRAGMA user_version")["user_version"] < 1:
        compact()   # remove remains of data deleted by versions without secure_delete
        with cursor() as cur:
            cur.execute("PRAGMA user_version = 1")


def compact() -> None:
    """Rebuild the database file so that no remains of deleted data are left in it."""
    with _lock:
        _con.commit()
        _con.execute("VACUUM")


@contextmanager
def cursor() -> Iterator[sqlite3.Cursor]:
    assert _con is not None, "db.init() has not been called"
    with _lock:
        cur = _con.cursor()
        try:
            yield cur
            _con.commit()
        except Exception:
            _con.rollback()
            raise
        finally:
            cur.close()


def _row(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    for k in JSON_FIELDS & d.keys():
        try:
            d[k] = json.loads(d[k] or "{}")
        except json.JSONDecodeError:
            d[k] = {}
    return d


def fetch_one(sql: str, params: tuple = ()) -> dict | None:
    with cursor() as cur:
        return _row(cur.execute(sql, params).fetchone())


def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    with cursor() as cur:
        return [_row(r) for r in cur.execute(sql, params).fetchall()]


def insert(table: str, values: dict[str, Any]) -> int:
    values = _encode(values)
    cols = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    with cursor() as cur:
        cur.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(values.values()))
        return int(cur.lastrowid)


def update(table: str, row_id: int, values: dict[str, Any]) -> None:
    if not values:
        return
    values = _encode(values)
    sets = ", ".join(f"{k} = ?" for k in values)
    with cursor() as cur:
        cur.execute(f"UPDATE {table} SET {sets} WHERE id = ?", (*values.values(), row_id))


def delete(table: str, row_id: int) -> None:
    with cursor() as cur:
        cur.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))


def _encode(values: dict[str, Any]) -> dict[str, Any]:
    return {k: (json.dumps(v, ensure_ascii=False) if k in JSON_FIELDS else v) for k, v in values.items()}
