"""Bike type profiles with target ranges."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi import HTTPException  # noqa: E402

from app import config  # noqa: E402
from app.api import admin_routes as A  # noqa: E402


class ProfileTests(unittest.TestCase):
    def test_defaults(self):
        data = config.metrics_config(default=True)
        self.assertEqual([p["key"] for p in data["profiles"]],
                         ["road_endurance", "road_race", "gravel", "tt", "mtb", "trekking"])
        metric_keys = {m["key"] for m in data["metrics"]}
        for p in data["profiles"]:
            for k, (lo, hi) in p["targets"].items():
                self.assertIn(k, metric_keys)
                self.assertLess(lo, hi)

    def test_old_file_without_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "metrics.json").write_text(json.dumps({"metrics": [{"key": "knee_ext", "target": [140, 150]}]}))
            orig, config.CONFIG_DIR = config.CONFIG_DIR, Path(d)
            try:
                data = config.metrics_config()
            finally:
                config.CONFIG_DIR = orig
        self.assertNotIn("target", data["metrics"][0])
        self.assertEqual(len(data["profiles"]), 6)

    def test_validation(self):
        def prof(**kw):
            return A.ProfileIn(**{"label": "Track", "targets": {"knee_ext": [140, 150]}, **kw})

        out = A._profiles([prof(), prof(key="tt", targets={"knee_ext": [None, None]})], {})
        self.assertEqual(out[0]["key"], "track")
        self.assertEqual(out[1]["targets"], {})
        for bad in ([prof(label=" ")],
                    [prof(targets={"knee_ext": [150, 140]})],
                    [prof(targets={"knee_ext": [140, None]})],
                    [prof(targets={"nope": [1, 2]})],
                    [prof(key="tt"), prof(key="tt")]):
            with self.assertRaises(HTTPException):
                A._profiles(bad, {})


if __name__ == "__main__":
    unittest.main()
