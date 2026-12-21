"""Sending e-mails via the SMTP server entered in the settings.

The password is kept in ``secrets.json`` in the config folder (readable only by the app user)
and is never returned by the API.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.headerregistry import Address
from email.message import EmailMessage

from .. import config, i18n

log = logging.getLogger(__name__)


def enabled() -> bool:
    m = config.settings().get("mail", {})
    return bool(m.get("host") and m.get("sender"))


def send(to: str, subject: str, text: str, pdf: tuple[str, bytes] | None = None) -> None:
    """pdf: (file name, content) of an attachment"""
    m = config.settings().get("mail", {})
    if not enabled():
        raise i18n.error(400, "error.mail_not_configured")
    try:
        msg = EmailMessage()
        msg["From"] = Address(config.settings().get("shop", {}).get("name", ""), addr_spec=m["sender"])
        msg["To"] = Address(addr_spec=to.strip())
        msg["Subject"] = subject
        msg.set_content(text)
        if pdf:
            msg.add_attachment(pdf[1], maintype="application", subtype="pdf", filename=pdf[0])
        tls = ssl.create_default_context()
        port = int(m.get("port") or 587)
        if m.get("security") == "ssl":
            smtp = smtplib.SMTP_SSL(m["host"], port, timeout=15, context=tls)
        else:
            smtp = smtplib.SMTP(m["host"], port, timeout=15)
        with smtp:
            if m.get("security", "starttls") == "starttls":
                smtp.starttls(context=tls)
            if m.get("username"):
                smtp.login(m["username"], config.secret("smtp_password"))
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError, IndexError) as exc:
        log.warning("Sending an e-mail failed: %s", type(exc).__name__)
        detail = str(exc) if not isinstance(exc, smtplib.SMTPRecipientsRefused) else to
        raise i18n.error(502, "error.mail_failed", detail=detail[:200]) from exc
