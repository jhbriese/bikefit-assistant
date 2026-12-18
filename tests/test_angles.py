"""Prüft Winkel- und Zyklusberechnung mit einer synthetischen Tretbewegung.

    python -m unittest discover tests
"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.analysis import angles as A  # noqa: E402
from app.pose.base import KEYPOINTS, KP_INDEX  # noqa: E402

THIGH, SHANK, CRANK = 0.43, 0.43, 0.17
HIP = np.array([0.40, 0.30])
BB = np.array([0.55, 0.92])  # Tretlager (Bildkoordinaten, y nach unten)


def knee_pos(hip, ankle):
    d = np.linalg.norm(ankle - hip)
    a = (THIGH**2 - SHANK**2 + d**2) / (2 * d)
    hgt = math.sqrt(max(THIGH**2 - a**2, 0))
    u = (ankle - hip) / d
    perp = np.array([u[1], -u[0]])  # Knie zeigt nach vorne (rechts)
    p = hip + a * u + hgt * perp
    if p[0] < hip[0]:
        p = hip + a * u - hgt * perp
    return p


def synth(fps=60.0, seconds=10.0, rpm=90.0):
    n = int(fps * seconds)
    lm = np.zeros((n, len(KEYPOINTS), 3))
    lm[:, :, 2] = 0.1  # linke Seite kaum sichtbar
    expected = []
    for i in range(n):
        phi = 2 * math.pi * rpm / 60 * i / fps
        ankle = BB + CRANK * np.array([math.sin(phi), -math.cos(phi)])
        knee = knee_pos(HIP, ankle)
        pts = {
            "hip": HIP, "knee": knee, "ankle": ankle,
            "heel": ankle + [-0.06, 0.01], "foot_index": ankle + [0.12, 0.03],
            "shoulder": HIP + [0.40, -0.30], "elbow": HIP + [0.55, -0.10], "wrist": HIP + [0.70, -0.05],
            "ear": HIP + [0.50, -0.38],
        }
        for name, p in pts.items():
            lm[i, KP_INDEX[f"right_{name}"]] = (*p, 0.99)
        d = np.linalg.norm(ankle - HIP)
        expected.append(math.degrees(math.acos((THIGH**2 + SHANK**2 - d**2) / (2 * THIGH * SHANK))))
    return lm, np.array(expected)


class AngleTests(unittest.TestCase):
    def setUp(self):
        self.fps = 60.0
        self.lm, self.expected = synth(self.fps)

    def test_side(self):
        self.assertEqual(A.detect_side(self.lm), "right")

    def test_knee_angle_matches_geometry(self):
        lm = A.smooth_landmarks(self.lm, self.fps, 0.5)
        ang = A.compute_angles(lm, 1000, 1000, "right")
        err = np.nanmax(np.abs(ang["knee"] - self.expected))
        self.assertLess(err, 0.5)

    def test_cycles_and_summary(self):
        lm = A.smooth_landmarks(self.lm, self.fps, 0.5)
        ang = A.compute_angles(lm, 1000, 1000, "right")
        cycles = A.detect_cycles(ang["knee"], self.fps)
        self.assertGreaterEqual(len(cycles), 13)  # 15 Umdrehungen in 10 s
        s = A.summarize(ang, cycles, self.fps)
        self.assertAlmostEqual(s["cadence"]["mean"], 90, delta=1.5)
        self.assertAlmostEqual(s["knee_ext"]["mean"], self.expected.max(), delta=0.7)
        self.assertAlmostEqual(s["knee_flex"]["mean"], self.expected.min(), delta=0.7)
        prof = A.cycle_profiles(ang, cycles)
        self.assertEqual(len(prof["knee"]), 101)

    def test_non_square_pixels(self):
        # Normalisierte Koordinaten bei 16:9 -> Winkel müssen in Pixeln berechnet werden
        lm = self.lm.copy()
        lm[..., 0] = lm[..., 0] * 1000 / 1920
        ang = A.compute_angles(lm, 1920, 1000, "right")
        self.assertLess(np.nanmax(np.abs(ang["knee"] - self.expected)), 0.01)


if __name__ == "__main__":
    unittest.main()
