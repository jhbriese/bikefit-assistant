"""Names of configurable items (SMARTfit fields, metrics, bike types).

The config files only contain keys and values. The names belong to the language packs
(``config.*``) and are added here in the language of the request.
"""
from __future__ import annotations

from . import config, i18n


def group_key(key: str) -> str:
    return f"config.group.{key}"


def field_key(key: str) -> str:
    return f"config.field.{key}"


def metric_key(key: str) -> str:
    return f"config.metric.{key}"


def help_key(key: str) -> str:
    return f"config.metric.{key}.help"


def profile_key(key: str) -> str:
    return f"config.profile.{key}"


def notes_key(key: str) -> str:
    return f"config.profile.{key}.notes"


def measurements() -> dict:
    groups, texts = config.measurements_config()["groups"], i18n.texts()
    return {"groups": [{
        "key": g["key"], "label": texts.get(group_key(g["key"]), ""),
        "fields": [{**f, "label": texts.get(field_key(f["key"]), "")} for f in g["fields"]],
    } for g in groups]}


def metrics() -> dict:
    data, texts = config.metrics_config(), i18n.texts()
    return {
        "metrics": [{
            **m, "label": texts.get(metric_key(m["key"]), ""),
            "help": "" if m.get("no_help") else texts.get(help_key(m["key"]), ""),
        } for m in data["metrics"]],
        "profiles": [{
            **p, "label": texts.get(profile_key(p["key"]), ""),
            "notes": "" if p.get("no_notes") else texts.get(notes_key(p["key"]), ""),
        } for p in data["profiles"]],
    }


def valid_keys() -> set[str]:
    """Text keys of all items that currently exist."""
    out = set()
    for g in config.measurements_config()["groups"]:
        out.add(group_key(g["key"]))
        out.update(field_key(f["key"]) for f in g["fields"])
    data = config.metrics_config()
    for m in data["metrics"]:
        out.update((metric_key(m["key"]), help_key(m["key"])))
    for p in data["profiles"]:
        out.update((profile_key(p["key"]), notes_key(p["key"])))
    return out


def save(names: dict[str, str]) -> None:
    """Store names in the current language. Texts that were only shown as a fallback from
    another language and were not edited must not become translations."""
    lang = i18n.get_lang()
    shown = i18n.texts(lang)
    changed = {k: v for k, v in names.items() if v and v != shown.get(k)}
    if changed:
        i18n.set_texts(lang, changed)
