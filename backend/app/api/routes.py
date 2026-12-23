"""REST API (JSON) for the web interface."""
from __future__ import annotations

import json
import shutil
import threading
from datetime import date
from pathlib import Path
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, StringConstraints

from .. import auth, config, db, geometry, i18n, labels, report_pdf, smartfit, worker
from ..analysis import corrections, pipeline
from ..migrations import slug
from ..privacy import consent, document, erase, mail

router = APIRouter(prefix="/api")


def _get(table: str, row_id: int) -> dict:
    row = db.fetch_one(f"SELECT * FROM {table} WHERE id = ?", (row_id,))
    if not row:
        raise i18n.error(404, "error.not_found")
    return row


# --------------------------------------------------------------------------- configuration

@router.get("/config")
def get_config():
    s = config.settings()
    return {
        "shop": s.get("shop", {}),
        "language": i18n.default_lang(),
        "pose_model": s.get("pose", {}).get("model", "full"),
        "extended_body": bool(s.get("fitting", {}).get("extended_body")),
        "measurements": labels.measurements(),
        "metrics": labels.metrics(),
    }


# --------------------------------------------------------------------------- customers

class CustomerIn(BaseModel):
    first_name: str = ""
    last_name: str = ""
    email: str = ""
    phone: str = ""
    birth_year: Optional[int] = None
    height_cm: Optional[float] = None
    inseam_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    sternum_height_cm: Optional[float] = None
    arm_length_cm: Optional[float] = None
    lower_leg_cm: Optional[float] = None
    hip_height_cm: Optional[float] = None
    knee_height_cm: Optional[float] = None
    ankle_height_cm: Optional[float] = None
    upper_arm_cm: Optional[float] = None
    forearm_cm: Optional[float] = None
    shoulder_width_cm: Optional[float] = None
    sit_bone_mm: Optional[float] = None
    notes: str = ""


@router.get("/customers")
def list_customers(q: str = ""):
    like = f"%{q.strip()}%"
    rows = db.fetch_all(
        """SELECT c.*, (SELECT COUNT(*) FROM fittings f WHERE f.customer_id = c.id) AS fitting_count,
                  (SELECT MAX(date) FROM fittings f WHERE f.customer_id = c.id) AS last_fitting,
                  (SELECT choices FROM consents x WHERE x.customer_id = c.id ORDER BY x.id DESC LIMIT 1) AS consent
           FROM customers c
           WHERE c.first_name || ' ' || c.last_name LIKE ? OR c.email LIKE ? OR c.phone LIKE ?
           ORDER BY c.last_name COLLATE NOCASE, c.first_name COLLATE NOCASE""",
        (like, like, like),
    )
    for r in rows:
        r["consent"] = json.loads(r["consent"]) if r["consent"] else None
    return rows


@router.post("/customers")
def create_customer(data: CustomerIn):
    cid = db.insert("customers", {**data.model_dump(), "created_at": db.now()})
    return _get("customers", cid)


@router.get("/customers/{cid}")
def get_customer(cid: int):
    c = _get("customers", cid)
    c["fittings"] = db.fetch_all(
        """SELECT f.*, (SELECT COUNT(*) FROM videos v WHERE v.fitting_id = f.id) AS video_count
           FROM fittings f WHERE customer_id = ? ORDER BY date DESC, id DESC""", (cid,))
    last = consent.current(cid)
    c["consent"] = last["choices"] if last else None
    return c


@router.put("/customers/{cid}")
def update_customer(cid: int, data: CustomerIn):
    old, values = _get("customers", cid), data.model_dump()
    if any(values[k] is not None and values[k] != old[k] for k in db.BODY_FIELDS):
        consent.require(cid, "smartfit")
    db.update("customers", cid, values)
    consent.revoke_links(cid, data.email)
    return _get("customers", cid)


@router.delete("/customers/{cid}")
def delete_customer(cid: int):
    """Permanently delete a customer with everything stored about them."""
    _get("customers", cid)
    erase.customer(cid)
    return {"ok": True}


