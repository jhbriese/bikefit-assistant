"""Read a SMARTfit fitting report (PDF) as the start of a fitting.

The report contains the customer data, the body measurements of the BodyScan and the seat
position on the SMARTfit (initial measurement, recommendation, final measurement). Only the
values are kept; the PDF itself is not stored.

The seat position is measured the SMARTfit way (e.g. saddle height to the middle of the saddle),
so it goes into its own fields (``sf_*``, mm) instead of the shop's own saddle and cockpit fields.
"""
from __future__ import annotations

import io
import re
import unicodedata
from datetime import date
from pathlib import PurePath

MAX_SIZE = 10 * 1024 * 1024

NUM = r"([+-]?\d+(?:[.,]\d+)?)\s*(cm|mm|kg)"
# body measurements: report label → (customer field, unit of the field)
BODY = {
    "Körpergröße": ("height_cm", "cm"),
    "Gewicht": ("weight_kg", "kg"),
    "Brustbeinhöhe": ("sternum_height_cm", "cm"),
    "Armlänge": ("arm_length_cm", "cm"),
    "Innenbeinlänge": ("inseam_cm", "cm"),
    "Unterschenkellänge": ("lower_leg_cm", "cm"),
    "Schulterbreite": ("shoulder_width_cm", "cm"),
    "Sitzbeinhöckerbreite": ("sit_bone_mm", "mm"),
}
# seat position: columns of the comparison table (fields of the "smartfit" group)
SEAT = ("sf_seat_height", "sf_saddle_position", "sf_seat_length", "sf_bar_height")
ROWS = {"Eingangsmessung": "before", "Empfehlung": "recommended", "Endmessung": "after"}


class ReportError(ValueError):
    pass


def text_of(pdf: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
    if not pdf.startswith(b"%PDF"):
        raise ReportError("not a PDF")
    try:
        reader = PdfReader(io.BytesIO(pdf))
        if reader.is_encrypted:
            raise ReportError("encrypted")
        pages = [p.extract_text() or "" for p in reader.pages[:10]]
    except (PdfReadError, ValueError, KeyError, TypeError) as e:
        raise ReportError(str(e)) from e
    # "Radproﬁl": ligatures and other compatibility characters as plain letters
    return unicodedata.normalize("NFKC", "\n".join(pages))


def _value(num: str, unit: str, target: str) -> float:
    v = float(num.replace(",", "."))
    if unit == target or "kg" in (unit, target):
        return v
    return v * 10 if (unit, target) == ("cm", "mm") else v / 10


def _mm(num: str, unit: str) -> int:
    return round(_value(num, unit, "mm"))


def parse(pdf: bytes, filename: str = "") -> dict:
    return parse_text(text_of(pdf), filename)


def parse_text(text: str, filename: str = "") -> dict:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    field = lambda label: next((m[1].strip() for ln in lines if (m := re.match(rf"{label} (.+)$", ln))), "")

    customer: dict = {}
    name = field("Name")
    if name:
        first, _, last = name.rpartition(" ")
        customer["first_name"], customer["last_name"] = first, last
    if m := re.search(r"(\d{4})\s*$", field("Geburtsjahr")):
        customer["birth_year"] = int(m[1])
    for label, (key, unit) in BODY.items():
        for ln in lines:
            if m := re.match(rf"(?:\d+\. )?{label} {NUM}", ln):
                customer[key] = round(_value(m[1], m[2], unit), 1)
                break

    seat: dict[str, dict[str, int]] = {}
    for ln in lines:
        m = re.match(rf"({'|'.join(ROWS)}) " + " ".join([NUM] * len(SEAT)) + "$", ln)
        if m:
            nums = m.groups()[1:]
            seat[ROWS[m[1]]] = {k: _mm(nums[2 * i], nums[2 * i + 1]) for i, k in enumerate(SEAT)}

    if not customer and not seat:
        raise ReportError("no SMARTfit data")

    when = next((m for ln in lines if (m := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", ln))), None)
    try:
        report_date = date(int(when[3]), int(when[2]), int(when[1])).isoformat() if when else ""
    except ValueError:
        report_date = ""
    return {
        "customer": customer,
        "fitting": {
            "date": report_date,
            "bike_profile": field("Radprofil"),
            "bike_model": bike_from_filename(filename),
            "advisor": field("Beraten von"),
            **{k: seat.get(k, {}) for k in ROWS.values()},
        },
    }


def bike_from_filename(filename: str) -> str:
    """SMARTfit names the file ``<Name>_<YYYY-MM-DD>_<bike>.pdf``."""
    m = re.match(r".+?_\d{4}-\d{2}-\d{2}_(.+)$", PurePath(filename or "").stem)
    return m[1].replace("_", " ").strip()[:100] if m else ""
