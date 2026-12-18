"""Radtyp-Profile mit Zielbereichen."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi import HTTPException  # noqa: E402

from app import config  # noqa: E402
from app.api import admin_routes as A  # noqa: E402


class ProfileTests(unittest.TestCase):
    def test_defaults_have_profiles_with_notes(self):
        data = config.metrics_config(default=True)
        keys = [p["key"] for p in data["profiles"]]
        self.assertEqual(keys, ["road_endurance", "road_race", "gravel", "tt", "mtb", "trekking"])
        metric_keys = {m["key"] for m in data["metrics"]}
        for p in data["profiles"]:
            self.assertTrue(p["notes"]["de"] and p["notes"]["en"])
            for k, (lo, hi) in p["targets"].items():
                self.assertIn(k, metric_keys)
                self.assertLess(lo, hi)

    def test_old_file_is_migrated(self):
        old = {"metrics": [{"key": "knee_ext", "label": {"de": "Knie", "en": "Knee"}, "target": [140, 150]}]}
        with tempfile.TemporaryDirectory() as d:
            Path(d, "metrics.json").write_text(json.dumps(old))
            orig = config.CONFIG_DIR
            config.CONFIG_DIR = Path(d)
            try:
                data = config.metrics_config()
            finally:
                config.CONFIG_DIR = orig
        self.assertNotIn("target", data["metrics"][0])
        self.assertEqual(len(data["profiles"]), 6)

    def test_validation(self):
        def prof(**kw):
            base = {"label": {"de": "Bahnrad", "en": ""}, "targets": {"knee_ext": [140, 150]}}
            base.update(kw)
            return A.ProfileIn(**base)

        out = A._profiles([prof(), prof(key="tt", targets={"knee_ext": [None, None]})])
        self.assertEqual(out[0]["key"], "bahnrad")
        self.assertEqual(out[1]["targets"], {})
        for bad in ([prof(label={"de": "", "en": ""})],
                    [prof(targets={"knee_ext": [150, 140]})],
                    [prof(targets={"knee_ext": [140, None]})],
                    [prof(targets={"nope": [1, 2]})],
                    [prof(key="tt"), prof(key="tt")]):
            with self.assertRaises(HTTPException):
                A._profiles(bad)


if __name__ == "__main__":
    unittest.main()
