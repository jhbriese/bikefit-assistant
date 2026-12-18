"""Manuelle Korrekturen der Gelenkpunkte."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.analysis import corrections as C  # noqa: E402
from app.pose.base import KEYPOINTS, KP_INDEX  # noqa: E402


def flat(lm_frame):
    out = []
    for x, y, v in lm_frame:
        out += [None, None, 0] if np.isnan(x) else [float(x), float(y), float(v)]
    return out


class CorrectionTests(unittest.TestCase):
    def setUp(self):
        self.lm = np.zeros((5, len(KEYPOINTS), 3))
        self.lm[..., 0] = 0.5
        self.lm[..., 1] = 0.4
        self.lm[..., 2] = 0.9
        self.hip = KP_INDEX["left_hip"]

    def test_video_offset_moves_all_frames(self):
        data = C.update(C.empty(), "video", 2, {"left_hip": [0.52, 0.45]}, flat(self.lm[2]))
        out = C.apply(self.lm, data)
        np.testing.assert_allclose(out[:, self.hip, 0], 0.52)
        np.testing.assert_allclose(out[:, self.hip, 1], 0.45)
        # andere Punkte unverändert
        np.testing.assert_allclose(out[:, KP_INDEX["left_knee"], :2], self.lm[:, KP_INDEX["left_knee"], :2])

    def test_offsets_accumulate(self):
        data = C.update(C.empty(), "video", 0, {"left_hip": [0.55, 0.4]}, flat(self.lm[0]))
        shifted = C.apply(self.lm, data)
        data = C.update(data, "video", 0, {"left_hip": [0.6, 0.4]}, flat(shifted[0]))
        self.assertAlmostEqual(data["offsets"]["left_hip"][0], 0.1)

    def test_frame_override_only_one_frame(self):
        data = C.update(C.empty(), "frame", 3, {"left_hip": [0.1, 0.2]}, flat(self.lm[3]))
        out = C.apply(self.lm, data)
        self.assertAlmostEqual(out[3, self.hip, 0], 0.1)
        self.assertAlmostEqual(out[2, self.hip, 0], 0.5)
        self.assertEqual(C.count(data), {"offsets": 0, "frames": 1})

    def test_missing_point_becomes_frame_override(self):
        self.lm[1, self.hip, :2] = np.nan
        data = C.update(C.empty(), "video", 1, {"left_hip": [0.3, 0.3]}, flat(self.lm[1]))
        self.assertEqual(data["offsets"], {})
        self.assertIn("1", data["frames"])

    def test_validation(self):
        with self.assertRaises(ValueError):
            C.update(C.empty(), "frame", 0, {"nase": [0.1, 0.1]}, None)
        with self.assertRaises(ValueError):
            C.update(C.empty(), "frame", 0, {"left_hip": [3, 0.1]}, None)

    def test_save_load_and_empty_removes_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            data = C.update(C.empty(), "frame", 0, {"left_hip": [0.1, 0.1]}, None)
            C.save(d, data)
            self.assertEqual(C.load(d), data)
            C.save(d, C.empty())
            self.assertFalse((d / C.FILE).exists())


if __name__ == "__main__":
    unittest.main()
