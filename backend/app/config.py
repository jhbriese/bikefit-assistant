"""Zentrale Pfade und Einstellungen.

Alle fachlichen Einstellungen (Messfelder, Zielbereiche, Shop-Daten) liegen als
JSON im Ordner ``config/`` und können ohne Programmierkenntnisse angepasst werden.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT_DIR / "frontend"
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = Path(os.environ.get("BIKEFIT_DATA_DIR", ROOT_DIR / "data"))
MODELS_DIR = Path(os.environ.get("BIKEFIT_MODELS_DIR", ROOT_DIR / "models"))

DB_PATH = DATA_DIR / "bikefit.sqlite3"
VIDEOS_DIR = DATA_DIR / "videos"


def ensure_dirs() -> None:
    for d in (DATA_DIR, VIDEOS_DIR, MODELS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _load_json(name: str) -> dict:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache
def settings() -> dict:
    return _load_json("settings.json")


def measurements_config() -> dict:
    # nicht gecacht: Änderungen an der Datei wirken ohne Neustart
    return _load_json("measurements.json")


def metrics_config() -> dict:
    return _load_json("metrics.json")
