"""Verarbeitungskette für ein hochgeladenes Video.

1. Umwandeln in H.264-MP4 (``video.mp4``)
2. Posen-Erkennung für jedes Bild  -> ``pose_raw.npy``
3. Glätten, Winkel, Kurbelumdrehungen, Kennwerte -> ``pose.json`` + ``analysis.json``
"""
from __future__ import annotations

import json
import logging
import math
import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from .. import config, db
from ..pose.base import KEYPOINTS
from . import angles as A
from . import corrections, media
from .render import draw_overlay

log = logging.getLogger(__name__)


def video_dir(video_id: int) -> Path:
    return config.VIDEOS_DIR / str(video_id)


def find_original(video_id: int) -> Path:
    for p in video_dir(video_id).glob("original.*"):
        return p
    raise FileNotFoundError("Originalvideo fehlt")


def process_video(video_id: int, progress: Callable[[float], None]) -> None:
    d = video_dir(video_id)
    mp4 = d / "video.mp4"

    progress(0.02)
    media.transcode(find_original(video_id), mp4)
    info = media.probe(mp4)
    db.update("videos", video_id, {**info, "duration": info["frame_count"] / info["fps"]})
    progress(0.1)

    raw = run_pose(mp4, info, lambda f: progress(0.1 + 0.85 * f))
    np.save(d / "pose_raw.npy", raw)
    analyze(video_id)
    progress(1.0)


def run_pose(mp4: Path, info: dict, progress: Callable[[float], None]) -> np.ndarray:
    from ..pose.mediapipe_estimator import create_estimator

    fps = info["fps"]
    total = max(1, info["frame_count"])
    frames: list[np.ndarray] = []
    empty = np.full((len(KEYPOINTS), 3), np.nan, dtype=np.float32)
    cap = cv2.VideoCapture(str(mp4))
    thumb_saved = False
    try:
        with create_estimator() as est:
            i = 0
            while True:
                ok, bgr = cap.read()
                if not ok:
                    break
                if not thumb_saved and i >= min(total // 2, int(fps)):
                    _save_thumb(bgr, mp4.parent / "thumb.jpg")
                    thumb_saved = True
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                res = est.process(rgb, int(round(i * 1000 / fps)))
                frames.append(res if res is not None else empty)
                i += 1
                if i % 10 == 0:
                    progress(min(1.0, i / total))
    finally:
        cap.release()
    if not frames:
        raise RuntimeError("Video enthält keine lesbaren Bilder")
    if not thumb_saved:
        f = media.read_frame(mp4, 0)
        if f is not None:
            _save_thumb(f, mp4.parent / "thumb.jpg")
    return np.stack(frames)


def _save_thumb(bgr: np.ndarray, path: Path) -> None:
    h, w = bgr.shape[:2]
    s = 480 / max(h, w)
    small = cv2.resize(bgr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(path), small, [cv2.IMWRITE_JPEG_QUALITY, 80])


def analyze(video_id: int) -> dict:
    """Winkel/Kennwerte aus den gespeicherten Rohdaten (neu) berechnen.

    Schnell – wird auch beim Wechsel der Körperseite aufgerufen.
    """
    d = video_dir(video_id)
    row = db.fetch_one("SELECT * FROM videos WHERE id = ?", (video_id,))
    raw = np.load(d / "pose_raw.npy")
    fps, w, h = row["fps"], row["width"], row["height"]
    min_vis = float(config.settings().get("pose", {}).get("min_visibility", 0.5))

    auto_side = A.detect_side(raw)
    side = row.get("side_override") or auto_side
    lm = A.smooth_landmarks(raw.astype(np.float64), fps, min_vis)
    corr = corrections.load(d)
    lm = corrections.apply(lm, corr)
    ang = A.compute_angles(lm, w, h, side)
    cycles = A.detect_cycles(ang["knee"], fps)
    summary = A.summarize(ang, cycles, fps)
    profiles = A.cycle_profiles(ang, cycles)
    rep = A.representative_frame(ang, cycles)
    detected = float(np.mean(~np.isnan(raw[:, 0, 0]))) if len(raw) else 0.0

    pose_json = {
        "fps": fps, "width": w, "height": h, "frame_count": int(len(lm)),
        "keypoints": KEYPOINTS,
        "frames": [_flat(f) for f in lm],
    }
    analysis = {
        "side": side, "auto_side": auto_side, "fps": fps, "frame_count": int(len(lm)),
        "detection_rate": round(detected, 3),
        "angles": {k: A.to_json_series(v) for k, v in ang.items()},
        "cycles": cycles, "summary": summary, "profiles": profiles,
        "report_frame": rep,
        "corrections": corrections.count(corr),
        "rev": int(time.time() * 1000),   # ändert sich bei jeder Neuberechnung (z. B. für das Display)
    }
    _write_json(d / "pose.json", pose_json)
    _write_json(d / "analysis.json", analysis)
    db.update("videos", video_id, {"side": side, "summary": summary})
    # zwischengespeicherte Standbilder verwerfen (Seite/Winkel können sich geändert haben)
    for f in (d / "frames").glob("*.jpg") if (d / "frames").exists() else []:
        f.unlink(missing_ok=True)
    return analysis


def _flat(frame: np.ndarray) -> list | None:
    if np.isnan(frame[:, :2]).all():
        return None
    out = []
    for x, y, v in frame:
        if math.isnan(x) or math.isnan(y):
            out += [None, None, 0]
        else:
            out += [round(float(x), 4), round(float(y), 4), round(float(v), 2)]
    return out


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def render_frame(video_id: int, index: int, overlay: bool = True) -> Path:
    """Standbild (optional mit Overlay) als JPEG erzeugen und zwischenspeichern."""
    d = video_dir(video_id)
    out_dir = d / "frames"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{index}{'_o' if overlay else ''}.jpg"
    if out.exists():
        return out
    bgr = media.read_frame(d / "video.mp4", index)
    if bgr is None:
        raise FileNotFoundError("Bild nicht vorhanden")
    if overlay and (d / "analysis.json").exists():
        pose = json.loads((d / "pose.json").read_text(encoding="utf-8"))
        ana = json.loads((d / "analysis.json").read_text(encoding="utf-8"))
        idx = min(index, len(pose["frames"]) - 1)
        angles = {k: ana["angles"][k][idx] for k in ("knee", "hip", "shoulder", "elbow", "ankle")}
        bgr = draw_overlay(bgr, pose["frames"][idx], ana["side"], angles)
    cv2.imwrite(str(out), bgr, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out