# --------------------------------------------------------------------------- fittings

class FittingIn(BaseModel):
    date: Optional[str] = None
    fitter: str = ""
    bike_brand: str = ""
    bike_model: str = ""
    bike_size: str = ""
    bike_type: str = ""
    goals: str = ""
    notes: str = ""
    recommendations: str = ""
    measurements_before: dict = {}
    measurements_after: dict = {}


@router.post("/customers/{cid}/fittings")
def create_fitting(cid: int, data: FittingIn, user=Depends(auth.require_user)):
    _get("customers", cid)
    consent.require(cid, "base")
    values = data.model_dump()
    values["date"] = values["date"] or date.today().isoformat()
    values["fitter"] = values["fitter"] or user["display_name"]
    fid = db.insert("fittings", {**values, "customer_id": cid, "created_at": db.now()})
    return get_fitting(fid)


@router.get("/fittings/{fid}")
def get_fitting(fid: int):
    f = _get("fittings", fid)
    f["customer"] = _get("customers", f["customer_id"])
    last = consent.current(f["customer_id"])
    f["consent"] = last["choices"] if last else None
    f["videos"] = list_videos(fid)
    return f


@router.put("/fittings/{fid}")
def update_fitting(fid: int, data: FittingIn):
    old = _get("fittings", fid)
    values = data.model_dump(exclude_unset=True)
    for part in ("measurements_before", "measurements_after"):
        if any(v and v != old[part].get(k) for k, v in values.get(part, {}).items()):
            consent.require(old["customer_id"], "smartfit")
    db.update("fittings", fid, values)
    return get_fitting(fid)


@router.delete("/fittings/{fid}")
def delete_fitting(fid: int):
    _get("fittings", fid)
    erase.fitting(fid)
    return {"ok": True}


# --------------------------------------------------------------------------- SMARTfit report import

IMPORT_FIELDS = ("first_name", "last_name", "birth_year", "height_cm", "weight_kg", "inseam_cm", *db.BODY_FIELDS)


@router.post("/smartfit/parse")
def parse_smartfit(file: UploadFile = File(...)):
    """Read the values of a SMARTfit report for the preview. Nothing is stored."""
    pdf = file.file.read(smartfit.MAX_SIZE + 1)
    if len(pdf) > smartfit.MAX_SIZE:
        raise i18n.error(413, "error.smartfit_too_large")
    try:
        data = smartfit.parse(pdf, file.filename or "")
    except smartfit.ReportError:
        raise i18n.error(400, "error.smartfit_unreadable")
    f, c = data["fitting"], data["customer"]
    f["bike_type"] = _bike_type(f["bike_profile"])
    f["notes"] = _import_notes(f)
    data["matches"] = db.fetch_all(
        """SELECT id, first_name, last_name, birth_year, email FROM customers
           WHERE first_name = ? COLLATE NOCASE AND last_name = ? COLLATE NOCASE
           ORDER BY (birth_year IS ?) DESC, id DESC""",
        (c.get("first_name", ""), c.get("last_name", ""), c.get("birth_year"))) if c.get("last_name") else []
    return data


def _bike_type(profile: str) -> str:
    """Bike type of the shop with the name of the SMARTfit profile (in any language), "" if none fits."""
    wanted = profile.strip().casefold()
    if not wanted:
        return ""
    names = [(p["key"], i18n.texts(lang["code"]).get(labels.profile_key(p["key"]), "").casefold())
             for p in config.metrics_config()["profiles"] for lang in i18n.languages()]
    for test in (lambda n: n == wanted, lambda n: n.startswith(wanted), lambda n: wanted in n):
        if hit := next((k for k, n in names if n and test(n)), None):
            return hit
    return ""


