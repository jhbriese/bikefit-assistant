"""Settings for administrators: general (shop, logo, CSS) and fitting
(SMARTfit fields, metrics & target ranges, analysis model)."""
from __future__ import annotations

import copy
import time
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field, StringConstraints

from .. import auth, config, i18n, labels
from ..analysis import angles, rear
from ..migrations import slug

router = APIRouter(prefix="/api/admin", dependencies=[Depends(auth.require_admin)])

METRIC_KEYS = [*angles.METRIC_KEYS, *rear.METRIC_KEYS]
LOGO_TYPES = {".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".webp": "webp", ".svg": "svg"}
LOGO_MAX = 2 * 1024 * 1024
CSS_FILES = ("theme.css", "report.css")
CSS_MAX = 200 * 1024

# --------------------------------------------------------------------------- overview

@router.get("/settings")
def get_settings():
    s = config.settings()
    return {
        "shop": s.get("shop", {}),
        "pose_model": s.get("pose", {}).get("model", "full"),
        "extended_body": bool(s.get("fitting", {}).get("extended_body")),
        "measurements": labels.measurements(),
        "metrics": labels.metrics(),
        "metric_keys": METRIC_KEYS,
        "css": {name: (config.CUSTOM_CSS_DIR / name).exists() for name in CSS_FILES},
    }


# --------------------------------------------------------------------------- general

class ShopIn(BaseModel):
    name: str = Field("", max_length=200)
    address: str = Field("", max_length=300)
    phone: str = Field("", max_length=100)
    email: str = Field("", max_length=200)
    website: str = Field("", max_length=200)


class GeneralIn(BaseModel):
    shop: ShopIn


def _save_settings(update) -> dict:
    data = copy.deepcopy(config.settings())
    update(data)
    config.write_json("settings.json", data)
    return get_settings()


@router.put("/settings/general")
def save_general(data: GeneralIn):
    def upd(s):
        s["shop"] = {**s.get("shop", {}), **data.shop.model_dump()}
    return _save_settings(upd)


@router.post("/logo")
def upload_logo(file: UploadFile = File(...)):
    ext = "." + (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in LOGO_TYPES:
        raise i18n.error(400, "error.file_type")
    content = file.file.read(LOGO_MAX + 1)
    if len(content) > LOGO_MAX:
        raise i18n.error(400, "error.file_too_large", max="2 MB")
    config.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for old in config.ASSETS_DIR.glob("logo.*"):
        old.unlink(missing_ok=True)
    name = f"logo.{LOGO_TYPES[ext]}"
    (config.ASSETS_DIR / name).write_bytes(content)
    # version parameter so that browsers load the new logo immediately
    return _save_settings(lambda s: s["shop"].__setitem__("logo", f"custom/{name}?v={int(time.time())}"))


@router.delete("/logo")
def reset_logo():
    for old in config.ASSETS_DIR.glob("logo.*"):
        old.unlink(missing_ok=True)
    default = config._load_json("settings.json", default=True)["shop"]["logo"]
    return _save_settings(lambda s: s["shop"].__setitem__("logo", default))


def _css_name(name: str) -> str:
    if name not in CSS_FILES:
        raise i18n.error(404, "error.css_unknown")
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
        raise i18n.error(400, "error.file_too_large", max="200 KB")
    config.CUSTOM_CSS_DIR.mkdir(parents=True, exist_ok=True)
    (config.CUSTOM_CSS_DIR / name).write_text(data.content, encoding="utf-8")
    return get_css(name)


@router.delete("/css/{name}")
def reset_css(name: str):
    name = _css_name(name)
    (config.CUSTOM_CSS_DIR / name).unlink(missing_ok=True)
    return get_css(name)


# --------------------------------------------------------------------------- fitting

Name = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Remark = Annotated[str, StringConstraints(strip_whitespace=True, max_length=i18n.MAX_TEXT)]
Key = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,60}$")]


class MeasureFieldIn(BaseModel):
    key: Optional[Key] = None   # new items have no key yet
    label: Name
    unit: str = Field("", max_length=20)
    type: Literal["number", "text"] = "number"


class MeasureGroupIn(BaseModel):
    key: Optional[Key] = None
    label: Name
    fields: list[MeasureFieldIn]


class MetricIn(BaseModel):
    key: str
    label: Name
    help: Name = ""
    hidden: bool = False


class ProfileIn(BaseModel):
    """Bike type with its own target ranges (e.g. road, triathlon)."""
    key: Optional[Key] = None
    label: Name
    notes: Remark = ""
    targets: dict[str, Optional[list[Optional[float]]]] = Field(default_factory=dict)


class FittingIn(BaseModel):
    pose_model: Literal["lite", "full", "heavy"]
    extended_body: bool = False
    measurements: list[MeasureGroupIn]
    metrics: list[MetricIn]
    profiles: list[ProfileIn] = Field(min_length=1, max_length=30)


class _Keys:
    """Assigns keys: existing ones stay (stored fittings refer to them), new ones are derived from the name.

    Keys of supplied items are never reused, otherwise their translations would show up.
    """

    def __init__(self, kind: str, items: list, fallback: str) -> None:
        prefix = f"config.{kind}."
        self._taken = {k[len(prefix):].split(".")[0] for k in i18n.known_keys() if k.startswith(prefix)}
        self._taken |= {x.key for x in items if x.key}
        self._seen: set[str] = set()
        self._fallback = fallback

    def assign(self, key: str | None, name: str) -> str:
        key = key or slug(name, self._taken, self._fallback)
        if key in self._seen:
            raise i18n.error(400, "error.duplicate_key")
        self._seen.add(key)
        self._taken.add(key)
        return key


@router.put("/settings/fitting")
def save_fitting(data: FittingIn):
    """Names are stored in the language of the request, see ``labels``."""
    texts: dict[str, str] = {}
    groups = _groups(data.measurements, texts)
    metrics = _metrics(data.metrics, texts)
    profiles = _profiles(data.profiles, texts)
    config.write_json("measurements.json", {"groups": groups})
    config.write_json("metrics.json", {"metrics": metrics, "profiles": profiles})
    labels.save(texts)
    i18n.prune_config_texts(labels.valid_keys())
    def update(s: dict) -> None:
        s.setdefault("pose", {})["model"] = data.pose_model
        s.setdefault("fitting", {})["extended_body"] = data.extended_body
    return _save_settings(update)


def _groups(items: list[MeasureGroupIn], texts: dict[str, str]) -> list[dict]:
    group_keys = _Keys("group", items, "group")
    field_keys = _Keys("field", [f for g in items for f in g.fields], "field")
    fixed = config.fixed_fields()
    out = []
    for g in items:
        fields = []
        for f in g.fields:
            if not f.label:
                continue
            key = field_keys.assign(f.key, f.label)
            texts[labels.field_key(key)] = f.label
            field = {"key": key, "unit": f.unit.strip()}
            if f.type == "text":
                field["type"] = "text"
            fields.append(fixed.get(key, field))   # unit and type of import fields stay
        if g.label or fields:
            key = group_keys.assign(g.key, g.label)
            texts[labels.group_key(key)] = g.label
            out.append({"key": key, "fields": fields})
    return out


def _metrics(items: list[MetricIn], texts: dict[str, str]) -> list[dict]:
    out, seen = [], set()
    for m in items:
        if m.key not in METRIC_KEYS or m.key in seen:
            raise i18n.error(400, "error.metric_unknown")
        seen.add(m.key)
        texts[labels.metric_key(m.key)] = m.label
        texts[labels.help_key(m.key)] = m.help
        entry: dict = {"key": m.key}
        if not m.help and i18n.resolve(labels.help_key(m.key)):
            entry["no_help"] = True   # cleared on purpose: do not fall back to another language
        if m.hidden:
            entry["hidden"] = True
        out.append(entry)
    # add supplied metrics missing in the request
    out += [d for d in config.metrics_config(default=True)["metrics"] if d["key"] not in seen]
    return out


def _profiles(items: list[ProfileIn], texts: dict[str, str]) -> list[dict]:
    keys = _Keys("profile", items, "bike_type")
    out = []
    for p in items:
        if not p.label:
            raise i18n.error(400, "error.profile_no_name")
        targets = {}
        for mk, tg in p.targets.items():
            if mk not in METRIC_KEYS:
                raise i18n.error(400, "error.metric_unknown")
            if not tg or all(v is None for v in tg):
                continue
            if len(tg) != 2 or None in tg:
                raise i18n.error(400, "error.target_incomplete")
            if tg[0] >= tg[1]:
                raise i18n.error(400, "error.target_order")
            targets[mk] = [tg[0], tg[1]]
        key = keys.assign(p.key, p.label)
        texts[labels.profile_key(key)] = p.label
        out.append({"key": key, "targets": targets, "notes": p.notes})
    return out


@router.post("/settings/fitting/reset")
def reset_fitting():
    """Restore the supplied SMARTfit fields, metrics and bike types including their names."""
    config.write_json("measurements.json", config.measurements_config(default=True))
    config.write_json("metrics.json", config.metrics_config(default=True))
    i18n.prune_config_texts(labels.valid_keys(), restore_defaults=True)
    return get_settings()
