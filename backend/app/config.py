"""Central paths and settings.

Domain settings (shop data, measurement fields, target ranges, analysis) are stored as
JSON in the config folder. They are edited on the settings page of the app
(administrators only) but can also be changed directly.

Environment variables (mainly for Docker):
  BIKEFIT_DATA_DIR     database and videos             (default: ./data)
  BIKEFIT_CONFIG_DIR   own configuration               (default: ./data/config)
  BIKEFIT_MODELS_DIR   pose models                     (default: ./models)
Files missing in the config folder are added at startup from ``config/``
(defaults shipped with the program).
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
ASSETS_DIR = CONFIG_DIR / "assets"   # own logo, own CSS files; served under /custom/
CUSTOM_CSS_DIR = ASSETS_DIR / "css"
LOCALES_DIR = ROOT_DIR / "locales"            # supplied language packs (.po)
CUSTOM_LOCALES_DIR = CONFIG_DIR / "locales"   # customised texts and added languages
MODELS_DIR = Path(os.environ.get("BIKEFIT_MODELS_DIR", ROOT_DIR / "models"))

DB_PATH = DATA_DIR / "bikefit.sqlite3"
VIDEOS_DIR = DATA_DIR / "videos"

POSE_MODELS = ("lite", "full", "heavy")

_lock = threading.Lock()
_settings_cache: dict | None = None


def ensure_dirs() -> None:
    for d in (DATA_DIR, VIDEOS_DIR, MODELS_DIR, CONFIG_DIR, ASSETS_DIR, CUSTOM_LOCALES_DIR):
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
    """Write a config file atomically."""
    global _settings_cache
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    path = CONFIG_DIR / name
    tmp = path.with_suffix(".tmp")
    with _lock:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
        if name == "settings.json":
            _settings_cache = None


def secret(name: str) -> str:
    """Value from ``secrets.json`` (never returned by the API)."""
    try:
        return json.loads((CONFIG_DIR / "secrets.json").read_text(encoding="utf-8")).get(name, "")
    except (OSError, ValueError):
        return ""


def write_secret(name: str, value: str) -> None:
    path = CONFIG_DIR / "secrets.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data[name] = value
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    tmp.replace(path)


def settings() -> dict:
    global _settings_cache
    with _lock:
        if _settings_cache is None:
            data = _load_json("settings.json")
            # add new defaults if the own file is older
            defaults = _load_json("settings.json", default=True)
            for k, v in defaults.items():
                if isinstance(v, dict):
                    data[k] = {**v, **data.get(k, {})}
                else:
                    data.setdefault(k, v)
            _settings_cache = data
        return _settings_cache


def measurements_config(default: bool = False) -> dict:
    """SMARTfit fields. Fields marked ``fixed`` are needed by the SMARTfit report import: they
    cannot be removed and are added to older files (with their group, if that is missing too)."""
    data = _load_json("measurements.json", default)
    if default or not all(g.get("key") for g in data["groups"]):   # files of version 1 are migrated first
        return data
    known = {f["key"] for g in data["groups"] for f in g["fields"]}
    groups = {g["key"]: g for g in data["groups"]}
    for dg in _load_json("measurements.json", default=True)["groups"]:
        missing = [f for f in dg["fields"] if f.get("fixed") and f["key"] not in known]
        if not missing:
            continue
        if dg["key"] in groups:
            groups[dg["key"]]["fields"] += missing
        else:
            data["groups"].insert(0, {**dg, "fields": missing})
    return data


def fixed_fields() -> dict[str, dict]:
    """Supplied fields that cannot be removed or changed except for their name {key: field}."""
    return {f["key"]: f for g in measurements_config(default=True)["groups"] for f in g["fields"] if f.get("fixed")}


def metrics_config(default: bool = False) -> dict:
    """Metrics (order, visibility) and bike type profiles with target ranges.

    Older files had only one target range per metric and no profiles – in that case the
    default profiles are used (until the settings are saved again).
    """
    data = _load_json("metrics.json", default)
    if not data.get("profiles"):
        data["profiles"] = _load_json("metrics.json", default=True)["profiles"]
    for m in data.setdefault("metrics", []):
        m.pop("target", None)
    # metrics added by newer versions
    known = {m["key"] for m in data["metrics"]}
    data["metrics"] += [m for m in _load_json("metrics.json", default=True)["metrics"] if m["key"] not in known]
    return data
