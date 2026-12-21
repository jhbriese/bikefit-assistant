"""Localisation based on gettext language packs (``.po``).

The code contains no user-facing text, only message keys such as ``common.save``.

- ``locales/<code>.po``                supplied packs; English is the reference
- ``<config>/locales/<code>.po``       customised texts and languages added by the user;
                                       only deviations are stored, so updates still
                                       deliver new and corrected texts

Keys starting with ``config.`` are the names of configurable items (SMARTfit fields,
metrics, bike types). Lookup order: requested language, its base language
(``pt`` for ``pt-BR``), English, default language, any other language.
"""
from __future__ import annotations

import logging
import os
import re
import tempfile
import threading
from collections import ChainMap
from contextvars import ContextVar
from pathlib import Path

import polib
from fastapi import HTTPException, Request

from . import config

log = logging.getLogger(__name__)

REFERENCE = "en"
CONFIG_PREFIX = "config."
MAX_TEXT = 5000
CODE_RE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_CONFIG_KEY = re.compile(r"config\.((group|field)\.[a-z0-9_]{1,60}|metric\.[a-z0-9_]{1,60}(\.help)?"
                         r"|profile\.[a-z0-9_]{1,60})")

current_lang: ContextVar[str | None] = ContextVar("current_lang", default=None)

_lock = threading.RLock()
_cache: dict[Path, tuple[tuple[int, int], dict, dict[str, str]]] = {}


# --------------------------------------------------------------------------- files

def _custom_path(code: str) -> Path:
    return config.CUSTOM_LOCALES_DIR / f"{code}.po"


def _read(path: Path) -> tuple[dict, dict[str, str]]:
    """Header and texts of a pack; cached until the file changes."""
    try:
        st = path.stat()
    except OSError:
        return {}, {}
    stamp = (st.st_mtime_ns, st.st_size)
    with _lock:
        hit = _cache.get(path)
        if hit and hit[0] == stamp:
            return hit[1], hit[2]
        try:
            po = polib.pofile(str(path), encoding="utf-8")
            data = dict(po.metadata), _texts(po)
        except (OSError, ValueError) as exc:  # e.g. edited by hand
            log.error("Ignoring invalid language pack %s: %s", path, exc)
            data = {}, {}
        _cache[path] = (stamp, *data)
        return data


def _texts(po: polib.POFile) -> dict[str, str]:
    return {e.msgid: e.msgstr for e in po if e.msgstr and not e.obsolete and not e.fuzzy}


def _build(code: str, meta: dict, entries: dict[str, str], comments: dict | None = None) -> polib.POFile:
    po = polib.POFile(wrapwidth=110)
    po.metadata = {
        "Project-Id-Version": "BikeFit Assist", "Language": code, "MIME-Version": "1.0",
        "Content-Type": "text/plain; charset=UTF-8", "Content-Transfer-Encoding": "8bit",
        "X-Language-Name": meta["name"], "X-Locale": meta["locale"],
    }
    for key, text in entries.items():
        po.append(polib.POEntry(msgid=key, msgstr=text, comment=(comments or {}).get(key, "")))
    return po


def _write_custom(code: str, meta: dict, entries: dict[str, str]) -> None:
    path = _custom_path(code)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(str(_build(code, meta, entries)) + "\n", encoding="utf-8")
    tmp.replace(path)
    _cache.pop(path, None)


def builtin(code: str) -> dict[str, str]:
    return _read(config.LOCALES_DIR / f"{code}.po")[1]


def custom(code: str) -> dict[str, str]:
    return _read(_custom_path(code))[1]


# --------------------------------------------------------------------------- languages

def languages() -> list[dict]:
    """All available languages, supplied ones first."""
    supplied = sorted(p.stem for p in config.LOCALES_DIR.glob("*.po"))
    added = sorted(p.stem for p in config.CUSTOM_LOCALES_DIR.glob("*.po")
                   if p.stem not in supplied and CODE_RE.fullmatch(p.stem))
    return [_meta(c, c in supplied) for c in supplied + added]


def _meta(code: str, is_builtin: bool) -> dict:
    head = {**_read(config.LOCALES_DIR / f"{code}.po")[0], **_read(_custom_path(code))[0]}
    return {"code": code, "name": head.get("X-Language-Name") or code,
            "locale": head.get("X-Locale") or code, "builtin": is_builtin}


def language(code: str) -> dict:
    """Language by exact code; 404 if unknown (also protects the file paths)."""
    for lang in languages():
        if lang["code"] == code:
            return lang
    raise error(404, "error.language_unknown")


def default_lang() -> str:
    code = config.settings().get("language")
    return code if any(x["code"] == code for x in languages()) else REFERENCE


def match(code: str | None) -> str:
    """Best available language for a requested code."""
    wanted = (code or "").strip().lower()
    available = {x["code"].lower(): x["code"] for x in languages()}
    return available.get(wanted) or available.get(wanted.split("-")[0]) or default_lang()


def get_lang() -> str:
    return current_lang.get() or default_lang()


# --------------------------------------------------------------------------- lookup

