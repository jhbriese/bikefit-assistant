"""Zentrale Pfade und Einstellungen.

Fachliche Einstellungen (Shop-Daten, Messfelder, Zielbereiche, Analyse) liegen als
JSON im Konfigurationsordner. Sie werden über die Einstellungsseite der App
(nur Administratoren) bearbeitet, können aber auch direkt geändert werden.

Umgebungsvariablen (v. a. für den Docker-Betrieb):
  BIKEFIT_DATA_DIR     Datenbank und Videos            (Standard: ./data)
  BIKEFIT_CONFIG_DIR   eigene Konfiguration            (Standard: ./data/config)
  BIKEFIT_MODELS_DIR   Posen-Modelle                   (Standard: ./models)
Fehlende Dateien im Konfigurationsordner werden beim Start aus ``config/``
(Standardwerte im Programm) ergänzt.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT_DIR / "frontend"
DEFAULT_CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = Path(os.environ.get("BIKEFIT_DATA_DIR", ROOT_DIR / "data"))
CONFIG_DIR = Path(os.environ.get("BIKEFIT_CONFIG_DIR", DATA_DIR / "config"))
ASSETS_DIR = CONFIG_DIR / "assets"   # eigenes Logo, eigene CSS-Dateien; erreichbar unter /custom/
CUSTOM_CSS_DIR = ASSETS_DIR / "css"
MODELS_DIR = Path(os.environ.get("BIKEFIT_MODELS_DIR", ROOT_DIR / "models"))

DB_PATH = DATA_DIR / "bikefit.sqlite3"
VIDEOS_DIR = DATA_DIR / "videos"

LANGUAGES = ("de", "en")
POSE_MODELS = ("lite", "full", "heavy")

_lock = threading.Lock()
_settings_cache: dict | None = None


def ensure_dirs() -> None:
    for d in (DATA_DIR, VIDEOS_DIR, MODELS_DIR, CONFIG_DIR, ASSETS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    if CONFIG_DIR.resolve() != DEFAULT_CONFIG_DIR.resolve():
        for src in DEFAULT_CONFIG_DIR.glob("*.json"):
            dst = CONFIG_DIR / src.name
            if not dst.exists():
                shutil.copy(src, dst)


def _load_json(name: str, default: bool = False) -> dict:
    path = CONFIG_DIR / name
    if default or not path.exists():
        path = DEFAULT_CONFIG_DIR / name
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(name: str, data: dict) -> None:
    """Konfigurationsdatei atomar schreiben."""
    global _settings_cache
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    path = CONFIG_DIR / name
    tmp = path.with_suffix(".tmp")
    with _lock:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
        if name == "settings.json":
            _settings_cache = None


def settings() -> dict:
    global _settings_cache
    with _lock:
        if _settings_cache is None:
            data = _load_json("settings.json")
            # neue Standardwerte ergänzen, falls die eigene Datei älter ist
            defaults = _load_json("settings.json", default=True)
            for k, v in defaults.items():
                if isinstance(v, dict):
                    data[k] = {**v, **data.get(k, {})}
                else:
                    data.setdefault(k, v)
            _settings_cache = data
        return _settings_cache


def measurements_config(default: bool = False) -> dict:
    return _load_json("measurements.json", default)


def metrics_config(default: bool = False) -> dict:
    """Kennwerte (Bezeichnung, Sichtbarkeit) und Radtyp-Profile mit Zielbereichen.

    Ältere Dateien hatten nur einen Zielbereich je Kennwert und keine Profile – dann werden
    die Standardprofile verwendet (bis zum nächsten Speichern in den Einstellungen).
    """
    data = _load_json("metrics.json", default)
    if not data.get("profiles"):
        data["profiles"] = _load_json("metrics.json", default=True)["profiles"]
    for m in data.get("metrics", []):
        m.pop("target", None)
    return data
