"""Upgrades of data written by older versions.

Version 1.0 stored names in German and English inside the config files and wrote German
bike type names into fittings. The German words below are such stored data, not UI texts.
"""
from __future__ import annotations

import logging
import re
import shutil

from . import config, db, i18n, labels

log = logging.getLogger(__name__)

_V1_LANGS = ("de", "en")
_OLD_BIKE_TYPES = {
    "Rennrad": "road_endurance", "Gravel": "gravel", "Mountainbike": "mtb", "Triathlon / Zeitfahren": "tt",
    "Trekking / City": "trekking", "E-Bike": "ebike", "Sonstiges": "other", "road": "road_endurance",
}
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def slug(text: str, taken: set[str], fallback: str) -> str:
    """Unique key derived from a name."""
    base = re.sub(r"[^a-z0-9]+", "_", text.lower().translate(_UMLAUTS)).strip("_")[:40].strip("_") or fallback
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key


def run() -> None:
    migrate_config()
    migrate_notes()
    migrate_bike_types()


def _v1_text(value) -> dict[str, str]:
    if isinstance(value, str):
        value = {"de": value}
    return {k: v.strip() for k, v in (value or {}).items() if k in _V1_LANGS and v and v.strip()}


def migrate_config() -> None:
    """Move names from measurements.json / metrics.json into the language packs."""
    measurements, metrics = config.measurements_config(), config.metrics_config()
    old_groups = any("label" in x for g in measurements["groups"] for x in (g, *g["fields"]))
    old_metrics = any("label" in x for x in (*metrics["metrics"], *metrics["profiles"]))
    if not old_groups and not old_metrics:
        return

    backup = config.CONFIG_DIR / "backup-v1"
    backup.mkdir(parents=True, exist_ok=True)
    for name in ("measurements.json", "metrics.json"):
        if (config.CONFIG_DIR / name).exists() and not (backup / name).exists():
            shutil.copy2(config.CONFIG_DIR / name, backup / name)

    texts: dict[str, dict[str, str]] = {lang: {} for lang in _V1_LANGS}

    def take(key: str, value) -> bool:
        found = _v1_text(value)
        for lang, text in found.items():
            texts[lang][key] = text
        return bool(found)

    if old_groups:
        defaults = config.measurements_config(default=True)["groups"]
        by_field = {f["key"]: g["key"] for g in defaults for f in g["fields"]}
        used: set[str] = set()
        for g in measurements["groups"]:
            if not g.get("key"):
                # groups had no key: recognise supplied ones by their fields
                known = next((by_field[f["key"]] for f in g["fields"] if by_field.get(f["key"]) not in (None, *used)), None)
                name = _v1_text(g.get("label"))
                taken = used | set(by_field.values())
                g["key"] = known or slug(name.get("en") or name.get("de") or "", taken, "group")
            used.add(g["key"])
            take(labels.group_key(g["key"]), g.pop("label", None))
            for f in g["fields"]:
                take(labels.field_key(f["key"]), f.pop("label", None))
        measurements["groups"] = [{"key": g["key"], "fields": g["fields"]} for g in measurements["groups"]]

    if old_metrics:
        supplied = i18n.builtin(i18n.REFERENCE)
        for m in metrics["metrics"]:
            if "label" not in m:
                continue
            take(labels.metric_key(m["key"]), m.pop("label"))
            if not take(labels.help_key(m["key"]), m.pop("help", None)) and labels.help_key(m["key"]) in supplied:
                m["no_help"] = True
        for p in metrics["profiles"]:
            if "label" not in p:
                continue
            take(labels.profile_key(p["key"]), p.pop("label"))
            notes = _v1_text(p.get("notes"))
            p["notes"] = notes.get("en") or notes.get("de") or ""

    # texts first: if something fails, the old files are still complete
    for lang, entries in texts.items():
        if entries:
            i18n.set_texts(lang, entries)
    config.write_json("measurements.json", measurements)
    config.write_json("metrics.json", metrics)
    log.info("Names from the config files moved to the language packs (old files: %s)", backup)


def migrate_notes() -> None:
    """Version 1.1 kept the remarks of bike types in the language packs. They are one text per
    bike type now: the customised one if there is any, otherwise the supplied one."""
    metrics = config.metrics_config()
    if all("notes" in p for p in metrics["profiles"]):
        return
    supplied = {p["key"]: p.get("notes", "") for p in config.metrics_config(default=True)["profiles"]}
    codes = list(dict.fromkeys(["en", i18n.default_lang(), *(x["code"] for x in i18n.languages())]))
    for p in metrics["profiles"]:
        key = f"config.profile.{p['key']}.notes"
        own = next((i18n.custom(c)[key] for c in codes if key in i18n.custom(c)), None)
        text = "" if p.pop("no_notes", False) else own or supplied.get(p["key"], "")
        p.setdefault("notes", text)
    config.write_json("metrics.json", metrics)
    for code in codes:
        old = [k for k in i18n.custom(code) if k.startswith("config.profile.") and k.endswith(".notes")]
        if old:
            i18n.set_texts(code, dict.fromkeys(old, ""))


def migrate_bike_types() -> None:
    """Replace bike type names and keys written by older versions with the current keys."""
    existing = {p["key"] for p in config.metrics_config()["profiles"]}
    for old, new in _OLD_BIKE_TYPES.items():
        if old not in existing and old != new:
            with db.cursor() as cur:
                cur.execute("UPDATE fittings SET bike_type = ? WHERE bike_type = ?", (new, old))
