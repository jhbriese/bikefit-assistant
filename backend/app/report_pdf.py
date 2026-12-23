"""Final report as a PDF (A4) – for devices that cannot print the page (iPad web app) and for e-mails.

Same content as the report page (frontend/js/views/report.js); colours come from the theme.
"""
from __future__ import annotations

import logging
import re

from fpdf import FPDF
from PIL import Image

from . import config, geometry, i18n
from .analysis import pipeline
from .privacy.document import FONTS, _logo, day

log = logging.getLogger(__name__)

MARGIN = 14
WIDTH = 210 - 2 * MARGIN
COLORS = {"accent-ink": "#ffffff", "accent": "#0f9d8f", "accent-soft": "#e3f4f2", "ok": "#16a34a", "low": "#d97706", "high": "#dc2626",
          "v1": "#8a94a6", "v2": "#0f9d8f", "muted": "#6b7280", "border": "#e2e5ea", "surface-2": "#f8f9fb"}


INK = (27, 31, 39)
GEO_W = 92   # width of the drawing in the report (mm)
# geometry drawing: class → (colour, line width in mm of the bike, opacity, dashes); as .geo in app.css
GEO_STYLE = {"wheel": ("muted", 7, .45, None), "rim": ("muted", 3, .35, None), "hub": ("muted", 3, .35, None),
             "frame": ("muted", 14, .55, None), "fork": ("muted", 14, .55, None), "post": ("muted", 11, .55, None),
             "part": ("text", 13, .8, None), "ghost": ("v1", 6, 1, (14, 12)), "dim": ("accent", 6, 1, None),
             "guide": ("accent", 3, .8, (3, 10))}


def colors() -> dict[str, tuple[int, int, int]]:
    """Colours of the theme (own theme.css if there is one)."""
    out = dict(COLORS)
    for path in (config.FRONTEND_DIR / "css/theme.css", config.CUSTOM_CSS_DIR / "theme.css"):
        try:
            css = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for name, value in re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\b", css):
            if name in out:
                out[name] = value
    return {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k, v in out.items()}


def drawing(pdf: FPDF, sc: dict, x: float, y: float, w: float, col: dict) -> float:
    """Draw a geometry scene (geometry.scene) with its top left corner at x, y; returns the height."""
    bx, by, bw, bh = sc["box"]
    k = w / bw
    pos = lambda p: (x + (p[0] - bx) * k, y + (by + bh - p[1]) * k)   # noqa: E731
    # on white paper: transparency mixed with white; dark lines regardless of the theme's text colour
    mix = lambda c, a: tuple(round(v * a + 255 * (1 - a)) for v in (INK if c == "text" else col[c]))   # noqa: E731

    def stroke(cls):
        c, width, alpha, dash = GEO_STYLE[cls]
        pdf.set_draw_color(*mix(c, alpha))
        pdf.set_line_width(width * k)
        pdf.set_dash_pattern(*(d * k for d in dash) if dash else ())

    def circle(c, r, style):
        cx, cy = pos(c)
        pdf.ellipse(cx - r * k, cy - r * k, 2 * r * k, 2 * r * k, style=style)

    for it in sc["items"]:
        cls = it.get("cls")
        if it["t"] == "line":
            stroke(cls)
            pdf.line(*pos(it["a"]), *pos(it["b"]))
        elif it["t"] == "poly":
            stroke(cls)
            pdf.polyline([pos(p) for p in it["pts"]])
        elif cls == "grip":
            pdf.set_fill_color(*mix("text", .8))
            circle(it["c"], it["r"], "F")
        elif cls == "point":
            pdf.set_dash_pattern()
            pdf.set_fill_color(*col["accent"])
            pdf.set_draw_color(255)
            pdf.set_line_width(4 * k)
            circle(it["c"], it["r"], "DF")
        elif it["t"] == "badge":
            pdf.set_dash_pattern()
            pdf.set_fill_color(*col["accent"])
            pdf.set_draw_color(255)
            pdf.set_line_width(5 * k)
            circle(it["c"], it["r"], "DF")
            cx, cy = pos(it["c"])
            pdf.set_font("D", "B", 34 * k * 72 / 25.4)
            pdf.set_text_color(*col["accent-ink"])
            pdf.set_xy(cx - it["r"] * k, cy - it["r"] * k)
            pdf.cell(2 * it["r"] * k, 2 * it["r"] * k, str(it["n"]), align="C")
        else:
            stroke(cls)
            circle(it["c"], it["r"], "D")
    pdf.set_dash_pattern()
    return bh * k


