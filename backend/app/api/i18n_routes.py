"""Localisation settings for administrators: languages, texts, import and export of packs."""
from __future__ import annotations

import copy
import re

from fastapi import APIRouter, Depends, File, Response, UploadFile
from pydantic import BaseModel, Field

from .. import auth, config, i18n

router = APIRouter(prefix="/api/admin/i18n", dependencies=[Depends(auth.require_admin)])

PO_MAX = 2 * 1024 * 1024
_LOCALE_RE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})*")


class DefaultIn(BaseModel):
    language: str


class MetaIn(BaseModel):
    name: str = Field(max_length=60)
    locale: str = Field("", max_length=30)


class LanguageIn(MetaIn):
    code: str = Field(max_length=12)


class TextsIn(MetaIn):
    texts: dict[str, str] = Field(default_factory=dict)


def _meta(data: MetaIn, code: str) -> dict:
    name, locale = data.name.strip(), data.locale.strip() or code
    if not name:
        raise i18n.error(400, "error.language_name")
    if not _LOCALE_RE.fullmatch(locale):
        raise i18n.error(400, "error.language_locale")
    return {"name": name, "locale": locale}


@router.get("")
def overview():
    keys = i18n.known_keys()
    out = []
    for lang in i18n.languages():
        own, supplied = i18n.custom(lang["code"]), i18n.builtin(lang["code"])
        out.append({
            **lang, "total": len(keys),
            "translated": sum(1 for k in keys if k in own or k in supplied),
            "customized": sum(1 for k in keys if k in own),
        })
    return {"default": i18n.default_lang(), "languages": out}


@router.put("/default")
def set_default(data: DefaultIn):
    i18n.language(data.language)
    settings = copy.deepcopy(config.settings())
    settings["language"] = data.language
    config.write_json("settings.json", settings)
    return overview()


@router.post("")
def add_language(data: LanguageIn):
    code = data.code.strip()
    if not i18n.CODE_RE.fullmatch(code):
        raise i18n.error(400, "error.language_code")
    if any(x["code"].lower() == code.lower() for x in i18n.languages()):
        raise i18n.error(409, "error.language_exists")
    meta = _meta(data, code)
    i18n.add_language(code, **meta)
    return overview()


@router.get("/{code}")
def get_texts(code: str):
    lang = i18n.language(code)
    own, supplied = i18n.custom(code), i18n.builtin(code)
    reference = {**i18n.texts(i18n.REFERENCE), **i18n.builtin(i18n.REFERENCE)}
    return {**lang, "entries": [{
        "key": k,
        "reference": reference.get(k, ""),
        "original": supplied.get(k, ""),
        "text": own.get(k) or supplied.get(k, ""),
        "customized": k in own,
    } for k in i18n.known_keys()]}


@router.put("/{code}")
def save_texts(code: str, data: TextsIn):
    i18n.language(code)
    meta = _meta(data, code)
    for key, text in data.texts.items():
        problem = i18n.check_text(key, text.strip())
        if problem:
            raise problem
    i18n.set_texts(code, data.texts, meta)
    return get_texts(code)


@router.delete("/{code}")
def reset_or_delete(code: str):
    """Supplied language: discard customised texts. Added language: delete it."""
    if not i18n.language(code)["builtin"] and code == i18n.default_lang():
        raise i18n.error(400, "error.language_default")
    i18n.reset_language(code)
    return overview()


@router.get("/{code}/export")
def export(code: str):
    i18n.language(code)
    return Response(i18n.export_po(code), media_type="text/x-gettext-translation; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="bikefit-{code}.po"'})


@router.post("/{code}/import")
def import_pack(code: str, file: UploadFile = File(...)):
    content = file.file.read(PO_MAX + 1)
    if len(content) > PO_MAX:
        raise i18n.error(400, "error.file_too_large", max="2 MB")
    return i18n.import_po(code, content)
