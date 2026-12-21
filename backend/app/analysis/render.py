"""Render the stick figure overlay as an image (for the report and still images).

The browser draws its own overlay in ``frontend/js/overlay.js``; adjust the
colours here accordingly if needed.
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..pose.base import KP_INDEX

# Colours (RGB)
LINE = (255, 255, 255)
JOINT = (255, 196, 0)
ANGLE_COLORS = {
    "knee": (0, 200, 255),
    "hip": (255, 120, 60),
    "shoulder": (160, 120, 255),
    "elbow": (80, 220, 120),
    "ankle": (255, 80, 160),
}
SEGMENTS = [
    ("ear", "shoulder"),
    ("shoulder", "elbow"), ("elbow", "wrist"),
    ("shoulder", "hip"), ("hip", "knee"), ("knee", "ankle"),
    ("ankle", "heel"), ("heel", "foot_index"), ("ankle", "foot_index"),
]
ANGLE_JOINTS = {  # angle -> (a, vertex, c)
    "hip": ("shoulder", "hip", "knee"),
    "knee": ("hip", "knee", "ankle"),
    "ankle": ("knee", "ankle", "foot_index"),
    "shoulder": ("hip", "shoulder", "elbow"),
    "elbow": ("shoulder", "elbow", "wrist"),
}


REAR_POINTS = [f"{s}_{n}" for s in ("left", "right") for n in ("ear", "shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel")]
REAR_SEGMENTS = [
    ("left_shoulder", "right_shoulder"), ("left_hip", "right_hip"),
    *((f"{s}_{a}", f"{s}_{b}") for s in ("left", "right") for a, b in (
        ("shoulder", "elbow"), ("elbow", "wrist"), ("shoulder", "hip"), ("hip", "knee"), ("knee", "ankle"), ("ankle", "heel"))),
]


def _point(frame_lm: list | None, side: str | None, name: str, w: int, h: int):
    if frame_lm is None:
        return None
    i = KP_INDEX[f"{side}_{name}" if side else name] * 3
    x, y = frame_lm[i], frame_lm[i + 1]
    if x is None or y is None:
        return None
    return (x * w, y * h)


def draw_overlay(bgr: np.ndarray, frame_lm: list | None, side: str, angles: dict[str, float | None]) -> np.ndarray:
    h, w = bgr.shape[:2]
    scale = max(w, h) / 1280
    lw = max(2, int(round(4 * scale)))
    img = bgr.copy()
    pts = {n: _point(frame_lm, side, n, w, h) for n in
           ("ear", "shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "foot_index")}

    def ip(p):
        return (int(round(p[0])), int(round(p[1])))

    # Lines (with a dark border for contrast)
    for a, b in SEGMENTS:
        if pts[a] and pts[b]:
            cv2.line(img, ip(pts[a]), ip(pts[b]), (0, 0, 0), lw + 3, cv2.LINE_AA)
    for a, b in SEGMENTS:
        if pts[a] and pts[b]:
            cv2.line(img, ip(pts[a]), ip(pts[b]), LINE[::-1], lw, cv2.LINE_AA)

    # Angle arcs
    r = int(40 * scale)
    for key, (a, v, c) in ANGLE_JOINTS.items():
        if not (pts[a] and pts[v] and pts[c]):
            continue
        a1 = math.degrees(math.atan2(pts[a][1] - pts[v][1], pts[a][0] - pts[v][0]))
        a2 = math.degrees(math.atan2(pts[c][1] - pts[v][1], pts[c][0] - pts[v][0]))
        d = (a2 - a1 + 360) % 360
        if d > 180:
            a1, a2 = a2, a1
            d = 360 - d
        cv2.ellipse(img, ip(pts[v]), (r, r), 0, a1, a1 + d, ANGLE_COLORS[key][::-1], lw, cv2.LINE_AA)

    for p in pts.values():
        if p:
            cv2.circle(img, ip(p), lw + 3, (0, 0, 0), -1, cv2.LINE_AA)
            cv2.circle(img, ip(p), lw + 1, JOINT[::-1], -1, cv2.LINE_AA)

    # Labels with Pillow (degree sign, anti-aliasing)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil)
    font = ImageFont.load_default(size=max(14, int(26 * scale)))
    for key, (a, v, c) in ANGLE_JOINTS.items():
        val = angles.get(key)
        if val is None or not pts[v]:
            continue
        text = f"{val:.0f}°"
        # place the label on the outer side of the angle
        ax, ay = pts[a][0] - pts[v][0], pts[a][1] - pts[v][1]
        cx, cy = pts[c][0] - pts[v][0], pts[c][1] - pts[v][1]
        na, nc = math.hypot(ax, ay) or 1, math.hypot(cx, cy) or 1
        bx, by = ax / na + cx / nc, ay / na + cy / nc
        nb = math.hypot(bx, by) or 1
        off = r * 1.9
        tx, ty = pts[v][0] - bx / nb * off, pts[v][1] - by / nb * off
        box = draw.textbbox((0, 0), text, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        pad = int(6 * scale) + 2
        x0, y0 = tx - tw / 2 - pad, ty - th / 2 - pad
        draw.rounded_rectangle((x0, y0, x0 + tw + 2 * pad, y0 + th + 2 * pad), radius=pad,
                               fill=(20, 20, 20), outline=ANGLE_COLORS[key], width=max(1, lw // 2))
        draw.text((tx - tw / 2 - box[0], ty - th / 2 - box[1]), text, font=font, fill=(255, 255, 255))
    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


def draw_rear_overlay(bgr: np.ndarray, frame_lm: list | None, _side: None, angles: dict[str, float | None]) -> np.ndarray:
    """View from behind: both sides of the body, tilt of pelvis and shoulders."""
    h, w = bgr.shape[:2]
    scale = max(w, h) / 1280
    lw = max(2, int(round(4 * scale)))
    img = bgr.copy()
    pts = {n: _point(frame_lm, None, n, w, h) for n in REAR_POINTS}
    pts = {n: (int(round(p[0])), int(round(p[1]))) for n, p in pts.items() if p}
    marked = {("left_hip", "right_hip"): ("pelvis", ANGLE_COLORS["hip"]),
              ("left_shoulder", "right_shoulder"): ("shoulders", ANGLE_COLORS["shoulder"])}
    for border in (True, False):
        for seg in REAR_SEGMENTS:
            if seg[0] in pts and seg[1] in pts:
                color = marked[seg][1] if seg in marked else LINE
                cv2.line(img, pts[seg[0]], pts[seg[1]], (0, 0, 0) if border else color[::-1],
                         lw + 3 if border else lw, cv2.LINE_AA)
    for p in pts.values():
        cv2.circle(img, p, lw + 3, (0, 0, 0), -1, cv2.LINE_AA)
        cv2.circle(img, p, lw + 1, JOINT[::-1], -1, cv2.LINE_AA)

    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil)
    font = ImageFont.load_default(size=max(14, int(26 * scale)))
    for (a, b), (key, color) in marked.items():
        val = angles.get(key)
        if val is None or a not in pts or b not in pts:
            continue
        text = f"{val:+.1f}°"
        x, y = (pts[a][0] + pts[b][0]) / 2, (pts[a][1] + pts[b][1]) / 2 - 36 * scale
        box = draw.textbbox((x, y), text, font=font, anchor="mm")
        pad = int(6 * scale) + 2
        draw.rounded_rectangle((box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad), radius=pad,
                               fill=(20, 20, 20), outline=color, width=max(1, lw // 2))
        draw.text((x, y), text, font=font, fill=(255, 255, 255), anchor="mm")
    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)
