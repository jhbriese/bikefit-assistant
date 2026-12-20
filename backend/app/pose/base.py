"""Common interface for pose detection.

An estimator returns an array (len(KEYPOINTS), 3) per frame with
normalised coordinates x, y (0..1, relative to image width/height) and a
visibility/confidence v (0..1) – or ``None`` if no person was found.
Further backends (e.g. Google Coral / MoveNet) can implement this class.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

# Points relevant for bike fitting (both sides of the body).
KEYPOINTS: list[str] = [
    "nose",
    "left_ear", "right_ear",
    "left_shoulder", "right_shoulder",
    "left_elbow", "right_elbow",
    "left_wrist", "right_wrist",
    "left_hip", "right_hip",
    "left_knee", "right_knee",
    "left_ankle", "right_ankle",
    "left_heel", "right_heel",
    "left_foot_index", "right_foot_index",
]
KP_INDEX = {name: i for i, name in enumerate(KEYPOINTS)}


class PoseEstimator(ABC):
    name = "base"

    @abstractmethod
    def process(self, rgb: np.ndarray, timestamp_ms: int) -> np.ndarray | None:
        """Process an RGB image (H, W, 3, uint8). Timestamps must increase monotonically."""

    def close(self) -> None:  # pragma: no cover - optional
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
