"""PDF of a recorded consent decision, with the wording shown at the time."""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

from fpdf import FPDF

from .. import config, i18n

log = logging.getLogger(__name__)

FONTS = Path(__file__).resolve().parents[1] / "fonts"
WIDTH = 210 - 2 * 16


def day(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso[:10])
    return d.strftime("%d.%m.%Y") if lang.startswith("de") else d.isoformat()


def _logo() -> Path:
    name = config.settings().get("shop", {}).get("logo", "")
    own = config.ASSETS_DIR / name.rsplit("/", 1)[-1] if name.startswith(("/custom/", "custom/")) else None
    if own and own.is_file() and own.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        return own
    return config.FRONTEND_DIR / "assets/logo-light.png"


def create(consent: dict, name: str) -> bytes:
    form, lang = consent["wording"], consent["lang"]
    texts = i18n.texts(i18n.match(lang))
    pdf = FPDF(format="A4")
    pdf.set_margins(16, 14)
    pdf.set_auto_page_break(True, 14)
    pdf.add_font("D", fname=FONTS / "DejaVuSans.ttf")
    pdf.add_font("D", "B", fname=FONTS / "DejaVuSans-Bold.ttf")
    pdf.set_title(form["title"])
    pdf.set_lang(lang)
    pdf.add_page()

    pdf.set_draw_color(190)

    def text(value: str, size: float = 9, style: str = "", gap: float = 2.0) -> None:
        pdf.set_font("D", style, size)
        pdf.multi_cell(WIDTH, size * 0.5, value, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    try:
        pdf.image(_logo(), w=60, h=14, keep_aspect_ratio=True)
    except Exception as exc:  # noqa: BLE001 – an unusual logo must not prevent the document
        log.warning("Logo not usable in PDF: %s", type(exc).__name__)
    pdf.ln(3)
    text(form["title"], 14, "B")
    text(i18n.fill(texts["consent.greeting"], {"name": name}), 10, "B")
    text(form["intro"])
    for item in form["items"]:
        yes = bool(consent["choices"].get(item["key"]))
        with pdf.unbreakable() as doc:
            doc.set_font("D", "B", 9.5)
            doc.cell(WIDTH - 40, 6, item["label"])
            for chosen, key in ((yes, "consent.yes"), (not yes, "consent.no")):
                doc.set_font("D", "B" if chosen else "", 9.5)
                doc.cell(20, 6, f"{'☒' if chosen else '☐'} {texts[key]}", align="R")
            doc.ln(6)
            doc.set_font("D", "", 8.5)
            doc.multi_cell(WIDTH, 4.2, item["text"], border="B", new_x="LMARGIN", new_y="NEXT")
            doc.ln(2)
    pdf.ln(1)
    for info in form["info"]:
        text(f"{info['title']}: {info['text']}", 7.5, gap=0.8)
    if form.get("policy_url"):
        text(f"{texts['consent.policy']}: {form['policy_url']}", 7.5)
    pdf.ln(3)
    text(i18n.fill(texts["consent.status"], {
        "date": day(consent["signed_on"], lang), "method": texts[f"consent.method.{consent['method']}"],
        "name": consent["signed_by"] or consent["recorded_by"] or "–"}), 9.5, "B")
    return bytes(pdf.output())
