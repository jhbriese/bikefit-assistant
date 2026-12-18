"""Einstellungen für Administratoren: Allgemein (Shop, Logo, Sprache, CSS) und Fitting
(SMARTfit-Felder, Kennwerte & Zielbereiche, Analyse-Modell)."""
from __future__ import annotations

import copy
import re
import time
from typing import Literal, Optional, Union

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .. import auth, config
from ..analysis.angles import METRIC_KEYS

router = APIRouter(prefix="/api/admin", dependencies=[Depends(auth.require_admin)])

LOGO_TYPES = {".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".webp": "webp", ".svg": "svg"}
LOGO_MAX = 2 * 1024 * 1024
CSS_FILES = ("theme.css", "report.css")
CSS_MAX = 200 * 1024

Text = Union[str, dict[str, str]]   # einsprachig oder {"de": ..., "en": ...}


def _clean_text(v: Text | None) -> dict[str, str]:
    if v is None:
        return {}
    if isinstance(v, str):
        return {"de": v.strip()} if v.strip() else {}
    return {k: s.strip() for k, s in v.items() if k in config.LANGUAGES and s and s.strip()}


# --------------------------------------------------------------------------- Übersicht

@router.get("/settings")
def get_settings():
    s = config.settings()
    return {
        "language": s.get("language", "de"),
        "shop": s.get("shop", {}),
        "pose_model": s.get("pose", {}).get("model", "full"),
        "measurements": config.measurements_config(),
        "metrics": config.metrics_config(),
        "metric_keys": METRIC_KEYS,
        "css": {name: (config.CUSTOM_CSS_DIR / name).exists() for name in CSS_FILES},
    }


# --------------------------------------------------------------------------- Allgemein

class ShopIn(BaseModel):
    name: str = Field("", max_length=200)
    address: str = Field("", max_length=300)
    phone: str = Field("", max_length=100)
    email: str = Field("", max_length=200)
    website: str = Field("", max_length=200)


class GeneralIn(BaseModel):
    shop: ShopIn
    language: Literal["de", "en"] = "de"


def _save_settings(update) -> dict:
    data = copy.deepcopy(config.settings())
    update(data)
    config.write_json("settings.json", data)
    return get_settings()


@router.put("/settings/general")
def save_general(data: GeneralIn):
    def upd(s):
        s["shop"] = {**s.get("shop", {}), **data.shop.model_dump()}
        s["language"] = data.language
    return _save_settings(upd)


@router.post("/logo")
def upload_logo(file: UploadFile = File(...)):
    ext = "." + (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in LOGO_TYPES:
        raise HTTPException(400, "Dateityp nicht erlaubt (PNG, JPG, WebP oder SVG)")
    content = file.file.read(LOGO_MAX + 1)
    if len(content) > LOGO_MAX:
        raise HTTPException(400, "Datei zu groß (max. 2 MB)")
    config.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for old in config.ASSETS_DIR.glob("logo.*"):
        old.unlink(missing_ok=True)
    name = f"logo.{LOGO_TYPES[ext]}"
    (config.ASSETS_DIR / name).write_bytes(content)
    # Versionsparameter, damit Browser das neue Logo sofort laden
    return _save_settings(lambda s: s["shop"].__setitem__("logo", f"custom/{name}?v={int(time.time())}"))


@router.delete("/logo")
def reset_logo():
    for old in config.ASSETS_DIR.glob("logo.*"):
        old.unlink(missing_ok=True)
    default = config._load_json("settings.json", default=True)["shop"]["logo"]
    return _save_settings(lambda s: s["shop"].__setitem__("logo", default))


def _css_name(name: str) -> str:
    if name not in CSS_FILES:
        raise HTTPException(404, "Unbekannte CSS-Datei")
    return name


@router.get("/css/{name}")
def get_css(name: str):
    name = _css_name(name)
    custom = config.CUSTOM_CSS_DIR / name
    default = (config.FRONTEND_DIR / "css" / name).read_text(encoding="utf-8")
    return {
        "name": name,
        "custom": custom.exists(),
        "content": custom.read_text(encoding="utf-8") if custom.exists() else default,
        "default": default,
    }


class CssIn(BaseModel):
    content: str


@router.put("/css/{name}")
def save_css(name: str, data: CssIn):
    name = _css_name(name)
    if len(data.content.encode()) > CSS_MAX:
        raise HTTPException(400, "Datei zu groß (max. 200 KB)")
    config.CUSTOM_CSS_DIR.mkdir(parents=True, exist_ok=True)
    (config.CUSTOM_CSS_DIR / name).write_text(data.content, encoding="utf-8")
    return get_css(name)


@router.delete("/css/{name}")
def reset_css(name: str):
    name = _css_name(name)
    (config.CUSTOM_CSS_DIR / name).unlink(missing_ok=True)
    return get_css(name)


# --------------------------------------------------------------------------- Fitting

class MeasureFieldIn(BaseModel):
    key: Optional[str] = None
    label: Text
    unit: str = Field("", max_length=20)
    type: Literal["number", "text"] = "number"


class MeasureGroupIn(BaseModel):
    label: Text
    fields: list[MeasureFieldIn]


class MetricIn(BaseModel):
    key: str
    label: Text
    help: Optional[Text] = None
    hidden: bool = False


class ProfileIn(BaseModel):
    """Radtyp mit eigenen Zielbereichen (z. B. Rennrad, Triathlon)."""
    key: Optional[str] = None
    label: Text
    notes: Optional[Text] = None
    targets: dict[str, Optional[list[Optional[float]]]] = Field(default_factory=dict)


class FittingIn(BaseModel):
    pose_model: Literal["lite", "full", "heavy"]
    measurements: list[MeasureGroupIn]
    metrics: list[MetricIn]
    profiles: list[ProfileIn] = Field(min_length=1, max_length=30)


def _slug(text: str) -> str:
    t = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")
    return t[:40] or "feld"


@router.put("/settings/fitting")
def save_fitting(data: FittingIn):
    # SMARTfit-Felder: bestehende Schlüssel behalten (sonst gehen gespeicherte Werte verloren),
    # neue Felder bekommen einen Schlüssel aus der Beschriftung.
    used: set[str] = set()
    groups = []
    for g in data.measurements:
        fields = []
        for f in g.fields:
            label = _clean_text(f.label)
            if not label:
                continue
            key = (f.key or "").strip()
            if key:
                if not re.fullmatch(r"[a-z0-9_]{1,60}", key):
                    raise HTTPException(400, "Ungültige Eingabe")
                if key in used:
                    raise HTTPException(400, "Doppelter Feldschlüssel")
            else:
                base = _slug(label.get("de") or label.get("en") or "feld")
                key, n = base, 2
                while key in used:
                    key, n = f"{base}_{n}", n + 1
            used.add(key)
            field = {"key": key, "label": label, "unit": f.unit.strip()}
            if f.type == "text":
                field["type"] = "text"
            fields.append(field)
        label = _clean_text(g.label)
        if label or fields:
            groups.append({"label": label, "fields": fields})

    metrics, seen = [], set()
    for m in data.metrics:
        if m.key not in METRIC_KEYS or m.key in seen:
            raise HTTPException(400, "Unbekannter Kennwert")
        seen.add(m.key)
        entry = {"key": m.key, "label": _clean_text(m.label)}
        if _clean_text(m.help):
            entry["help"] = _clean_text(m.help)
        if m.hidden:
            entry["hidden"] = True
        metrics.append(entry)
    # nicht übermittelte Kennwerte aus den Standardwerten ergänzen
    for d in config.metrics_config(default=True)["metrics"]:
        if d["key"] not in seen:
            metrics.append(d)

    config.write_json("measurements.json", {"groups": groups})
    config.write_json("metrics.json", {"metrics": metrics, "profiles": _profiles(data.profiles)})
    return _save_settings(lambda s: s.setdefault("pose", {}).__setitem__("model", data.pose_model))


def _profiles(items: list[ProfileIn]) -> list[dict]:
    """Radtypen prüfen. Bestehende Schlüssel bleiben (Fittings speichern den Schlüssel)."""
    out, used = [], set()
    for p in items:
        label = _clean_text(p.label)
        if not label:
            raise HTTPException(400, "Radtyp ohne Bezeichnung")
        key = (p.key or "").strip()
        if key:
            if not re.fullmatch(r"[a-z0-9_]{1,60}", key) or key in used:
                raise HTTPException(400, "Ungültige Eingabe")
        else:
            base = _slug(label.get("de") or label.get("en") or "radtyp")
            key, n = base, 2
            while key in used:
                key, n = f"{base}_{n}", n + 1
        used.add(key)
        targets = {}
        for mk, tg in p.targets.items():
            if mk not in METRIC_KEYS:
                raise HTTPException(400, "Unbekannter Kennwert")
            if not tg or all(v is None for v in tg):
                continue
            if len(tg) != 2 or None in tg:
                raise HTTPException(400, "Zielbereich unvollständig")
            if tg[0] >= tg[1]:
                raise HTTPException(400, "Zielbereich: Minimum muss kleiner als Maximum sein")
            targets[mk] = [tg[0], tg[1]]
        entry = {"key": key, "label": label, "targets": targets}
        notes = _clean_text(p.notes)
        if any(len(v) > 5000 for v in notes.values()):
            raise HTTPException(400, "Ungültige Eingabe")
        if notes:
            entry["notes"] = notes
        out.append(entry)
    return out


@router.post("/settings/fitting/reset")
def reset_fitting():
    """SMARTfit-Felder und Kennwerte auf die Standardwerte zurücksetzen."""
    config.write_json("measurements.json", config.measurements_config(default=True))
    config.write_json("metrics.json", config.metrics_config(default=True))
    return get_settings()
