"""Data export for a customer (right of access and data portability, Art. 15 and 20 GDPR).

A ZIP file with a readable page (``index.html``), all data in a machine-readable form
(``data.json``) and the videos. It is streamed, so its size does not matter.
"""
from __future__ import annotations

import json
import time
import zipfile
from html import escape
from pathlib import Path
from typing import Iterator

from .. import config, db, labels
from ..analysis import pipeline
from ..i18n import tr
from . import consent

CHUNK = 1024 * 1024
CUSTOMER_FIELDS = {
    "first_name": "customer.firstName", "last_name": "customer.lastName", "email": "customer.email",
    "phone": "customer.phone", "birth_year": "customer.birthYear", "height_cm": "customer.height",
    "inseam_cm": "customer.inseam", "weight_kg": "customer.weight",
    "sternum_height_cm": "customer.sternum", "arm_length_cm": "customer.arm", "lower_leg_cm": "customer.lowerLeg", "hip_height_cm": "customer.hip", "knee_height_cm": "customer.knee", "ankle_height_cm": "customer.ankle",
    "upper_arm_cm": "customer.upperArm", "forearm_cm": "customer.forearm", "shoulder_width_cm": "customer.shoulderWidth", "sit_bone_mm": "customer.sitBone",
    "notes": "customer.notes", "created_at": "export.created",
}
FITTING_FIELDS = {
    "fitter": "fitting.fitter", "bike_type": "fitting.bikeType", "bike_brand": "fitting.brand", "bike_model": "fitting.model",
    "bike_size": "fitting.size", "goals": "fitting.goals", "recommendations": "export.recommendations", "notes": "export.notes",
}


def collect(customer_id: int) -> tuple[dict, list[tuple[str, Path]]]:
    """All data stored about a customer and the files belonging to it (path in ZIP, file)."""
    customer = db.fetch_one("SELECT * FROM customers WHERE id = ?", (customer_id,))
    fittings = db.fetch_all("SELECT * FROM fittings WHERE customer_id = ? ORDER BY date, id", (customer_id,))
    files: list[tuple[str, Path]] = []
    for f in fittings:
        f["videos"] = db.fetch_all("SELECT * FROM videos WHERE fitting_id = ? ORDER BY step, id", (f["id"],))
        for v in f["videos"]:
            folder = f"videos/{v['id']}"
            v["files"] = []
            frame = v["report_frame"]
            if v["status"] == "done":
                try:
                    if frame is None:
                        path = pipeline.video_dir(v["id"]) / "analysis.json"
                        frame = json.loads(path.read_text(encoding="utf-8")).get("report_frame")
                    if frame is not None:
                        files.append((f"{folder}/image.jpg", pipeline.render_frame(v["id"], frame)))
                        v["files"].append(f"{folder}/image.jpg")
                except (OSError, ValueError):
                    pass   # the export must not fail because of a missing picture
            d = pipeline.video_dir(v["id"])
            for path in sorted(d.iterdir()) if d.exists() else []:
                if path.is_file() and path.suffix not in (".tmp", ".npy") and ".tmp." not in path.name:
                    files.append((f"{folder}/{path.name}", path))
                    v["files"].append(f"{folder}/{path.name}")
    links = db.fetch_all("SELECT created_at, expires_at, on_site, sent_to, sent_at, answered_at FROM consent_links "
                         "WHERE customer_id = ?", (customer_id,))
    return {"exported_at": db.now(), "customer": customer, "consents": consent.history(customer_id),
            "consent_links": links, "fittings": fittings}, files


# --------------------------------------------------------------------------- readable page

def _table(rows: list[tuple]) -> str:
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c)).replace(chr(10), '<br>')}</td>" for c in r) + "</tr>"
                   for r in rows)
    return f"<table>{body}</table>"


def _facts(row: dict, fields: dict[str, str]) -> str:
    return _table([(tr(key), row[k]) for k, key in fields.items() if row.get(k) not in (None, "")])


def _measurements(f: dict) -> str:
    before, after = f["measurements_before"], f["measurements_after"]
    names = {x["key"]: (x["label"], x["unit"]) for g in labels.measurements()["groups"] for x in g["fields"]}
    rows = []
    for key in dict.fromkeys([*names, *before, *after]):
        if before.get(key) or after.get(key):
            label, unit = names.get(key, (key, ""))
            rows.append((f"{label} ({unit})" if unit else label, before.get(key) or "–", after.get(key) or "–"))
    if not rows:
        return ""
    return f"<h4>{escape(tr('fitting.secMeasure'))}</h4>" + _table(
        [(tr("measure.field"), tr("common.before"), tr("common.after")), *rows])


