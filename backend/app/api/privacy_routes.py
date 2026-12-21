"""Data protection: consent, data export and settings for them."""
from __future__ import annotations

import copy
import json
import re
from datetime import date
from typing import Literal, Optional
from urllib.parse import urlsplit

import segno
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import auth, config, db, i18n
from ..migrations import slug
from ..privacy import consent, document, erase, export, mail

router = APIRouter(prefix="/api", dependencies=[Depends(auth.require_user)])
admin_router = APIRouter(prefix="/api/admin/privacy", dependencies=[Depends(auth.require_admin)])
public_router = APIRouter(prefix="/api/consent")   # customers, authorised by their personal link


def _customer(cid: int) -> dict:
    row = db.fetch_one("SELECT * FROM customers WHERE id = ?", (cid,))
    if not row:
        raise i18n.error(404, "error.not_found")
    return row


def _name(c: dict) -> str:
    return f"{c['first_name']} {c['last_name']}".strip()


# --------------------------------------------------------------------------- consent (shop)

@router.get("/consent-form")
def consent_form(lang: str = ""):
    return consent.form(i18n.match(lang or i18n.get_lang()))


@router.get("/customers/{cid}/consent")
def get_consent(cid: int):
    customer = _customer(cid)
    counts = db.fetch_one(
        "SELECT (SELECT COUNT(*) FROM videos v JOIN fittings f ON f.id = v.fitting_id WHERE f.customer_id = ?) AS videos, "
        "(SELECT COUNT(*) FROM fittings WHERE customer_id = ? AND "
        "(measurements_before != '{}' OR measurements_after != '{}')) AS measurements", (cid, cid))
    counts["body"] = any(customer[k] is not None for k in db.BODY_FIELDS)
    rows = consent.history(cid)
    return {"current": rows[0] if rows else None, "history": rows, "link": consent.last_link(cid), "stored": counts,
            "complete": consent.is_complete(), "mail": mail.enabled(), "public_url": bool(config.settings().get("privacy", {}).get("public_url"))}


class PaperIn(BaseModel):
    choices: dict[str, bool]
    signed_by: str = Field("", max_length=200)
    signed_on: Optional[date] = None
    lang: str = ""


@router.post("/customers/{cid}/consent")
def record_paper(cid: int, data: PaperIn, user=Depends(auth.require_user)):
    """Transfer a signed paper form or a withdrawal told to the shop."""
    _customer(cid)
    wording = consent.form(i18n.match(data.lang or i18n.get_lang()))
    consent.record(cid, data.choices, wording, "paper", data.signed_by, user["display_name"],
                   data.signed_on.isoformat() if data.signed_on else "")
    return get_consent(cid)


class LinkIn(BaseModel):
    lang: str = ""
    mode: Literal["mail", "manual", "qr", "on_site"]


@router.post("/customers/{cid}/consent/link")
def create_link(cid: int, data: LinkIn):
    """Personal link: sent by the server, handed over for the shop's mail program,
    shown as a QR code for the customer's phone, or opened on site."""
    c = _customer(cid)
    consent.require_setup()
    lang = i18n.match(data.lang or i18n.get_lang())
    if data.mode == "on_site":
        _, token = consent.create_link(cid, on_site=True)
        return {"url": f"/consent.html#lang={lang}&t={token}"}

    base = config.settings().get("privacy", {}).get("public_url")
    if not base:
        raise i18n.error(400, "error.public_url_missing")
    if data.mode == "mail" and not c["email"].strip():
        raise i18n.error(400, "error.customer_email_missing")
    if data.mode == "mail" and not mail.enabled():
        raise i18n.error(400, "error.mail_not_configured")
    link_id, token = consent.create_link(cid)
    url = f"{base}/consent.html#lang={lang}&t={token}"
    values = {"name": _name(c), "shop": config.settings()["shop"]["name"], "link": url, "days": consent.LINK_DAYS}
    texts = i18n.texts(lang)
    subject, body = (i18n.fill(texts[k], values) for k in ("consent.mail.subject", "consent.mail.body"))
    if data.mode == "mail":
        try:
            mail.send(c["email"], subject, body)
        except HTTPException:
            db.delete("consent_links", link_id)
            raise
        db.update("consent_links", link_id, {"sent_to": c["email"].strip(), "sent_at": db.now()})
    out = {"url": url, "email": c["email"], "subject": subject, "body": body}
    if data.mode == "qr":   # created here, so the personal link is not passed to any other service
        out["qr"] = segno.make(url, error="m", micro=False).svg_data_uri(border=4, light="#fff", omitsize=True)
    return out