def _import_notes(f: dict) -> str:
    fields = {fl["key"]: fl for g in labels.measurements()["groups"] for fl in g["fields"]}
    short = lambda label: label.split(" (")[0]   # without the explanation in brackets
    rec = " · ".join(f"{short(fields[k]['label'])} {v} {fields[k]['unit']}".strip()
                     for k, v in f["recommended"].items() if k in fields)
    text = i18n.tr("smartfit.notesReport", advisor=f["advisor"] or "–")
    return f"{text}\n{i18n.tr('smartfit.notesRecommendation', values=rec)}" if rec else text


class SmartfitImportIn(BaseModel):
    customer_id: Optional[int] = None   # None: new customer
    customer: CustomerIn
    fitting: FittingIn


@router.post("/smartfit/import")
def import_smartfit(data: SmartfitImportIn, user=Depends(auth.require_user)):
    """Create the fitting from a SMARTfit report, for a new or an existing customer.

    For an existing customer only the supplied name/body values are changed (the interface
    sends those the user chose to take over); contact data and remarks stay as they are."""
    values = {k: v for k, v in data.customer.model_dump(exclude_unset=True).items() if k in IMPORT_FIELDS}
    measured = any(values.get(k) is not None for k in db.BODY_FIELDS) or any(
        v not in (None, "") for part in (data.fitting.measurements_before, data.fitting.measurements_after) for v in part.values())
    cid = data.customer_id
    if cid is not None:
        _get("customers", cid)
        consent.require(cid, "base")
        if measured:
            consent.require(cid, "smartfit")
        db.update("customers", cid, values)
    else:
        if not (values.get("first_name", "") + values.get("last_name", "")).strip():
            raise i18n.error(400, "error.smartfit_no_name")
        cid = db.insert("customers", {**CustomerIn(**values).model_dump(), "created_at": db.now()})
    return create_fitting(cid, data.fitting, user)


# --------------------------------------------------------------------------- videos

@router.get("/fittings/{fid}/videos")
def list_videos(fid: int):
    return [_video_out(v) for v in
            db.fetch_all("SELECT * FROM videos WHERE fitting_id = ? ORDER BY step, view DESC, id", (fid,))]


def _video_out(v: dict) -> dict:
    d = pipeline.video_dir(v["id"])
    if v["error"].startswith("error."):   # "<message key>|<detail>", see worker.py
        key, _, detail = v["error"].partition("|")
        v["error"] = i18n.tr(key, detail=detail)
    v["has_thumb"] = (d / "thumb.jpg").exists()
    return v


@router.post("/fittings/{fid}/videos")
def upload_video(fid: int, file: UploadFile = File(...), label: str = Form(""), notes: str = Form(""),
                 view: Literal["side", "rear"] = Form("side")):
    fitting = _get("fittings", fid)
    consent.require(fitting["customer_id"], "video")
    step = _next_step(fid, view)
    if not label.strip():
        label = i18n.tr("videos.baseline") if step == 0 else i18n.tr("videos.adjustmentN", n=step)
    vid = db.insert("videos", {
        "fitting_id": fid, "step": step, "view": view, "label": label.strip(), "notes": notes,
        "original_name": file.filename or "", "status": "queued", "created_at": db.now(),
    })
    d = pipeline.video_dir(vid)
    d.mkdir(parents=True, exist_ok=True)
    ext = Path(file.filename or "video.mov").suffix.lower() or ".mov"
    with open(d / f"original{ext}", "wb") as out:
        shutil.copyfileobj(file.file, out, length=4 * 1024 * 1024)
    if not db.fetch_one("SELECT id FROM videos WHERE id = ?", (vid,)):   # deleted during the upload
        erase.remove_video_files([vid])
    worker.enqueue(vid)
    return _video_out(_get("videos", vid))


def _next_step(fid: int, view: str) -> int:
    """Steps are counted per camera view: 0 = baseline, then the adjustments."""
    row = db.fetch_one("SELECT COALESCE(MAX(step), -1) AS s FROM videos WHERE fitting_id = ? AND view = ?", (fid, view))
    return int(row["s"]) + 1


