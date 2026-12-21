"""Analysis of videos filmed from behind: movement of the pelvis while pedalling.

Curves (image coordinates, y downwards):
  pelvis     line left hip → right hip relative to horizontal, positive = right side lower
  shoulders  line left shoulder → right shoulder, positive = right side lower
  sway       sideways position of the hip centre relative to its median, in % of the hip width,
             positive = to the right

A 2D camera cannot separate tilting from rotation of the pelvis, and the hip points are
estimates of the pose model. The values are suited to before/after comparisons.
"""
from __future__ import annotations

import math

import numpy as np

from ..pose.base import KEYPOINTS, KP_INDEX
from .angles import _nan, _stats, detect_cycles

CURVES = ["pelvis", "shoulders", "sway"]
METRIC_KEYS = ["pelvis_range", "pelvis_mean", "pelvis_drop_left", "pelvis_drop_right",
               "pelvis_sway", "shoulders_range"]


def fix_sides(lm: np.ndarray) -> np.ndarray:
    """Seen from behind, the left side of the body is on the left. Swap the points if the
    pose model mistook the back for the front."""
    left, right = KP_INDEX["left_hip"], KP_INDEX["right_hip"]
    d = lm[:, right, 0] - lm[:, left, 0]
    if np.isnan(d).all() or np.nanmedian(d) >= 0:
        return lm
    mirror = {"left_": "right_", "right_": "left_"}
    order = [KP_INDEX.get(mirror.get(n.split("_")[0] + "_", "") + n.split("_", 1)[-1], i)
             for i, n in enumerate(KEYPOINTS)]
    return lm[:, order]


def reference(lm: np.ndarray, width: int) -> dict:
    """Median hip centre and hip width in pixels; basis of the sway curve."""
    left, right = (lm[:, KP_INDEX[f"{s}_hip"], 0] * width for s in ("left", "right"))
    if np.isnan(left + right).all():
        return {"x": None, "width": None}
    return {"x": round(float(np.nanmedian((left + right) / 2)), 2),
            "width": round(float(np.nanmedian(np.abs(right - left))), 2)}


def compute_curves(lm: np.ndarray, width: int, height: int, ref: dict) -> dict[str, np.ndarray]:
    px = lm[..., :2] * np.array([width, height], dtype=np.float64)

    def tilt(name: str) -> np.ndarray:
        d = px[:, KP_INDEX[f"right_{name}"]] - px[:, KP_INDEX[f"left_{name}"]]
        return np.degrees(np.arctan2(d[:, 1], np.abs(d[:, 0])))

    centre = (px[:, KP_INDEX["left_hip"], 0] + px[:, KP_INDEX["right_hip"], 0]) / 2
    sway = (centre - ref["x"]) / ref["width"] * 100 if ref["width"] else np.full(len(lm), np.nan)
    return {"pelvis": tilt("hip"), "shoulders": tilt("shoulder"), "sway": sway}


def cycles(lm: np.ndarray, height: int, ref: dict, fps: float) -> list[dict]:
    """Pedal strokes from the alternating height of both legs; they start with the right leg down."""
    if not ref["width"]:
        return []
    legs = [(lm[:, KP_INDEX[f"right_{n}"], 1] - lm[:, KP_INDEX[f"left_{n}"], 1]) * height / ref["width"] * 100
            for n in ("knee", "ankle", "heel")]
    usable = [x for x in legs if np.isnan(x).mean() < 0.3]
    if not usable:
        return []
    signal = max(usable, key=lambda x: float(np.nanstd(x)))
    return detect_cycles(signal, fps)


def summarize(curves: dict[str, np.ndarray], strokes: list[dict], fps: float) -> dict:
    per: dict[str, list[float]] = {k: [] for k in (*METRIC_KEYS, "cadence")}
    whole = [{"start": 0, "end": len(curves["pelvis"]) - 1}]
    for c in strokes or whole:
        part = {k: v[c["start"]:c["end"] + 1] for k, v in curves.items()}
        low, high = _nan(np.nanmin, part["pelvis"]), _nan(np.nanmax, part["pelvis"])
        per["pelvis_range"].append(high - low)
        per["pelvis_mean"].append(_nan(np.nanmean, part["pelvis"]))
        per["pelvis_drop_left"].append(max(0.0, -low) if not math.isnan(low) else low)
        per["pelvis_drop_right"].append(max(0.0, high) if not math.isnan(high) else high)
        per["pelvis_sway"].append(_nan(np.nanmax, part["sway"]) - _nan(np.nanmin, part["sway"]))
        per["shoulders_range"].append(_nan(np.nanmax, part["shoulders"]) - _nan(np.nanmin, part["shoulders"]))
        if strokes:
            per["cadence"].append(60.0 * fps / (c["end"] - c["start"]))
    return {k: _stats(v) for k, v in per.items()}


def representative_frame(curves: dict[str, np.ndarray], strokes: list[dict]) -> int | None:
    """Frame with the strongest tilt in the pedal stroke whose range is closest to the median."""
    pelvis = curves["pelvis"]
    parts = [(c["start"], pelvis[c["start"]:c["end"] + 1]) for c in strokes] or [(0, pelvis)]
    parts = [(s, p) for s, p in parts if not np.isnan(p).all()]
    if not parts:
        return None
    ranges = [float(np.nanmax(p) - np.nanmin(p)) for _, p in parts]
    start, part = parts[int(np.argmin(np.abs(np.array(ranges) - np.median(ranges))))]
    return start + int(np.nanargmax(np.abs(part)))