def _decision(cid: int) -> tuple[dict, dict]:
    c, current = _customer(cid), consent.current(cid)
    if not current:
        raise i18n.error(404, "consent.missing")
    return c, current


def _pdf(c: dict, current: dict) -> tuple[str, bytes]:
    name = f"{slug(i18n.tr('consent.heading'), set(), 'consent')}_{slug(_name(c), set(), 'customer')}_{current['signed_on']}.pdf"
    return name, document.create(current, _name(c))


def _pdf_response(c: dict, current: dict) -> Response:
    name, content = _pdf(c, current)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


def _mail_pdf(c: dict, current: dict) -> None:
    """Send the recorded decision to the address stored for the customer."""
    to = c["email"].strip()
    if not to:
        raise i18n.error(400, "error.customer_email_missing")
    texts = i18n.texts(i18n.match(current["lang"]))
    values = {"name": _name(c), "shop": config.settings()["shop"]["name"], "date": document.day(current["signed_on"], current["lang"])}
    subject, body = (i18n.fill(texts[k], values) for k in ("consent.copy.subject", "consent.copy.body"))
    mail.send(to, subject, body, _pdf(c, current))
    db.update("consents", current["id"], {"mailed_to": to, "mailed_at": db.now()})


@router.get("/customers/{cid}/consent/pdf")
def consent_pdf(cid: int):
    return _pdf_response(*_decision(cid))


@router.post("/customers/{cid}/consent/mail")
def consent_mail(cid: int):
    c, current = _decision(cid)
    _mail_pdf(c, current)
    return {"email": c["email"].strip()}


@router.delete("/customers/{cid}/videos")
def delete_videos(cid: int):
    """After consent to videos was declined or withdrawn."""
    _customer(cid)
    erase.customer_videos(cid)
    return {"ok": True}


@router.delete("/customers/{cid}/measurements")
def delete_measurements(cid: int):
    _customer(cid)
    erase.customer_measurements(cid)
    return {"ok": True}


# --------------------------------------------------------------------------- data export

