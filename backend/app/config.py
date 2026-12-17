"""Zentrale Pfade und Einstellungen.

Alle fachlichen Einstellungen (Messfelder, Zielbereiche, Shop-Daten) liegen als
JSON im Konfigurationsordner und können ohne Programmierkenntnisse angepasst werden.

Umgebungsvariablen (v. a. für den Docker-Betrieb):
  BIKEFIT_DATA_DIR     Datenbank und Videos            (Standard: ./data)
  BIKEFIT_CONFIG_DIR   eigene Konfiguration            (Standard: ./config)
  BIKEFIT_MODELS_DIR   Posen-Modelle                   (Standard: ./models)
Fehlende Dateien im Konfigurationsordner werden beim Start aus ``config/``
(Standardwerte im Programm) ergänzt.
"""
from __future__ import annotations

import json
import os
import shutil
from functools import lru_cache
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT_DIR / "frontend"
DEFAULT_CONFIG_DIR = ROOT_DIR / "config"
CONFIG_DIR = Path(os.environ.get("BIKEFIT_CONFIG_DIR", DEFAULT_CONFIG_DIR))
ASSETS_DIR = CONFIG_DIR / "assets"   # eigenes Logo etc., erreichbar unter /custom/
DATA_DIR = Path(os.environ.get("BIKEFIT_DATA_DIR", ROOT_DIR / "data"))
MODELS_DIR = Path(os.environ.get("BIKEFIT_MODELS_DIR", ROOT_DIR / "models"))

DB_PATH = DATA_DIR / "bikefit.sqlite3"
VIDEOS_DIR = DATA_DIR / "videos"


def ensure_dirs() -> None:
    for d in (DATA_DIR, VIDEOS_DIR, MODELS_DIR, CONFIG_DIR, ASSETS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    if CONFIG_DIR.resolve() != DEFAULT_CONFIG_DIR.resolve():
        for src in DEFAULT_CONFIG_DIR.glob("*.json"):
            dst = CONFIG_DIR / src.name
            if not dst.exists():
                shutil.copy(src, dst)


def _load_json(name: str) -> dict:
    path = CONFIG_DIR / name
    if not path.exists():
        path = DEFAULT_CONFIG_DIR / name
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache
def settings() -> dict:
    return _load_json("settings.json")


def measurements_config() -> dict:
    # nicht gecacht: Änderungen an der Datei wirken ohne Neustart
    return _load_json("measurements.json")


def metrics_config() -> dict:
    return _load_json("metrics.json")