class Report(FPDF):
    footer_text = ""

    def footer(self):
        self.set_y(-11)
        self.set_font("D", "", 7)
        self.set_text_color(120)
        self.cell(WIDTH - 20, 5, self.footer_text)
        self.cell(20, 5, f"{self.page_no()}/{{nb}}", align="R")


def create(data: dict, lang: str) -> bytes:
    texts = i18n.texts(lang)
    tr = lambda key, **kw: i18n.fill(texts.get(key, key), kw)   # noqa: E731
    col = colors()
    de = lang.startswith("de")

    def num(v, digits=0) -> str:
        s = f"{v:.{digits}f}"
        return s.replace(".", ",") if de else s

    f, cfg = data["fitting"], data["config"]
    c, shop = f["customer"], cfg["shop"]
    name = " ".join(x for x in (c["first_name"], c["last_name"]) if x)

    pdf = Report(format="A4")
    pdf.footer_text = " · ".join(x for x in (shop.get(k, "") for k in ("name", "address", "phone", "email", "website")) if x)
    pdf.set_margins(MARGIN, 12)
    pdf.set_auto_page_break(True, 16)
    pdf.add_font("D", fname=FONTS / "DejaVuSans.ttf")
    pdf.add_font("D", "B", fname=FONTS / "DejaVuSans-Bold.ttf")
    pdf.set_title(f"{tr('report.title')} – {name}")
    pdf.set_lang(lang)
    pdf.add_page()

    def color(key):
        pdf.set_text_color(*col[key]) if isinstance(key, str) else pdf.set_text_color(key)

    def heading(text: str, space: float = 45) -> None:
        if pdf.get_y() + space > pdf.h - 16:
            pdf.add_page()
        pdf.ln(4)
        pdf.set_font("D", "B", 11)
        color(30)
        pdf.cell(WIDTH, 7, text, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*col["accent-soft"])
        pdf.set_line_width(0.6)
        pdf.line(MARGIN, pdf.get_y(), MARGIN + WIDTH, pdf.get_y())
        pdf.ln(2.5)

    def paragraph(text: str, size: float = 9.5) -> None:
        pdf.set_font("D", "", size)
        color(30)
        pdf.multi_cell(WIDTH, size * 0.5, text, new_x="LMARGIN", new_y="NEXT")

    # ------------------------------------------------------------ head
    top = pdf.get_y()
    pdf.set_font("D", "B", 20)
    color("accent")
    pdf.cell(110, 10, tr("report.title"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("D", "B", 10.5)
    color(30)
    pdf.cell(110, 6, f"{name} · {day(f['date'], lang)}", new_x="LMARGIN", new_y="NEXT")
    logo_h = 0
    try:
        logo = _logo()
        with Image.open(logo) as im:
            ratio = im.width / im.height
        lw, logo_h = (min(45, 16 * ratio), min(16, 45 / ratio))   # wide logos up to 45 mm, square ones 16 mm
        pdf.image(logo, x=MARGIN + WIDTH - lw, y=top, w=lw, h=logo_h)
    except Exception as exc:  # noqa: BLE001 – an unusual logo must not prevent the report
        log.warning("Logo not usable in PDF: %s", type(exc).__name__)
    pdf.set_xy(MARGIN + 100, top + logo_h + 1.5)
    pdf.set_font("D", "B", 9)
    color(30)
    pdf.cell(WIDTH - 100, 4.5, shop.get("name", ""), align="R", new_x="LEFT", new_y="NEXT")
    pdf.set_font("D", "", 7.5)
    color("muted")
    pdf.multi_cell(WIDTH - 100, 3.6, shop.get("address", ""), align="R")
    pdf.set_y(max(pdf.get_y(), top + 17))
    pdf.set_draw_color(*col["accent"])
    pdf.set_line_width(0.9)
    pdf.line(MARGIN, pdf.get_y() + 1, MARGIN + WIDTH, pdf.get_y() + 1)
    pdf.ln(5)

    # ------------------------------------------------------------ facts
    profiles = {p["key"]: p for p in cfg["metrics"]["profiles"]}
    bike = " · ".join(x for x in (profiles.get(f["bike_type"], {}).get("label") or f["bike_type"], f["bike_brand"], f["bike_model"],
                                  f["bike_size"] and tr("report.size", s=f["bike_size"])) if x)
    facts = [(tr("report.bike"), bike or "–"), (tr("fitting.fitter"), f["fitter"] or "–"),
             (tr("report.height"), f"{num(c['height_cm'])} cm" if c.get("height_cm") else "–"),
             (tr("report.inseam"), f"{num(c['inseam_cm'], 1)} cm" if c.get("inseam_cm") else "–")]
    unit, y, x = (WIDTH - 3 * 3) / 5, pdf.get_y(), MARGIN   # the bike gets two parts of the width
    for i, (label, value) in enumerate(facts):
        box = unit * 2 if i == 0 else unit
        pdf.set_fill_color(*col["surface-2"])
        pdf.rect(x, y, box, 13, style="F")
        pdf.set_xy(x + 2, y + 1.5)
        pdf.set_font("D", "", 7)
        color("muted")
        pdf.cell(box - 4, 4, label)
        pdf.set_xy(x + 2, y + 6)
        pdf.set_font("D", "B", 9)
        color(30)
        while pdf.get_string_width(value) > box - 4:
            value = value[:-2] + "…"
        pdf.cell(box - 4, 5, value)
        x += box + 3
    pdf.set_y(y + 15)

    if f["goals"]:
        heading(tr("report.goals"), 15)
        paragraph(f["goals"])

    # ------------------------------------------------------------ images, angles, curves
    targets = profiles.get(f["bike_type"]) or (cfg["metrics"]["profiles"] or [{}])[0]
    targets = targets.get("targets", {})
    metrics = [{**m, "target": targets.get(m["key"])} for m in cfg["metrics"]["metrics"] if not m.get("hidden") and m["key"] != "cadence"]

    def images(one, two):
        items = [(e, label) for e, label in ((one, tr("common.before")), (two, tr("common.after"))) if e and e.get("frame") is not None]
        if not items:
            return
        w = (WIDTH - 6) / 2
        sizes = []
        for e, _ in items:
            try:
                path = pipeline.render_frame(e["id"], e["frame"], True)
            except FileNotFoundError:
                continue
            with Image.open(path) as im:
                sizes.append((path, e, min(w * im.height / im.width, 105)))
        if not sizes:
            return
        hmax = max(s[2] for s in sizes)
        if pdf.get_y() + hmax + 8 > pdf.h - 16:
            pdf.add_page()
        y = pdf.get_y()
        for i, (path, e, _) in enumerate(sizes):
            x = MARGIN + i * (w + 6)
            pdf.set_fill_color(0)
            pdf.rect(x, y, w, hmax, style="F")
            pdf.image(path, x=x, y=y, w=w, h=hmax, keep_aspect_ratio=True)
            pdf.set_xy(x, y + hmax + 1)
            pdf.set_font("D", "B", 8)
            color("muted")
            label = items[[it[0] for it in items].index(e)][1]
            pdf.cell(w, 4, f"{label} – {e['label']}")
        pdf.set_y(y + hmax + 6)

    def rating(v, target):
        if v is None or not target:
            return 30
        return "ok" if target[0] <= v <= target[1] else ("low" if v < target[0] else "high")

    def table(head: list[str], rows: list[list], widths: list[float]) -> None:
        """rows: cells as text or (text, colour, bold)"""
        pdf.set_font("D", "B", 8)
        color("muted")
        for i, (text, w) in enumerate(zip(head, widths)):
            pdf.cell(w, 6, text, align="L" if i == 0 else "R")
        pdf.ln(6)
        pdf.set_draw_color(*col["border"])
        pdf.set_line_width(0.2)
        for row in rows:
            if pdf.get_y() > pdf.h - 24:
                pdf.add_page()
            pdf.line(MARGIN, pdf.get_y(), MARGIN + sum(widths), pdf.get_y())
            for i, (cell, w) in enumerate(zip(row, widths)):
                text, tone, bold = cell if isinstance(cell, tuple) else (cell, 30, False)
                pdf.set_font("D", "B" if bold else "", 8.5)
                color(tone)
                pdf.cell(w, 6, text, align="L" if i == 0 else "R")
            pdf.ln(6)

    def angle_table(one, two, digits, note, title=""):
        rows = []
        for m in metrics:
            a = (one or {}).get("summary", {}).get(m["key"], {}).get("mean")
            b = (two or {}).get("summary", {}).get(m["key"], {}).get("mean")
            if a is None and b is None:
                continue
            unit = " %" if m["key"] == "pelvis_sway" else "°"
            val = lambda v: "–" if v is None else f"{num(v, digits)}{unit}"   # noqa: E731
            tg = m["target"]
            row = [m["label"], (f"{num(tg[0], 0)}–{num(tg[1], 0)}{unit}" if tg else "", "muted", False),
                   (val(a), rating(a, tg), True)]
            if two:
                row += [(val(b), rating(b, tg), True),
                        f"{'+' if b - a > 0 else ''}{val(b - a)}" if a is not None and b is not None else ""]
            rows.append(row)
        if not rows:
            return
        if title:
            heading(title)
        head = [tr("report.angle"), tr("report.guide"), tr("common.before")] + ([tr("common.after"), tr("report.change")] if two else [])
        if not any(r[1][0] for r in rows):   # no target ranges: no column
            rows, head = [[r[0], *r[2:]] for r in rows], [head[0], *head[2:]]
        table(head, rows, [WIDTH - (len(head) - 1) * 28] + [28] * (len(head) - 1))
        pdf.ln(1)
        pdf.set_font("D", "", 7.5)
        color("muted")
        pdf.multi_cell(WIDTH, 3.6, note, new_x="LMARGIN", new_y="NEXT")

    def chart(x, y, w, h, title, series, fine=False, unit="°"):
        pdf.set_xy(x, y)
        size = 8.5
        pdf.set_font("D", "B", size)
        while pdf.get_string_width(title) > w and size > 6.5:
            size -= 0.5
            pdf.set_font("D", "B", size)
        while pdf.get_string_width(title) > w:
            title = title[:-2] + "…"
        color(30)
        pdf.cell(w, 5, title)
        y += 6
        h -= 6
        values = [v for _, _, vals in series for v in vals if v is not None]
        if not values:
            return
        lo, hi = min(values), max(values)
        span = max(2 if fine else 10, hi - lo)
        step = next((s for s in (0.5, 1, 2, 5, 10, 20) if span / s <= 6), 50) if fine else 10
        lo = (int((lo - span * 0.08) // step)) * step
        hi = (-int(-(hi + span * 0.08) // step)) * step
        grid = step if fine else (20 if (hi - lo) / 10 > 10 else 10)
        left, bottom = x + 11, y + h - 5
        X = lambda i, n: left + i / max(n - 1, 1) * (x + w - left)   # noqa: E731
        Y = lambda v: y + (1 - (v - lo) / (hi - lo)) * (bottom - y)   # noqa: E731
        pdf.set_line_width(0.15)
        pdf.set_draw_color(*col["border"])
        pdf.set_font("D", "", 6)
        color("muted")
        v = lo
        while v <= hi + 1e-9:
            pdf.line(left, Y(v), x + w, Y(v))
            pdf.set_xy(x, Y(v) - 1.5)
            pdf.cell(10, 3, f"{num(v, 1 if grid % 1 else 0)}{unit.strip() if unit == ' %' else unit}", align="R")
            v += grid
        for k in range(5):
            pdf.set_xy(left + k / 4 * (x + w - left) - 6, bottom + 0.8)
            pdf.cell(12, 3, f"{k * 25} %", align="L" if k == 0 else "R" if k == 4 else "C")
        for _, key, vals in series:
            pdf.set_draw_color(*col[key])
            pdf.set_line_width(0.5)
            if key == "v1":
                pdf.set_dash_pattern(dash=1.5, gap=1)
            pts = []
            for i, v in enumerate(vals + [None]):
                if v is None:
                    if len(pts) > 1:
                        pdf.polyline(pts)
                    pts = []
                else:
                    pts.append((X(i, len(vals)), Y(v)))
            pdf.set_dash_pattern()
        # legend
        pdf.set_xy(left, y + h + 0.5)
        for label, key, _ in series:
            pdf.set_draw_color(*col[key])
            pdf.set_line_width(0.7)
            pdf.line(pdf.get_x(), pdf.get_y() + 1.8, pdf.get_x() + 5, pdf.get_y() + 1.8)
            pdf.set_x(pdf.get_x() + 6)
            pdf.cell(pdf.get_string_width(label) + 5, 3.6, label)

    def charts(one, two, items):
        boxes = []
        for key, title in items:
            series = [(lbl, k, e["profiles"][key]) for lbl, k, e in ((tr("common.before"), "v1", one), (tr("common.after"), "v2", two))
                      if e and e.get("profiles", {}).get(key)]
            if series:
                boxes.append((title, series, key))
        if not boxes:
            return
        if pdf.get_y() + 52 > pdf.h - 16:
            pdf.add_page()
        y, w = pdf.get_y(), (WIDTH - 8) / 2
        for i, (title, series, key) in enumerate(boxes[:2]):
            fine = key in ("pelvis", "shoulders", "sway")
            chart(MARGIN + i * (w + 8), y, w, 46, title, series, fine, " %" if key == "sway" else "°")
        pdf.set_y(y + 52)

    first, last = data["first"], data["last"]
    if first or last:
        heading(tr("report.position"), 100)
        images(first, last)
    if first or last:
        angle_table(first, last, 0, tr("report.anglesNote"), tr("report.angles"))
    if first and first.get("profiles", {}).get("knee"):
        heading(tr("report.profile"), 60)
        charts(first, last, [("knee", tr("report.kneeAngle")), ("hip", tr("report.hipAngle"))])

    rf, rl = data["rear_first"], data["rear_last"]
    if rf:
        heading(tr("report.rear"), 100)
        images(rf, rl)
        angle_table(rf, rl, 1, tr("report.rearNote"))
        if rf.get("profiles", {}).get("pelvis"):
            pdf.ln(3)
            charts(rf, rl, [("pelvis", f"{tr('report.pelvisTilt')} ({tr('compare.profileHintRear')})"),
                            ("sway", f"{tr('angle.sway')} ({tr('unit.hipWidth')})")])

    # ------------------------------------------------------------ measurements, adjustments, recommendations
    mb, ma = f["measurements_before"] or {}, f["measurements_after"] or {}

    def parse(v):
        try:
            return float(str(v).strip().replace(",", "."))
        except ValueError:
            return None

    def fmt_m(v, unit):
        if v in (None, ""):
            return "–"
        n = parse(v)
        return str(v) if n is None else f"{num(n, 0 if n == int(n) else 1)} {unit}".strip()

    def geo(sc, dashed):
        """Drawing of the seat position with the explanation of the measuring points (like SMARTfit)."""
        w = GEO_W
        hgt = sc["box"][3] * w / sc["box"][2]
        top = pdf.get_y() + 1
        drawing(pdf, sc, MARGIN, top, w, col)
        fields = {fl["key"]: fl for g in cfg["measurements"]["groups"] for fl in g["fields"]}
        x, lw = MARGIN + w + 8, WIDTH - w - 8
        pdf.set_xy(x, top + 2)
        pdf.set_font("D", "B", 9.5)
        color(30)
        pdf.cell(lw, 6, tr("geo.title"), new_x="LEFT", new_y="NEXT")
        pdf.ln(1)
        for n, key in enumerate(geometry.FIELDS, 1):
            if key not in fields:
                continue
            m = re.match(r"^(.*?)\s*\((.*)\)\s*$", fields[key]["label"])
            name, expl = (m[1], m[2]) if m else (fields[key]["label"], "")
            y = pdf.get_y()
            pdf.set_fill_color(*col["accent"])
            pdf.ellipse(x, y + 0.4, 4.2, 4.2, style="F")
            pdf.set_font("D", "B", 7)
            color("accent-ink")
            pdf.set_xy(x, y + 0.4)
            pdf.cell(4.2, 4.2, str(n), align="C")
            pdf.set_xy(x + 6.5, y)
            pdf.set_font("D", "B", 8.5)
            color(30)
            pdf.cell(lw - 6.5, 5, name, new_x="LEFT", new_y="NEXT")
            if expl:
                pdf.set_font("D", "", 7.5)
                color("muted")
                pdf.multi_cell(lw - 6.5, 3.6, expl, new_x="LEFT", new_y="NEXT")
            pdf.set_x(x)
            pdf.ln(1.8)
        if dashed:
            pdf.set_x(x)
            pdf.set_font("D", "", 7.5)
            color("muted")
            pdf.multi_cell(lw, 3.6, tr("geo.before"), new_x="LEFT", new_y="NEXT")
        pdf.set_y(max(pdf.get_y(), top + hgt) + 3)

    rows = []
    for g in cfg["measurements"]["groups"]:
        for fl in g["fields"]:
            if not (mb.get(fl["key"]) or ma.get(fl["key"])):
                continue
            a, b = parse(mb.get(fl["key"])), parse(ma.get(fl["key"]))
            d = b - a if a is not None and b is not None else None
            delta = "" if d is None else "–" if d == 0 else f"{'+' if d > 0 else ''}{num(d, 0 if d == int(d) else 1)} {fl['unit']}".strip()
            n = geometry.FIELDS.index(fl["key"]) + 1 if fl["key"] in geometry.FIELDS else 0
            rows.append([f"{'①②③④'[n - 1]} {fl['label']}" if n else fl["label"], fmt_m(mb.get(fl["key"]), fl["unit"]), fmt_m(ma.get(fl["key"]), fl["unit"]),
                         (delta, "accent" if d else 30, bool(d))])
    if rows:
        sc = geometry.scene(mb, ma) if geometry.values(mb) or geometry.values(ma) else None
        heading(tr("report.measurements"), 30 + (GEO_W * sc["box"][3] / sc["box"][2] if sc else 0))
        if sc:
            geo(sc, bool(geometry.values(mb) and geometry.values(ma)))
        table([tr("measure.field"), tr("common.before"), tr("common.after"), tr("report.change")], rows, [WIDTH - 3 * 30, 30, 30, 30])

    # the same adjustment filmed from both sides is listed once
    steps = []
    for s in data["steps"]:
        if s["step"] > 0 and not any((x["label"], x["notes"]) == (s["label"], s["notes"]) for x in steps):
            steps.append(s)
    if steps:
        heading(tr("report.adjustments"), 20)
        color(30)
        for i, s in enumerate(steps, 1):
            pdf.set_font("D", "B", 9)
            pdf.cell(7, 5, f"{i}.")
            pdf.set_left_margin(MARGIN + 7)
            pdf.write(5, s["label"])
            pdf.set_font("D", "", 9)
            if s["notes"]:
                pdf.write(5, f" – {s['notes']}")
            pdf.set_left_margin(MARGIN)
            pdf.ln(6)
    if f["recommendations"]:
        heading(tr("report.recommendations"), 20)
        paragraph(f["recommendations"])
    return bytes(pdf.output())
