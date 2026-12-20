"""Video helpers: conversion to browser-compatible H.264 MP4, reading frames."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

from .. import config


def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg  # ships its own ffmpeg binary

    return imageio_ffmpeg.get_ffmpeg_exe()


def transcode(src: Path, dst: Path) -> None:
    """Convert iPad videos (HEVC/MOV, possibly rotated) to H.264 MP4 with a constant frame rate.

    - rotation from the metadata is applied (portrait/landscape is always right)
    - constant frame rate so that frame index = time * fps is exact
    - no sound, faststart for quick playback in the browser
    """
    vcfg = config.settings().get("video", {})
    m = int(vcfg.get("max_dimension", 1920))
    crf = str(vcfg.get("crf", 20))
    scale = f"scale='if(gte(iw,ih),min({m},iw),-2)':'if(gte(iw,ih),-2,min({m},ih))'"
    tmp = dst.with_suffix(".tmp.mp4")
    cmd = [
        ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-vf", f"{scale},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", crf,
        "-fps_mode", "cfr",
        "-movflags", "+faststart",
        "-an",
        str(tmp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"error.video_convert|{proc.stderr.strip()[-400:]}")
    tmp.replace(dst)


def probe(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError("error.video_open")
    info = {
        "fps": float(cap.get(cv2.CAP_PROP_FPS) or 30.0),
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        "frame_count": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
    }
    cap.release()
    return info


def read_frame(path: Path, index: int) -> np.ndarray | None:
    """Read a single frame (BGR)."""
    cap = cv2.VideoCapture(str(path))
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, index))
        ok, frame = cap.read()
        return frame if ok else None
    finally:
        cap.release()
