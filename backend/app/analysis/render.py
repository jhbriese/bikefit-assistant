"""Strichmännchen-Overlay als Bild rendern (für Bericht und Standbilder).

Die Darstellung im Browser erfolgt separat in ``frontend/js/overlay.js``; Farben
hier bei Bedarf entsprechend anpassen.
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..pose.base import KP_INDEX

# Farben (RGB)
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
ANGLE_JOINTS = {  # Winkel -> (a, Scheitel, c)
    "hip": ("shoulder", "hip", "knee"),
    "knee": ("hip", "knee", "ankle"),
    "ankle": ("knee", "ankle", "foot_index"),
    "shoulder": ("hip", "shoulder", "elbow"),
    "elbow": ("shoulder", "elbow", "wrist"),
}


def _point(frame_lm: list | None, side: str, name: str, w: int, h: int):
    if frame_lm is None:
        return None
    i = KP_INDEX[f"{side}_{name}"] * 3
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

    # Linien (mit dunklem Rand für Kontrast)
    for a, b in SEGMENTS:
        if pts[a] and pts[b]:
            cv2.line(img, ip(pts[a]), ip(pts[b]), (0, 0, 0), lw + 3, cv2.LINE_AA)
    for a, b in SEGMENTS:
        if pts[a] and pts[b]:
            cv2.line(img, ip(pts[a]), ip(pts[b]), LINE[::-1], lw, cv2.LINE_AA)

    # Winkelbögen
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

    # Beschriftungen mit Pillow (Gradzeichen, Kantenglättung)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil)
    font = ImageFont.load_default(size=max(14, int(26 * scale)))
    for key, (a, v, c) in ANGLE_JOINTS.items():
        val = angles.get(key)
        if val is None or not pts[v]:
            continue
        text = f"{val:.0f}°"
        # Label auf die Außenseite des Winkels setzen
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
