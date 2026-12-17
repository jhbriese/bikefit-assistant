"""Gemeinsame Schnittstelle für Posen-Erkennung.

Ein Estimator liefert pro Bild ein Array (len(KEYPOINTS), 3) mit
normalisierten Koordinaten x, y (0..1, bezogen auf Bildbreite/-höhe) und einer
Sichtbarkeit/Konfidenz v (0..1) – oder ``None``, wenn keine Person gefunden wurde.
Weitere Backends (z. B. Google Coral / MoveNet) können diese Klasse implementieren.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

# Für das Bike-Fitting relevante Punkte (beide Körperseiten).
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
        """Ein RGB-Bild (H, W, 3, uint8) verarbeiten. Zeitstempel monoton steigend."""

    def close(self) -> None:  # pragma: no cover - optional
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
