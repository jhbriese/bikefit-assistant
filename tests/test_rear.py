"""View from behind: pelvis movement from synthetic pose data."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import numpy as np  # noqa: E402

from app.analysis import angles as A, rear  # noqa: E402
from app.analysis.render import draw_rear_overlay  # noqa: E402
from app.pose.base import KEYPOINTS, KP_INDEX  # noqa: E402

FPS, W, H, HIP = 60.0, 1080, 1920, 240   # hip width in pixels


def rider(seconds=10.0, rpm=90.0, tilt=4.0, offset=1.0, sway=6.0, noise=0.0, seed=1):
    """Pelvis tilts by ±tilt° around offset° and moves sideways by ±sway % of the hip width."""
    n = int(seconds * FPS)
    phase = 2 * np.pi * rpm / 60 * np.arange(n) / FPS       # 0 = right leg at the bottom
    lm = np.full((n, len(KEYPOINTS), 3), np.nan)

    def put(name, x, y):
        lm[:, KP_INDEX[name]] = np.stack([x / W, y / H, np.ones(n)], axis=1)

    angle = np.radians(offset + tilt * np.cos(phase))
    cx = W / 2 + sway / 100 * HIP * np.cos(phase)
    for side, sign in (("left", -1), ("right", 1)):
        put(f"{side}_hip", cx + sign * HIP / 2 * np.cos(angle), 900 + sign * HIP / 2 * np.sin(angle))
        put(f"{side}_shoulder", W / 2 + sign * 180 + 0 * phase, 400 + 0 * phase)
        put(f"{side}_ear", W / 2 + sign * 50 + 0 * phase, 250 + 0 * phase)
        put(f"{side}_elbow", W / 2 + sign * 210 + 0 * phase, 600 + 0 * phase)
        for joint, y, amp in (("knee", 1200, 90), ("ankle", 1500, 170), ("heel", 1540, 170)):
            put(f"{side}_{joint}", W / 2 + sign * 110 + 0 * phase, y + sign * amp * np.cos(phase))
    lm[..., :2] += np.random.default_rng(seed).normal(0, noise, lm[..., :2].shape)
    return lm


def analyse(lm):
    lm = A.smooth_landmarks(rear.fix_sides(lm).astype(np.float64), FPS, 0.5)
    ref = rear.reference(lm, W)
    curves = rear.compute_curves(lm, W, H, ref)
    strokes = rear.cycles(lm, H, ref, FPS)
    return lm, curves, strokes, rear.summarize(curves, strokes, FPS)


class RearTests(unittest.TestCase):
    def check(self, s, tol):
        for key, value in (("pelvis_range", 8), ("pelvis_mean", 1), ("pelvis_drop_left", 3), ("pelvis_drop_right", 5),
                           ("pelvis_sway", 12), ("shoulders_range", 0), ("cadence", 90)):
            self.assertAlmostEqual(s[key]["mean"], value, delta=tol * (2 if key == "pelvis_sway" else 1), msg=key)

    def test_known_movement(self):
        _, curves, strokes, s = analyse(rider())
        self.check(s, 0.35)
        self.assertGreaterEqual(len(strokes), 13)
        # strokes start with the right leg at the bottom = largest tilt to the right in this example
        self.assertGreater(curves["pelvis"][strokes[3]["start"]], 4)
        self.assertAlmostEqual(abs(curves["pelvis"][rear.representative_frame(curves, strokes)]), 5, delta=0.4)
        profile = A.cycle_profiles(curves, strokes, keys=rear.CURVES)
        self.assertEqual(set(profile), set(rear.CURVES))
        self.assertGreater(profile["pelvis"][0], profile["pelvis"][50] + 6)

    def test_noise_of_detection(self):
        # random errors of 1–2 pixels raise the ranges (max – min) by about 1°
        self.check(analyse(rider(noise=0.001))[3], 1.5)

    def test_back_mistaken_for_front(self):
        lm = rider()
        order = [KP_INDEX[n.replace("left_", "#").replace("right_", "left_").replace("#", "right_")] for n in KEYPOINTS]
        self.check(analyse(lm[:, order])[3], 0.35)

    def test_nobody_and_standing_still(self):
        _, curves, strokes, s = analyse(np.full((120, len(KEYPOINTS), 3), np.nan))
        self.assertEqual(strokes, [])
        self.assertFalse(any(s.values()))
        self.assertIsNone(rear.representative_frame(curves, strokes))
        still = np.repeat(rider()[:1], 120, axis=0)
        _, _, strokes, s = analyse(still)
        self.assertEqual(strokes, [])
        self.assertAlmostEqual(s["pelvis_mean"]["mean"], 5, delta=0.1)
        self.assertFalse(s["cadence"])

    def test_overlay(self):
        frame = rider()[0]
        flat = [v for p in frame for v in (None if np.isnan(p[0]) else p[0], None if np.isnan(p[1]) else p[1], 1)]
        blank = np.zeros((H, W, 3), np.uint8)
        out = draw_rear_overlay(blank, flat, None, {"pelvis": 5.0, "shoulders": None, "sway": 1.0})
        self.assertGreater(int(out[880:920, 420:660].sum()), 0)
        self.assertEqual(out.shape, blank.shape)
        draw_rear_overlay(blank, None, None, {})


if __name__ == "__main__":
    unittest.main()