class VideoIn(BaseModel):
    label: Optional[str] = None
    notes: Optional[str] = None
    step: Optional[int] = None
    view: Optional[Literal["side", "rear"]] = None
    side_override: Optional[Literal["left", "right", ""]] = None
    report_frame: Optional[int] = None


@router.get("/videos/{vid}")
def get_video(vid: int):
    return _video_out(_get("videos", vid))


@router.put("/videos/{vid}")
def update_video(vid: int, data: VideoIn):
    v = _get("videos", vid)
    values = data.model_dump(exclude_unset=True)
    if "side_override" in values:
        values["side_override"] = values["side_override"] or None
    if values.get("view") in (None, v["view"]):
        values.pop("view", None)
    else:   # recorded with the wrong setting: evaluate again
        values.update(step=_next_step(v["fitting_id"], values["view"]), report_frame=None)
    db.update("videos", vid, values)
    if ("side_override" in values or "view" in values) and v["status"] == "done":
        pipeline.analyze(vid)
    return _video_out(_get("videos", vid))


@router.delete("/videos/{vid}")
def delete_video(vid: int):
    _get("videos", vid)
    erase.video(vid)
    return {"ok": True}


# --------------------------------------------------------------------------- point corrections

_corr_lock = threading.Lock()


class CorrectionIn(BaseModel):
    scope: Literal["frame", "video"]
    frame: int
    points: dict[str, tuple[float, float]]


def _done_video(vid: int) -> dict:
    v = _get("videos", vid)
    if v["status"] != "done":
        raise i18n.error(409, "error.video_not_analysed")
    return v


@router.put("/videos/{vid}/corrections")
def save_corrections(vid: int, data: CorrectionIn):
    """Move joint points (one frame or whole video) and recalculate the metrics."""
    v = _done_video(vid)
    if not 0 <= data.frame < (v["frame_count"] or 0) or not data.points or len(data.points) > 20:
        raise i18n.error(400, "error.correction_invalid")
    d = pipeline.video_dir(vid)
    with _corr_lock:
        pose = json.loads((d / "pose.json").read_text(encoding="utf-8"))
        frames = pose["frames"]
        current = frames[data.frame] if data.frame < len(frames) else None
        try:
            corr = corrections.update(corrections.load(d), data.scope, data.frame, data.points, current)
        except ValueError as exc:
            raise i18n.error(400, str(exc)) from exc
        corrections.save(d, corr)
        pipeline.analyze(vid)
    return _video_out(_get("videos", vid))


@router.delete("/videos/{vid}/corrections")
def reset_corrections(vid: int):
    _done_video(vid)
    d = pipeline.video_dir(vid)
    with _corr_lock:
        corrections.save(d, corrections.empty())
        pipeline.analyze(vid)
    return _video_out(_get("videos", vid))


@router.post("/videos/{vid}/reanalyze")
def reanalyze(vid: int):
    _get("videos", vid)
    worker.enqueue(vid)
    return _get("videos", vid)


NO_STORE = {"Cache-Control": "private, no-store"}   # keep no copies in browsers


def _file(vid: int, name: str, media_type: str) -> FileResponse:
    path = pipeline.video_dir(vid) / name
    if not path.exists():
        raise i18n.error(404, "error.file_not_ready")
    return FileResponse(path, media_type=media_type, headers=NO_STORE)


@router.get("/videos/{vid}/video.mp4")
def video_file(vid: int):
    return _file(vid, "video.mp4", "video/mp4")


@router.get("/videos/{vid}/thumb.jpg")
def video_thumb(vid: int):
    return _file(vid, "thumb.jpg", "image/jpeg")


@router.get("/videos/{vid}/pose.json")
def video_pose(vid: int):
    return _file(vid, "pose.json", "application/json")


@router.get("/videos/{vid}/analysis.json")
def video_analysis(vid: int):
    return _file(vid, "analysis.json", "application/json")


