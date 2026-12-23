"""Geometry drawing: side view of a bike with the four SMARTfit measuring points.

The seat position is drawn to scale from the values (mm): bottom bracket at the origin,
x forwards, y upwards. The frame is a generic one that fits the position. Missing values
are replaced by typical ones, so the drawing also explains the points of an empty fitting.

``scene()`` returns drawing primitives; the report PDF draws them with fpdf, the interface
gets them as SVG (``svg()``), styled by the page (frontend/css/app.css, ``.geo``).
"""
from __future__ import annotations

import math

FIELDS = ("sf_seat_height", "sf_saddle_position", "sf_seat_length", "sf_bar_height")
TYPICAL = {"sf_seat_height": 740.0, "sf_saddle_position": 180.0, "sf_seat_length": 620.0, "sf_bar_height": -60.0}
LIMITS = {"sf_seat_height": (450, 1000), "sf_saddle_position": (-100, 350),
          "sf_seat_length": (300, 950), "sf_bar_height": (-300, 250)}
WHEEL = 340        # radius of a 28" wheel with tyre
AXLE = 70          # axles above the bottom bracket (bottom bracket drop)
CHAINSTAY = 410
FORK = 370        # height of the fork crown above the axle
HEAD_ANGLE = math.radians(72)


def number(v) -> float | None:
    try:
        return float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def values(measurements: dict | None) -> dict[str, float]:
    """The SMARTfit values of a fitting part that are numbers."""
    out = {}
    for k in FIELDS:
        n = number((measurements or {}).get(k))
        if n is not None:
            out[k] = n
    return out


def _position(vals: dict[str, float]) -> tuple[tuple[float, float], tuple[float, float]]:
    """Middle of the saddle and of the grip; missing or odd values are replaced/limited."""
    v = {k: min(max(vals.get(k, TYPICAL[k]), LIMITS[k][0]), LIMITS[k][1]) for k in FIELDS}
    height, setback = v["sf_seat_height"], min(v["sf_saddle_position"], v["sf_seat_height"] * 0.6)
    saddle = (-setback, math.sqrt(height ** 2 - setback ** 2))
    grip = (saddle[0] + v["sf_seat_length"], saddle[1] + v["sf_bar_height"])
    return saddle, grip


def _saddle(s, cls):
    x, y = s
    return {"t": "poly", "pts": [(x - 135, y + 10), (x - 95, y + 2), (x, y), (x + 135, y - 6)], "cls": cls}


