"""Sprache je Anfrage (Header ``X-Lang``) und Übersetzung der Server-Meldungen.

Meldungen werden im Code auf Deutsch geschrieben; für andere Sprachen steht hier
die Übersetzung. Fehlt eine Übersetzung, wird der deutsche Text verwendet.
"""
from __future__ import annotations

from contextvars import ContextVar

from fastapi import HTTPException, Request
from fastapi.exception_handlers import http_exception_handler

from . import config

current_lang: ContextVar[str] = ContextVar("current_lang", default="de")

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "Aktuelles Passwort ist falsch": "Current password is incorrect",
        "Benutzername fehlt": "Username is missing",
        "Es muss mindestens ein aktiver Administrator bleiben": "At least one active administrator must remain",
        "Sie können sich nicht selbst löschen": "You cannot delete yourself",
        "Unbekannte Rolle": "Unknown role",
        "Das Passwort muss mindestens 8 Zeichen lang sein": "The password must be at least 8 characters long",
        "Benutzername oder Passwort falsch": "Incorrect username or password",
        "Nicht angemeldet": "Not signed in",
        "Einrichtung bereits abgeschlossen": "Setup has already been completed",
        "Nur für Administratoren": "Administrators only",
        "Benutzer nicht gefunden": "User not found",
        "Datei noch nicht vorhanden": "File not available yet",
        "Nicht gefunden": "Not found",
        "Benutzername ist bereits vergeben": "Username is already taken",
        "Zu viele Fehlversuche – bitte in einigen Minuten erneut versuchen":
            "Too many failed attempts – please try again in a few minutes",
        "Ausgangssituation": "Baseline",
        "Anpassung {n}": "Adjustment {n}",
        "Dateityp nicht erlaubt (PNG, JPG, WebP oder SVG)": "File type not allowed (PNG, JPG, WebP or SVG)",
        "Datei zu groß (max. 2 MB)": "File too large (max. 2 MB)",
        "Datei zu groß (max. 200 KB)": "File too large (max. 200 KB)",
        "Unbekannte CSS-Datei": "Unknown CSS file",
        "Ungültige Eingabe": "Invalid input",
        "Unbekannter Kennwert": "Unknown metric",
        "Zielbereich: Minimum muss kleiner als Maximum sein": "Target range: minimum must be less than maximum",
        "Doppelter Feldschlüssel": "Duplicate field key",
        "Unbekannter Punkt": "Unknown point",
        "Radtyp ohne Bezeichnung": "Bike type without a name",
        "Zielbereich unvollständig": "Target range incomplete",
        "Punkt liegt außerhalb des Bildes": "Point lies outside the image",
        "Das Video ist noch nicht analysiert": "The video has not been analysed yet",
        "Ungültige Korrektur": "Invalid correction",
        "Display-Schlüssel ungültig": "Invalid display key",
        "Video wird auf diesem Display nicht gezeigt": "Video is not shown on this display",
        "Video ist nicht analysiert": "Video has not been analysed",
    },
}


def get_lang() -> str:
    return current_lang.get()


def tr(text: str, **params) -> str:
    """Deutschen Text in die Sprache der aktuellen Anfrage übersetzen."""
    out = MESSAGES.get(get_lang(), {}).get(text, text)
    return out.format(**params) if params else out


async def lang_middleware(request: Request, call_next):
    lang = (request.headers.get("x-lang") or "").lower()[:2]
    if lang not in config.LANGUAGES:
        lang = config.settings().get("language", "de")
    token = current_lang.set(lang)
    try:
        return await call_next(request)
    finally:
        current_lang.reset(token)


async def translated_http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, str):
        exc = HTTPException(exc.status_code, tr(exc.detail), headers=exc.headers)
    return await http_exception_handler(request, exc)
