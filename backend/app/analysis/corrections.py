"""Manual corrections of the joint points (``corrections.json`` per video).

Two kinds:
  offsets  offset per point for the whole video, e.g. if the hip is consistently detected too
           high. Affects all frames and therefore all metrics.
  frames   exact position of a point in a single frame (e.g. for the report image).

Coordinates are normalised as in pose.json (0..1 relative to image width/height).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ..pose.base import KP_INDEX

FILE = "corrections.json"
LIMIT = 0.25  # points may lie slightly outside the image


def empty() -> dict:
    return {"offsets": {}, "frames": {}}


def load(video_dir: Path) -> dict:
    path = video_dir / FILE
    if not path.exists():
        return empty()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty()
    return {"offsets": dict(data.get("offsets") or {}), "frames": dict(data.get("frames") or {})}


def save(video_dir: Path, data: dict) -> None:
    path = video_dir / FILE
    if not data["offsets"] and not data["frames"]:
        path.unlink(missing_ok=True)
        return
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def count(data: dict) -> dict:
    return {"offsets": len(data["offsets"]), "frames": sum(len(p) for p in data["frames"].values())}


def apply(lm: np.ndarray, data: dict) -> np.ndarray:
    """Apply corrections to smoothed landmarks (F, K, 3) (copy)."""
    out = lm.copy()
    for name, (dx, dy) in data["offsets"].items():
        k = KP_INDEX.get(name)
        if k is not None:
            out[:, k, 0] += dx
            out[:, k, 1] += dy
    for f_str, points in data["frames"].items():
        f = int(f_str)
        if not 0 <= f < len(out):
            continue
        for name, (x, y) in points.items():
            k = KP_INDEX.get(name)
            if k is not None:
                out[f, k] = (x, y, 1.0)
    return out


def valid_point(name: str, xy) -> tuple[float, float]:
    if name not in KP_INDEX:
        raise ValueError("error.point_unknown")
    x, y = (float(v) for v in xy)
    if not all(math.isfinite(v) and -LIMIT <= v <= 1 + LIMIT for v in (x, y)):
        raise ValueError("error.point_outside")
    return round(x, 5), round(y, 5)


def update(data: dict, scope: str, frame: int, targets: dict, current: list | None) -> dict:
    """Enter new target positions.

    scope "video": adjust the offset so that the point in ``frame`` is on the target
                   (``current`` = points of this frame as shown so far, flat as in pose.json).
    scope "frame": set the position for this frame only.
    """
    fkey = str(frame)
    for name, xy in targets.items():
        x, y = valid_point(name, xy)
        k = KP_INDEX[name]
        cx = cy = None
        if current is not None and current[k * 3] is not None:
            cx, cy = current[k * 3], current[k * 3 + 1]
        override = data["frames"].get(fkey, {}).get(name)
        if scope == "video" and cx is not None and override is None:
            ox, oy = data["offsets"].get(name, (0.0, 0.0))
            data["offsets"][name] = [round(ox + x - cx, 5), round(oy + y - cy, 5)]
        else:
            # single frame – even if the point was not detected here or has already been set individually
            data["frames"].setdefault(fkey, {})[name] = [x, y]
    return data