def scene(before: dict | None, after: dict | None) -> dict:
    """Primitives of the drawing. ``before``/``after``: measurements of the fitting.

    The bike shows the final position (after; before if there is none). If both are there and
    differ, the saddle and grip of the initial position are drawn dashed."""
    vb, va = values(before), values(after)
    ref = va or vb
    saddle, grip = _position(ref)
    items: list[dict] = []
    add = items.append
    line = lambda a, b, cls: add({"t": "line", "a": a, "b": b, "cls": cls})   # noqa: E731

    # ---------------------------------------------------------------- frame
    rear = (-CHAINSTAY, AXLE)
    head_top = (grip[0] - 150, min(grip[1] - 60, saddle[1] - 40))
    axis = (math.cos(HEAD_ANGLE), -math.sin(HEAD_ANGLE))
    # fork of a fixed length, the head tube takes up the rest of the height
    head = max(110, (head_top[1] - AXLE - FORK) / math.sin(HEAD_ANGLE))
    head_bottom = (head_top[0] + head * axis[0], head_top[1] + head * axis[1])
    front = (max(head_bottom[0] + FORK / math.tan(HEAD_ANGLE) + 45, 560), AXLE)
    length = math.hypot(*saddle)
    seat_dir = (saddle[0] / length, saddle[1] / length)
    seat_top = (seat_dir[0] * length * 0.7, seat_dir[1] * length * 0.7)
    stays = (seat_dir[0] * length * 0.66, seat_dir[1] * length * 0.66)
    post_top = (saddle[0] - seat_dir[0] * 40, saddle[1] - seat_dir[1] * 40)

    for c in (rear, front):
        add({"t": "circle", "c": c, "r": WHEEL, "cls": "wheel"})
        add({"t": "circle", "c": c, "r": WHEEL - 28, "cls": "rim"})
        add({"t": "circle", "c": c, "r": 12, "cls": "hub"})
    add({"t": "circle", "c": (0, 0), "r": 95, "cls": "rim"})
    line((0, 0), rear, "frame")
    line(rear, stays, "frame")
    line((0, 0), seat_top, "frame")
    line(seat_top, (head_top[0] + 30 * axis[0], head_top[1] + 30 * axis[1]), "frame")
    line((0, 0), (head_bottom[0] - 20 * axis[0], head_bottom[1] - 20 * axis[1]), "frame")
    line(head_top, head_bottom, "frame")
    line(head_bottom, front, "fork")
    line(seat_top, post_top, "post")
    crank = (172 * math.cos(math.radians(-35)), 172 * math.sin(math.radians(-35)))
    line((0, 0), crank, "part")
    line((crank[0] - 45, crank[1]), (crank[0] + 45, crank[1]), "part")
    line(head_top, grip, "part")
    add(_saddle(saddle, "part"))
    add({"t": "circle", "c": grip, "r": 14, "cls": "grip"})

    # ---------------------------------------------------------------- initial position
    if vb and va:
        s0, g0 = _position(vb)
        if math.dist(s0, saddle) > 1 or math.dist(g0, grip) > 1:
            add(_saddle(s0, "ghost"))
            line((0, 0), s0, "ghost")
            line(head_top, g0, "ghost")
            add({"t": "circle", "c": g0, "r": 14, "cls": "ghost"})

    # ---------------------------------------------------------------- measuring points
    ground = AXLE - WHEEL
    low = ground + 115
    top = max(saddle[1], grip[1]) + 95
    side = max(grip[0], front[0] - WHEEL * 0.4) + 80
    badges = []
    # 1 seat height: bottom bracket – middle of the saddle
    line((0, 0), saddle, "dim")
    badges.append((1, (saddle[0] * 0.45 - 40, saddle[1] * 0.45)))
    # 2 saddle position: plumb line from the middle of the saddle to the bottom bracket
    line(saddle, (saddle[0], low - 25), "guide")
    line((0, 0), (0, low - 25), "guide")
    line((saddle[0], low), (0, low), "dim")
    badges.append((2, (saddle[0] / 2, low)))
    # 3 seat length: middle of the saddle – middle of the grip, horizontal
    line(saddle, (saddle[0], top + 25), "guide")
    line(grip, (grip[0], top + 25), "guide")
    line((saddle[0], top), (grip[0], top), "dim")
    badges.append((3, ((saddle[0] + grip[0]) / 2, top)))
    # 4 bar height: grip compared with the saddle, vertical
    line(saddle, (side + 25, saddle[1]), "guide")
    line(grip, (side + 25, grip[1]), "guide")
    line((side, saddle[1]), (side, grip[1]), "dim")
    badges.append((4, (side + 50, (saddle[1] + grip[1]) / 2)))
    for p in ((0, 0), saddle, grip):
        add({"t": "circle", "c": p, "r": 9, "cls": "point"})
    for n, c in badges:
        add({"t": "badge", "c": c, "r": 30, "n": n})

    x0 = min(rear[0] - WHEEL, saddle[0] - 160) - 20
    x1 = max(front[0] + WHEEL, side + 75) + 20
    y0, y1 = ground - 20, top + 40
    return {"box": (x0, y0, x1 - x0, y1 - y0), "items": items}


def svg(sc: dict) -> str:
    """SVG of a scene (y upwards → SVG y downwards); classes are styled by the page."""
    x0, y0, w, hgt = sc["box"]
    top = y0 + hgt
    p = lambda pt: f"{pt[0]:.0f},{top - pt[1]:.0f}"   # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {hgt:.0f}" class="geo">',
           f'<g transform="translate({-x0:.0f},0)">']
    for it in sc["items"]:
        cls = it.get("cls", "")
        if it["t"] == "line":
            a, b = p(it["a"]).split(","), p(it["b"]).split(",")
            out.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" class="{cls}"/>')
        elif it["t"] == "poly":
            out.append(f'<polyline points="{" ".join(p(q) for q in it["pts"])}" class="{cls}"/>')
        elif it["t"] == "circle":
            cx, cy = p(it["c"]).split(",")
            out.append(f'<circle cx="{cx}" cy="{cy}" r="{it["r"]}" class="{cls}"/>')
        elif it["t"] == "badge":
            cx, cy = p(it["c"]).split(",")
            out.append(f'<circle cx="{cx}" cy="{cy}" r="{it["r"]}" class="num"/>'
                       f'<text x="{cx}" y="{cy}" class="num-t">{it["n"]}</text>')
    out.append("</g></svg>")
    return "".join(out)