def _video(v: dict, names: dict[str, str]) -> str:
    rows = [(names.get(k, k), f"{s['mean']:g} (±{s['std']:g})") for k, s in v["summary"].items() if s]
    view = tr("view.rear" if v["view"] == "rear" else "view.side")
    parts = [f"<h4>{escape(v['label'])} – {escape(view)}</h4>", f"<p>{escape(v['notes'] or '')}</p>"]
    if any(p.endswith("/image.jpg") for p in v["files"]):
        parts.append(f'<img src="videos/{v["id"]}/image.jpg" alt="">')
    media = [p for p in v["files"] if p.endswith("video.mp4") or "/original." in p]
    parts.append("<p>" + " · ".join(f'<a href="{escape(p)}">{escape(p)}</a>' for p in media) + "</p>")
    return "".join(parts) + (_table(rows) if rows else "")


def _consent(c: dict) -> str:
    rows = [(i["label"], tr("consent.yes" if c["choices"].get(i["key"]) else "consent.no"), i["text"])
            for i in c["wording"]["items"]]
    who = f"{c['signed_on']} · {tr('consent.method.' + c['method'])}" + (f" · {c['signed_by']}" if c["signed_by"] else "")
    return f"<h4>{escape(who)}</h4>" + _table(rows)


def page(data: dict, lang: str) -> str:
    c, form = data["customer"], consent.form(lang)
    metrics = labels.metrics()
    names = {m["key"]: m["label"] for m in metrics["metrics"]}
    types = {p["key"]: p["label"] for p in metrics["profiles"]}
    name = f"{c['first_name']} {c['last_name']}".strip()
    parts = [
        f"<h1>{escape(tr('export.title'))}</h1>",
        f"<p><strong>{escape(name)}</strong> · {escape(data['exported_at'].replace('T', ' '))}</p>",
        f"<p>{escape(tr('export.intro'))}</p>",
        f"<h2>{escape(tr('customer.data'))}</h2>", _facts(c, CUSTOMER_FIELDS),
        f"<h2>{escape(tr('export.info'))}</h2>",
        *(f"<h4>{escape(i['title'])}</h4><p>{escape(i['text'])}</p>" for i in form["info"]),
        f"<h4>{escape(tr('export.purposes'))}</h4><p>{escape(tr('export.purposes.text'))}</p>",
        f"<h2>{escape(tr('consent.heading'))}</h2>",
        *([_consent(x) for x in data["consents"]] or [f"<p>{escape(tr('consent.missing'))}</p>"]),
    ]
    for f in data["fittings"]:
        shown = {**f, "bike_type": types.get(f["bike_type"], f["bike_type"])}
        parts += [f"<h2>{escape(tr('fitting.of', date=f['date']))}</h2>", _facts(shown, FITTING_FIELDS),
                  _measurements(f), *(_video(v, names) for v in f["videos"])]
    style = ("body{font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#161a22}"
             "table{border-collapse:collapse;width:100%}td{border-bottom:1px solid #e2e5ea;padding:.3rem .5rem;"
             "vertical-align:top}h2{margin-top:2.2rem}img{max-width:100%;max-height:420px}")
    return (f'<!doctype html><html lang="{escape(lang)}"><head><meta charset="utf-8"><title>{escape(tr("export.title"))}'
            f"</title><style>{style}</style></head><body>{''.join(parts)}</body></html>")


# --------------------------------------------------------------------------- ZIP stream

class _Buffer:
    """Write-only target for zipfile that hands out what has been written so far."""

    def __init__(self) -> None:
        self._parts: list[bytes] = []

    def write(self, data) -> int:
        self._parts.append(bytes(data))
        return len(data)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        out, self._parts = b"".join(self._parts), []
        return out


def stream(texts: dict[str, str], files: list[tuple[str, Path]]) -> Iterator[bytes]:
    buf = _Buffer()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for name, text in texts.items():
            zf.writestr(name, text, compress_type=zipfile.ZIP_DEFLATED)
            yield buf.take()
        for name, path in files:
            info = zipfile.ZipInfo(name, time.localtime()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED if path.suffix == ".json" else zipfile.ZIP_STORED
            with open(path, "rb") as src, zf.open(info, "w", force_zip64=path.stat().st_size > 2**31 - 1) as dst:
                while chunk := src.read(CHUNK):
                    dst.write(chunk)
                    yield buf.take()
            yield buf.take()
    yield buf.take()