@router.get("/customers/{cid}/export")
def export_customer(cid: int, lang: str = ""):
    c = _customer(cid)
    lang = i18n.match(lang or i18n.get_lang())
    token = i18n.current_lang.set(lang)
    try:
        data, files = export.collect(cid)
        texts = {"index.html": export.page(data, lang), "data.json": json.dumps(data, ensure_ascii=False, indent=2)}
    finally:
        i18n.current_lang.reset(token)
    name = f"bikefit_{slug(_name(c), set(), 'customer')}_{date.today().isoformat()}.zip"
    return StreamingResponse(export.stream(texts, files), media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


# --------------------------------------------------------------------------- consent (customer)

def _link(x_consent_token: str = Header("")) -> dict:
    return consent.find_link(x_consent_token)


def _public(link: dict, lang: str) -> dict:
    last = consent.current(link["customer_id"])
    shop = config.settings().get("shop", {})
    customer = _customer(link["customer_id"])
    return {"form": consent.form(lang), "name": _name(customer),
            # opened on a device of the shop: the way back to the customer
            "customer_id": link["customer_id"] if link["on_site"] else None,
            "can_mail": bool(last and not last["mailed_at"] and customer["email"].strip() and mail.enabled()),
            "shop": {"name": shop.get("name", ""), "logo": shop.get("logo", "")},
            "on_site": bool(link["on_site"]),
            "current": {k: last[k] for k in ("choices", "signed_on", "signed_by", "method", "wording")} if last else None}


@public_router.get("")
def open_link(link: dict = Depends(_link)):
    return _public(link, i18n.get_lang())


class DecisionIn(BaseModel):
    choices: dict[str, bool]
    signed_by: str = Field("", max_length=200)
    version: str


@public_router.post("")
def decide(data: DecisionIn, link: dict = Depends(_link)):
    wording = consent.form(i18n.get_lang())
    if data.version != wording["version"]:   # changed while the customer was reading
        raise i18n.error(409, "error.consent_changed")
    consent.record(link["customer_id"], data.choices, wording, "on_site" if link["on_site"] else "link", data.signed_by)
    db.update("consent_links", link["id"], {"answered_at": db.now()})
    return _public(link, i18n.get_lang())


@public_router.get("/pdf")
def own_pdf(link: dict = Depends(_link)):
    return _pdf_response(*_decision(link["customer_id"]))


@public_router.post("/mail")
def own_mail(link: dict = Depends(_link)):
    """Once per decision, only to the stored address (a link must not be usable for mass e-mails)."""
    c, current = _decision(link["customer_id"])
    if current["mailed_at"]:
        raise i18n.error(409, "error.consent_mailed")
    _mail_pdf(c, current)
    return _public(link, i18n.get_lang())


# --------------------------------------------------------------------------- settings

class PrivacyIn(BaseModel):
    public_url: str = Field("", max_length=300)
    contact: str = Field("", max_length=300)
    host: str = Field("", max_length=500)   # operator of an external server, empty = own server
    retention: str = Field("", max_length=1000)
    authority: str = Field("", max_length=500)
    policy_url: str = Field("", max_length=500)


class MailIn(BaseModel):
    host: str = Field("", max_length=200)
    port: int = Field(587, ge=1, le=65535)
    security: Literal["starttls", "ssl", "none"] = "starttls"
    username: str = Field("", max_length=200)
    sender: str = Field("", max_length=200)
    password: Optional[str] = Field(None, max_length=500)   # None = unchanged


class SettingsIn(BaseModel):
    privacy: PrivacyIn
    mail: MailIn


def _url(value: str, base_only: bool) -> str:
    """Accepts a plain host name such as bikefit.example.com."""
    value = value.strip()
    if not value:
        return ""
    if "://" not in value:
        value = f"https://{value}"
    try:
        u = urlsplit(value)
        ok = u.scheme in ("http", "https") and re.fullmatch(r"[\w.-]+", u.hostname or "") and u.port != 0 and not u.username
    except ValueError:
        ok = False
    value = value.rstrip("/")
    if not ok or re.search(r"\s", value) or (base_only and (u.path not in ("", "/") or u.query or u.fragment)):
        raise i18n.error(400, "error.url_invalid")
    return value


@admin_router.get("")
def get_settings():
    s = config.settings()
    return {"privacy": s["privacy"], "mail": {**s["mail"], "has_password": bool(config.secret("smtp_password"))}}


@admin_router.put("")
def save_settings(data: SettingsIn):
    s = copy.deepcopy(config.settings())
    s["privacy"] = {k: v.strip() for k, v in data.privacy.model_dump().items()}
    s["privacy"]["public_url"] = _url(data.privacy.public_url, True)
    s["privacy"]["policy_url"] = _url(data.privacy.policy_url, False)
    s["mail"] = {k: v.strip() if isinstance(v, str) else v for k, v in data.mail.model_dump(exclude={"password"}).items()}
    if data.mail.password is not None:
        config.write_secret("smtp_password", data.mail.password)
    config.write_json("settings.json", s)
    return get_settings()


class TestMailIn(BaseModel):
    to: str = Field(min_length=3, max_length=200)


@admin_router.post("/test-mail")
def test_mail(data: TestMailIn):
    mail.send(data.to, i18n.tr("privacy.testSubject"), i18n.tr("privacy.testBody"))
    return {"ok": True}
