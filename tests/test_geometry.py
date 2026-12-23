"""Geometry drawing with the SMARTfit measuring points."""
import math
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth, geometry  # noqa: E402
from app.api import routes  # noqa: E402

BEFORE = {"sf_seat_height": "765", "sf_saddle_position": "199", "sf_seat_length": "672", "sf_bar_height": "-84"}
AFTER = {"sf_seat_height": "776", "sf_saddle_position": "208", "sf_seat_length": "733,0", "sf_bar_height": "70"}


def points(sc, cls):
    return [it["c"] for it in sc["items"] if it.get("cls") == cls]


class GeometryTests(unittest.TestCase):
    def test_values(self):
        self.assertEqual(geometry.values({**AFTER, "saddle_model": "Prolog", "sf_bar_height": "–"}),
                         {"sf_seat_height": 776, "sf_saddle_position": 208, "sf_seat_length": 733})
        self.assertEqual(geometry.values(None), {})

    def test_position_to_scale(self):
        sc = geometry.scene(BEFORE, AFTER)
        bb, saddle, grip = points(sc, "point")
        self.assertEqual(bb, (0, 0))
        self.assertAlmostEqual(math.dist(bb, saddle), 776)        # 1 seat height
        self.assertAlmostEqual(-saddle[0], 208)                   # 2 saddle position (behind the bottom bracket)
        self.assertAlmostEqual(grip[0] - saddle[0], 733)          # 3 seat length
        self.assertAlmostEqual(grip[1] - saddle[1], 70)           # 4 bar height
        self.assertEqual([it["n"] for it in sc["items"] if it["t"] == "badge"], [1, 2, 3, 4])
        self.assertTrue(any(it.get("cls") == "ghost" for it in sc["items"]))   # initial position dashed
        x0, y0, w, h = sc["box"]
        for it in sc["items"]:
            for p in [it[k] for k in ("a", "b", "c") if k in it] + it.get("pts", []):
                self.assertTrue(x0 <= p[0] <= x0 + w and y0 <= p[1] <= y0 + h, it)

    def test_missing_and_odd_values(self):
        typical = geometry.scene({}, {})
        self.assertFalse(any(it.get("cls") == "ghost" for it in typical["items"]))
        self.assertAlmostEqual(math.dist((0, 0), points(typical, "point")[1]), geometry.TYPICAL["sf_seat_height"])
        for odd in ({"sf_seat_height": "10", "sf_saddle_position": "900"}, {"sf_seat_length": "-5", "sf_bar_height": "9999"}):
            sc = geometry.scene(odd, {})
            self.assertTrue(all(math.isfinite(v) for v in sc["box"]))

    def test_svg_and_endpoint(self):
        svg = geometry.svg(geometry.scene(BEFORE, AFTER))
        self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
        self.assertEqual(re.findall(r'class="num-t">(\d)<', svg), ["1", "2", "3", "4"])
        app = FastAPI()
        app.include_router(routes.router)
        app.dependency_overrides = {auth.require_user: lambda: {"id": 1, "role": "admin"}}
        res = TestClient(app).post("/api/geometry", json={"before": {"sf_seat_height": "<script>"}, "after": AFTER})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertNotIn("<script", res.json()["svg"])


if __name__ == "__main__":
    unittest.main()
