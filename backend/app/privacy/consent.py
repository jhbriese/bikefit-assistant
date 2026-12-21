"""Consent of customers to the processing of their data (Art. 6, 7 and 9 GDPR).

Every decision is stored as a new row together with the exact wording shown, so that the
consent can be proven later (Art. 7 (1)). The latest row applies. Customers decide via a
personal link, on a device in the shop, or on paper.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import date, datetime, timedelta

from .. import config, db, i18n

PURPOSES = ("base", "smartfit", "video", "training")
REQUIRED = "base"
METHODS = ("link", "on_site", "paper")
LINK_DAYS = 30


# --------------------------------------------------------------------------- wording

def form(lang: str) -> dict:
    """Consent form in one language, exactly as shown and stored."""
    settings = config.settings()
    shop, privacy = settings.get("shop", {}), settings.get("privacy", {})
    texts = i18n.texts(lang)
    contact = privacy.get("contact") or " · ".join(filter(None, (shop.get("email"), shop.get("phone")))) or shop.get("name", "")
    values = {
        "shop": shop.get("name", ""), "address": shop.get("address", ""), "contact": contact,
        "host": privacy.get("host", ""),
        "retention": privacy.get("retention") or texts.get("consent.retentionDefault", ""),
        "authority": privacy.get("authority") or texts.get("consent.authorityDefault", ""),
    }

    def text(key: str) -> str:
        return i18n.fill(texts.get(key, key), values)

    # an external operator of the server is a recipient and has to be named (Art. 13 (1) (e), Art. 28)
    storage = "consent.info.storageHosted.text" if privacy.get("host") else "consent.info.storage.text"
    data = {
        "lang": lang, "title": text("consent.title"), "intro": text("consent.intro"),
        "items": [{"key": k, "required": k == REQUIRED, "label": text(f"consent.item.{k}"),
                   "text": text(f"consent.item.{k}.text")} for k in PURPOSES],
        "info": [{"title": text(f"consent.info.{k}"), "text": text(storage if k == "storage" else f"consent.info.{k}.text")}
                 for k in ("voluntary", "withdrawal", "controller", "storage", "rights")],
        "policy_url": privacy.get("policy_url", ""),
    }
    data["version"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
    return data


def is_complete() -> bool:
    """The form must name the controller (Art. 13)."""
    shop = config.settings().get("shop", {})
    return bool(shop.get("name") and shop.get("address") and (
        shop.get("email") or shop.get("phone") or config.settings().get("privacy", {}).get("contact")))


def require_setup() -> None:
    if not is_complete():
        raise i18n.error(400, "error.privacy_incomplete")


# --------------------------------------------------------------------------- decisions

def _out(row: dict | None) -> dict | None:
    if row:
        row["choices"], row["wording"] = json.loads(row["choices"]), json.loads(row["wording"])
    return row


def history(customer_id: int) -> list[dict]:
    return [_out(r) for r in db.fetch_all("SELECT * FROM consents WHERE customer_id = ? ORDER BY id DESC", (customer_id,))]


def current(customer_id: int) -> dict | None:
    return _out(db.fetch_one("SELECT * FROM consents WHERE customer_id = ? ORDER BY id DESC LIMIT 1", (customer_id,)))


def record(customer_id: int, choices: dict[str, bool], wording: dict, method: str, signed_by: str,
           recorded_by: str = "", signed_on: str = "") -> dict:
    values = {k: bool(choices.get(k)) for k in PURPOSES}
    if any(values.values()) and not values[REQUIRED]:
        raise i18n.error(400, "error.consent_base")
    if any(values.values()) and not signed_by.strip():
        raise i18n.error(400, "error.consent_name")
    db.insert("consents", {
        "customer_id": customer_id, "created_at": db.now(), "signed_on": signed_on or date.today().isoformat(),
        "method": method, "signed_by": signed_by.strip(), "recorded_by": recorded_by, "lang": wording["lang"],
        "choices": json.dumps(values), "wording": json.dumps(wording, ensure_ascii=False),
    })
    return current(customer_id)


def require(customer_id: int, purpose: str) -> None:
    """Refuse processing the customer has declined or withdrawn. (No decision yet: the interface warns.)"""
    c = current(customer_id)
    if c and not c["choices"].get(purpose):
        raise i18n.error(409, f"error.consent_{purpose}_declined")


# --------------------------------------------------------------------------- links

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_link(customer_id: int, on_site: bool = False) -> tuple[int, str]:
    """New personal link. Links sent earlier stay valid, so that the customer can still use them to withdraw."""
    token = secrets.token_urlsafe(32)
    expires = datetime.now() + timedelta(days=1 if on_site else LINK_DAYS)
    with db.cursor() as cur:
        cur.execute("DELETE FROM consent_links WHERE customer_id = ? AND (on_site = 1 OR "
                    "(answered_at IS NULL AND expires_at < ?))", (customer_id, db.now()))
    link_id = db.insert("consent_links", {
        "customer_id": customer_id, "token_hash": _hash(token), "created_at": db.now(),
        "expires_at": expires.isoformat(timespec="seconds"), "on_site": int(on_site),
    })
    return link_id, token


def find_link(token: str | None) -> dict:
    """Valid link for a token. An answered e-mail link stays valid so that consent can be
    withdrawn as easily as it was given (Art. 7 (3))."""
    row = db.fetch_one("SELECT * FROM consent_links WHERE token_hash = ?", (_hash(token),)) if token else None
    if not row or (row["on_site"] and row["answered_at"]) or (row["expires_at"] < db.now() and not row["answered_at"]):
        raise i18n.error(404, "error.consent_link")
    return row


def revoke_links(customer_id: int, email: str) -> None:
    """The address was corrected: unanswered links sent to another one must not work any more."""
    with db.cursor() as cur:
        cur.execute("DELETE FROM consent_links WHERE customer_id = ? AND answered_at IS NULL "
                    "AND sent_to NOT IN ('', ?)", (customer_id, email.strip()))


def last_link(customer_id: int) -> dict | None:
    return db.fetch_one("SELECT id, created_at, expires_at, sent_to, sent_at, answered_at FROM consent_links "
                        "WHERE customer_id = ? AND on_site = 0 ORDER BY id DESC LIMIT 1", (customer_id,))