def _chain(lang: str) -> list[str]:
    codes = [lang, lang.split("-")[0], REFERENCE, default_lang(), *(x["code"] for x in languages())]
    return list(dict.fromkeys(codes))


def texts(lang: str | None = None) -> ChainMap[str, str]:
    """All texts of a language including fallbacks. Use this for many lookups in a row."""
    return ChainMap(*(d for code in _chain(lang or get_lang()) for d in (custom(code), builtin(code))))


def resolve(key: str, lang: str | None = None) -> str:
    """Text for a key, "" if no language has one."""
    return texts(lang).get(key, "")


def fill(text: str, values: dict) -> str:
    """Replace placeholders such as {name}; unknown ones stay."""
    return _PLACEHOLDER.sub(lambda m: str(values.get(m[1], m[0])), text)


def tr(key: str, /, **params) -> str:
    """Translate a message key into the language of the current request."""
    return fill(resolve(key) or key, params)


def error(status: int, key: str, /, **params) -> HTTPException:
    """HTTP error with a translated message."""
    return HTTPException(status, tr(key, **params))


def messages(lang: str) -> dict[str, str]:
    """All texts of the user interface (without names of configurable items)."""
    found = texts(lang)
    return {k: found[k] for k in builtin(REFERENCE) if not k.startswith(CONFIG_PREFIX)}


async def lang_middleware(request: Request, call_next):
    """Use the language from the ``X-Lang`` header for this request."""
    token = current_lang.set(match(request.headers.get("x-lang")))
    try:
        return await call_next(request)
    finally:
        current_lang.reset(token)


# --------------------------------------------------------------------------- editing

def known_keys() -> list[str]:
    """Reference keys plus names of items created by the user."""
    extra = {k for x in languages() for k in custom(x["code"]) if _CONFIG_KEY.fullmatch(k)}
    return list(dict.fromkeys([*builtin(REFERENCE), *sorted(extra)]))


def _placeholders(text: str) -> set[str]:
    return set(_PLACEHOLDER.findall(text))


def check_text(key: str, text: str) -> HTTPException | None:
    reference = builtin(REFERENCE).get(key)
    if reference is None and not _CONFIG_KEY.fullmatch(key):
        return error(400, "error.text_unknown", key=key)
    if len(text) > MAX_TEXT:
        return error(400, "error.text_too_long", key=key)
    if text and not key.startswith(CONFIG_PREFIX) and _placeholders(text) != _placeholders(reference):
        expected = ", ".join(f"{{{p}}}" for p in sorted(_placeholders(reference))) or "–"
        return error(400, "error.placeholders", key=key, expected=expected)
    return None


def set_texts(code: str, changes: dict[str, str], meta: dict | None = None) -> None:
    """Store texts as deviations from the supplied pack; an empty text removes the deviation."""
    with _lock:
        lang = language(code)
        supplied, own = builtin(code), dict(custom(code))
        for key, text in changes.items():
            text = text.strip()
            if text and text != supplied.get(key):
                own[key] = text
            else:
                own.pop(key, None)
        _write_custom(code, {**lang, **(meta or {})}, own)


def add_language(code: str, name: str, locale: str) -> None:
    with _lock:
        _write_custom(code, {"name": name, "locale": locale}, {})


def reset_language(code: str) -> None:
    """Restore a supplied pack (keeping names of user-created items) or delete an added language."""
    with _lock:
        if language(code)["builtin"]:
            supplied = {k for x in languages() for k in builtin(x["code"])}
            keep = {k: v for k, v in custom(code).items() if k not in supplied}
            _custom_path(code).unlink(missing_ok=True)
            if keep:
                set_texts(code, keep)
        else:
            _custom_path(code).unlink(missing_ok=True)


def prune_config_texts(valid: set[str], restore_defaults: bool = False) -> None:
    """Drop names of items that no longer exist; optionally also customised names of supplied items."""
    with _lock:
        for lang in languages():
            code, own, supplied = lang["code"], custom(lang["code"]), builtin(lang["code"])
            drop = {k: "" for k in own if k.startswith(CONFIG_PREFIX)
                    and (k not in valid or (restore_defaults and k in supplied))}
            if drop:
                set_texts(code, drop)


# --------------------------------------------------------------------------- import / export

def export_po(code: str) -> str:
    """Complete pack for translation programs, with the English text as a comment."""
    own, supplied = custom(code), builtin(code)
    entries = {k: own.get(k) or supplied.get(k, "") for k in known_keys()}
    comments = None if code == REFERENCE else texts(REFERENCE)
    return str(_build(code, language(code), entries, comments)) + "\n"


def import_po(code: str, content: bytes) -> dict:
    """Take over the texts of an uploaded pack. Unusable entries are skipped and counted."""
    language(code)
    fd, name = tempfile.mkstemp(suffix=".po")  # polib would treat a plain string as a possible file name
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(content)
        found = _texts(polib.pofile(name, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise error(400, "error.po_invalid") from exc
    finally:
        os.unlink(name)
    good = {k: v for k, v in found.items() if check_text(k, v) is None}
    if not good:
        raise error(400, "error.po_invalid")
    set_texts(code, good)
    return {"imported": len(good), "skipped": len(found) - len(good)}
