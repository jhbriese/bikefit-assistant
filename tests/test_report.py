"""Final report as a PDF and by e-mail."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from app import auth, config, db, i18n  # noqa: E402
from app.analysis import pipeline  # noqa: E402
from app.api import routes  # noqa: E402
from app.privacy import mail  # noqa: E402


class ReportTests(unittest.TestCase):
    NAMES = ("DATA_DIR", "CONFIG_DIR", "ASSETS_DIR", "CUSTOM_LOCALES_DIR", "DB_PATH", "VIDEOS_DIR")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)
        self._saved = {n: getattr(config, n) for n in self.NAMES}
        config.DATA_DIR, config.CONFIG_DIR = d, d / "config"
        config.ASSETS_DIR, config.CUSTOM_LOCALES_DIR = d / "config/assets", d / "config/locales"
        config.DB_PATH, config.VIDEOS_DIR = d / "test.sqlite3", d / "videos"
        config._settings_cache = None
        db.init()
        app = FastAPI()
        app.middleware("http")(i18n.lang_middleware)
        app.include_router(routes.router)
        user = {"id": 1, "display_name": "Alex", "role": "admin"}
        app.dependency_overrides = {auth.require_user: lambda: user}
        self.api = TestClient(app, headers={"X-Lang": "de"})
        cid = self.ok(self.api.post("/api/customers", json={
            "first_name": "Erika", "last_name": "Mustermann", "email": "erika@example.org", "height_cm": 168, "inseam_cm": 79.5}))["id"]
        self.fid = self.ok(self.api.post(f"/api/customers/{cid}/fittings", json={
            "bike_type": "road_endurance", "bike_model": "Roadster 7", "goals": "Knieschmerzen vorne",
            "recommendations": "Sattel 5 mm höher.",
            "measurements_before": {"sf_seat_height": "695", "saddle_model": "Prolog"},
            "measurements_after": {"sf_seat_height": "703", "saddle_model": "Prolog"}}))["id"]
        frame = d / "frame.jpg"
        cv2.imwrite(str(frame), np.full((720, 1280, 3), 90, np.uint8))
        for step, (view, knee) in enumerate([("side", 142.0), ("side", 147.0), ("rear", None)]):
            vid = db.insert("videos", {"fitting_id": self.fid, "step": step, "view": view, "label": f"Schritt {step}",
                                       "notes": "Sattel +5 mm" if step else "", "status": "done", "created_at": db.now(),
                                       "summary": {"knee_ext": {"mean": knee}} if knee else {"pelvis_range": {"mean": 4.2}}})
            folder = pipeline.video_dir(vid)
            folder.mkdir(parents=True)
            profiles = {"knee": [100 + 40 * np.sin(i / 16) for i in range(101)], "hip": [60 + i / 10 for i in range(101)]} if knee else \
                {"pelvis": [i % 7 - 3 for i in range(101)], "sway": [None] * 10 + [1.5] * 91}
            (folder / "analysis.json").write_text(json.dumps({"report_frame": 3, "profiles": profiles}))
        self.render = mock.patch.object(pipeline, "render_frame", return_value=frame)
        self.render.start()
        self.addCleanup(self.render.stop)

    def tearDown(self):
        db._con.close()
        db._con = None
        for n, v in self._saved.items():
            setattr(config, n, v)
        config._settings_cache = None
        self._tmp.cleanup()

    def ok(self, res):
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def text_of(self, pdf: bytes) -> str:
        import io
        return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)

    def test_pdf(self):
        res = self.api.get(f"/api/fittings/{self.fid}/report.pdf")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.headers["content-type"], "application/pdf")
        self.assertIn("bike_fitting_bericht_erika_mustermann_", res.headers["content-disposition"])
        text = self.text_of(res.content)
        for part in ("Bike-Fitting Bericht", "Rennrad (Endurance) · Roadster 7", "Erika Mustermann", "Roadster 7", "Knieschmerzen vorne", "168 cm", "79,5 cm",
                     "142°", "147°", "+5°", "4,2°", "Sitzhöhe", "+8 mm", "Prolog", "Sattel +5 mm", "Sattel 5 mm höher.",
                     "Messpunkte der Sitzposition", "Tretlager – Sattelmitte horizontal"):
            self.assertIn(part, text)
        r = self.ok(self.api.get(f"/api/fittings/{self.fid}/report"))
        self.assertFalse(r["mail"])
        self.assertTrue(r["geometry"].startswith("<svg"))

    def test_no_drawing_without_smartfit_values(self):
        self.ok(self.api.put(f"/api/fittings/{self.fid}", json={"measurements_before": {"saddle_model": "Prolog"}, "measurements_after": {}}))
        self.assertIsNone(self.ok(self.api.get(f"/api/fittings/{self.fid}/report"))["geometry"])
        self.assertNotIn("Messpunkte", self.text_of(self.api.get(f"/api/fittings/{self.fid}/report.pdf").content))

    def test_pdf_english(self):
        text = self.text_of(self.api.get(f"/api/fittings/{self.fid}/report.pdf", headers={"X-Lang": "en"}).content)
        self.assertIn("79.5 cm", text)

    def test_mail(self):
        url = f"/api/fittings/{self.fid}/report/mail"
        self.assertEqual(self.api.post(url, json={"to": "erika@example.org"}).status_code, 400)   # no mail server
        s = json.loads(json.dumps(config.settings()))
        s["shop"]["name"] = "Testladen"
        s["mail"].update(host="smtp.example.org", sender="laden@example.org")
        config.write_json("settings.json", s)
        self.assertTrue(self.ok(self.api.get(f"/api/fittings/{self.fid}/report"))["mail"])
        with mock.patch.object(mail, "send") as send:
            self.assertEqual(self.ok(self.api.post(url, json={"to": " kim@example.org "})), {"email": "kim@example.org"})
            for bad in ("kim", "a@b.c, x@y.z", "a@b.c\nBcc: x@y.z"):
                self.assertEqual(self.api.post(url, json={"to": bad}).status_code, 422, bad)
        to, subject, body, (name, pdf) = send.call_args.args
        self.assertEqual(to, "kim@example.org")
        self.assertIn("Testladen", subject)
        self.assertIn("Erika Mustermann", body)
        self.assertTrue(name.endswith(".pdf") and pdf.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