@router.get("/videos/{vid}/frame/{index}.jpg")
def video_frame(vid: int, index: int, overlay: bool = True):
    _get("videos", vid)
    try:
        path = pipeline.render_frame(vid, index, overlay)
    except FileNotFoundError as exc:
        raise i18n.error(404, str(exc)) from exc
    return FileResponse(path, media_type="image/jpeg", headers=NO_STORE)


# --------------------------------------------------------------------------- report

@router.get("/fittings/{fid}/report")
def report(fid: int):
    data = _report_data(fid)
    f = data["fitting"]
    measured = geometry.values(f["measurements_before"]) or geometry.values(f["measurements_after"])
    drawing = geometry.svg(geometry.scene(f["measurements_before"], f["measurements_after"])) if measured else None
    return {**data, "mail": mail.enabled(), "geometry": drawing}


class GeometryIn(BaseModel):
    before: dict = {}
    after: dict = {}


@router.post("/geometry")
def geometry_drawing(data: GeometryIn):
    """Drawing with the SMARTfit measuring points for the values being entered (SVG)."""
    return {"svg": geometry.svg(geometry.scene(data.before, data.after))}


def _report_data(fid: int) -> dict:
    f = get_fitting(fid)
    done = [v for v in f["videos"] if v["status"] == "done" and v["view"] == "side"]
    rear = [v for v in f["videos"] if v["status"] == "done" and v["view"] == "rear"]

    def entry(v: dict | None) -> dict | None:
        if not v:
            return None
        ana_path = pipeline.video_dir(v["id"]) / "analysis.json"
        ana = json.loads(ana_path.read_text(encoding="utf-8")) if ana_path.exists() else {}
        frame = v["report_frame"] if v["report_frame"] is not None else ana.get("report_frame")
        return {
            "id": v["id"], "label": v["label"], "notes": v["notes"], "step": v["step"],
            "side": v["side"], "summary": v["summary"], "profiles": ana.get("profiles", {}),
            "frame": frame,
            "image": f"/api/videos/{v['id']}/frame/{frame}.jpg?overlay=1" if frame is not None else None,
        }

    return {
        "fitting": f,
        "first": entry(done[0]) if done else None,
        "last": entry(done[-1]) if len(done) > 1 else None,
        "rear_first": entry(rear[0]) if rear else None,
        "rear_last": entry(rear[-1]) if len(rear) > 1 else None,
        "steps": [{"label": v["label"], "notes": v["notes"], "step": v["step"]} for v in f["videos"]],
        "config": get_config(),
    }


def _report_pdf(fid: int) -> tuple[str, bytes]:
    data = _report_data(fid)
    f, c = data["fitting"], data["fitting"]["customer"]
    name = f"{slug(i18n.tr('report.title'), set(), 'report')}_{slug(_name(c), set(), 'customer')}_{f['date']}.pdf"
    return name, report_pdf.create(data, i18n.get_lang())


def _name(c: dict) -> str:
    return " ".join(x for x in (c["first_name"], c["last_name"]) if x)


@router.get("/fittings/{fid}/report.pdf")
def report_as_pdf(fid: int):
    name, content = _report_pdf(fid)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


class ReportMailIn(BaseModel):
    to: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")]


@router.post("/fittings/{fid}/report/mail")
def report_mail(fid: int, data: ReportMailIn):
    """Send the report as a PDF, by default to the customer's address (the dialog allows another one)."""
    if not mail.enabled():
        raise i18n.error(400, "error.mail_not_configured")
    name, content = _report_pdf(fid)
    f = _get("fittings", fid)
    c = _get("customers", f["customer_id"])
    values = {"name": _name(c), "shop": config.settings().get("shop", {}).get("name", ""),
              "date": document.day(f["date"], i18n.get_lang())}
    mail.send(data.to.strip(), i18n.tr("report.mail.subject", **values), i18n.tr("report.mail.body", **values), (name, content))
    return {"email": data.to.strip()}
