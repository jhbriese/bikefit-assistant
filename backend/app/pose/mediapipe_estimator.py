"""Posen-Erkennung mit Google MediaPipe Pose Landmarker (BlazePose, 33 Punkte).

BlazePose liefert – anders als MoveNet – auch Ferse und Fußspitze, die für den
Fußwinkel benötigt werden.
"""
from __future__ import annotations

import logging
import urllib.request
from pathlib import Path

import numpy as np

from .. import config
from .base import KEYPOINTS, PoseEstimator

log = logging.getLogger(__name__)

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_{v}/float16/latest/pose_landmarker_{v}.task"
)

# Index der Punkte im 33er BlazePose-Modell
_MP_INDEX = {
    "nose": 0,
    "left_ear": 7, "right_ear": 8,
    "left_shoulder": 11, "right_shoulder": 12,
    "left_elbow": 13, "right_elbow": 14,
    "left_wrist": 15, "right_wrist": 16,
    "left_hip": 23, "right_hip": 24,
    "left_knee": 25, "right_knee": 26,
    "left_ankle": 27, "right_ankle": 28,
    "left_heel": 29, "right_heel": 30,
    "left_foot_index": 31, "right_foot_index": 32,
}
_SELECT = [_MP_INDEX[n] for n in KEYPOINTS]


def model_path(variant: str) -> Path:
    path = config.MODELS_DIR / f"pose_landmarker_{variant}.task"
    if not path.exists():
        config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
        url = MODEL_URL.format(v=variant)
        log.info("Lade Posen-Modell %s herunter …", url)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.rename(path)
    return path


class MediaPipeEstimator(PoseEstimator):
    name = "mediapipe"

    def __init__(self, variant: str = "full", min_confidence: float = 0.5):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        options = vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path(variant))),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=min_confidence,
            min_pose_presence_confidence=min_confidence,
            min_tracking_confidence=min_confidence,
        )
        self._landmarker = vision.PoseLandmarker.create_from_options(options)

    def process(self, rgb: np.ndarray, timestamp_ms: int) -> np.ndarray | None:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        if not result.pose_landmarks:
            return None
        lms = result.pose_landmarks[0]
        out = np.empty((len(KEYPOINTS), 3), dtype=np.float32)
        for i, idx in enumerate(_SELECT):
            lm = lms[idx]
            vis = lm.visibility if lm.visibility is not None else 1.0
            out[i] = (lm.x, lm.y, vis)
        return out

    def close(self) -> None:
        self._landmarker.close()


def create_estimator() -> PoseEstimator:
    cfg = config.settings().get("pose", {})
    return MediaPipeEstimator(variant=cfg.get("model", "full"))
