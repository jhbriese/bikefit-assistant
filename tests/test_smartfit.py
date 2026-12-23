"""Import of SMARTfit fitting reports (PDF)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from fpdf import FPDF  # noqa: E402

from app import auth, config, db, i18n, smartfit  # noqa: E402
from app.api import admin_routes, privacy_routes, routes  # noqa: E402

FONTS = Path(__file__).resolve().parents[1] / "backend/app/fonts"
# text of a report as SMARTfit creates it (fictitious person)
PAGES = [
    """KUNDENDATEN
Name Erika Maria Mustermann
Geburtsjahr 03.07.1979
Radproﬁl Rennrad
Beraten von Werkstatt
KÖRPERDATEN
Körpergröße 168.0 cm
Gewicht 61 kg
Körpermaße Messung
Differenz zum
Durchschnitt
1. Brustbeinhöhe 137.2 cm +0.4 cm
2. Armlänge 56.1 cm -0.3 cm
3. Innenbeinlänge 79.5 cm +1.0 cm
Unterschenkellänge 45.3 cm
Schulterbreite 38.5 cm
Sitzbeinhöckerbreite 13.5 cm
Musterweg 1
12345 Musterstadt
24.11.2026""",
    """VERGLEICH SITZPOSITION
Messung Sitzhöhe Sattelposition Sitzlänge Lenkerhöhe
Eingangsmessung 69.5 cm 17.0 cm 60.2 cm -4.1 cm
Empfehlung 70.4 cm 18.2 cm 62.0 cm 2 cm
Endmessung 70.3 cm 18.2 cm 61.8 cm 1.5 cm
Endmessung - Eingangsmessung +0.8 cm +1.2 cm +1.6 cm +5.6 cm
Empfehlung - Endmessung +0.1 cm +0 cm +0.2 cm +0.5 cm
Sitzhöhe
tief hoch""",
]
FILENAME = "Erika-Mustermann_2026-11-24_Roadster 7.pdf"


def report_pdf(pages=PAGES) -> bytes:
    pdf = FPDF()
    pdf.add_font("D", fname=FONTS / "DejaVuSans.ttf")
    pdf.set_font("D", size=10)
    for text in pages:
        pdf.add_page()
        for line in text.splitlines():
            pdf.cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


class ParseTests(unittest.TestCase):
    def test_report(self):
        data = smartfit.parse(report_pdf(), FILENAME)
        self.assertEqual(data["customer"], {
            "first_name": "Erika Maria", "last_name": "Mustermann", "birth_year": 1979, "height_cm": 168.0,
            "weight_kg": 61.0, "sternum_height_cm": 137.2, "arm_length_cm": 56.1, "inseam_cm": 79.5,
            "lower_leg_cm": 45.3, "shoulder_width_cm": 38.5, "sit_bone_mm": 135.0})
        f = data["fitting"]
        self.assertEqual((f["date"], f["bike_profile"], f["bike_model"], f["advisor"]),
                         ("2026-11-24", "Rennrad", "Roadster 7", "Werkstatt"))
        self.assertEqual(f["before"], {"sf_seat_height": 695, "sf_saddle_position": 170, "sf_seat_length": 602, "sf_bar_height": -41})
        self.assertEqual(f["recommended"]["sf_bar_height"], 20)
        self.assertEqual(f["after"], {"sf_seat_height": 703, "sf_saddle_position": 182, "sf_seat_length": 618, "sf_bar_height": 15})

    def test_partial_report(self):
        data = smartfit.parse_text(PAGES[1])
        self.assertEqual(data["customer"], {})
        self.assertEqual(data["fitting"]["date"], "")
        self.assertEqual(len(data["fitting"]["after"]), 4)

    def test_not_a_report(self):
        for pdf in (b"no pdf", report_pdf(["Rechnung\nSumme 12,00 EUR"]), b"%PDF-1.4 broken"):
            with self.assertRaises(smartfit.ReportError):
                smartfit.parse(pdf)

    def test_bike_from_filename(self):
        self.assertEqual(smartfit.bike_from_filename("A-B_2026-01-02_Arc_9 2025.pdf"), "Arc 9 2025")
        self.assertEqual(smartfit.bike_from_filename("report.pdf"), "")


class ApiTests(unittest.TestCase):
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
        for r in (privacy_routes.router, routes.router, admin_routes.router):
            app.include_router(r)
        user = {"id": 1, "display_name": "Alex", "role": "admin"}
        app.dependency_overrides = {auth.require_user: lambda: user, auth.require_admin: lambda: user}
        self.api = TestClient(app, headers={"X-Lang": "de"})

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

    def parse(self, pdf=None, status=200):
        res = self.api.post("/api/smartfit/parse", files={"file": (FILENAME, pdf or report_pdf(), "application/pdf")})
        self.assertEqual(res.status_code, status, res.text)
        return res.json()

    def payload(self, data, customer_id=None, keys=None):
        f = data["fitting"]
        return {"customer_id": customer_id,
                "customer": {k: v for k, v in data["customer"].items() if keys is None or k in keys},
                "fitting": {"date": f["date"], "bike_type": f["bike_type"], "bike_model": f["bike_model"], "notes": f["notes"],
                            "measurements_before": {k: str(v) for k, v in f["before"].items()},
                            "measurements_after": {k: str(v) for k, v in f["after"].items()}}}

    def test_new_customer(self):
        data = self.parse()
        self.assertEqual(data["matches"], [])
        f = data["fitting"]
        self.assertEqual(f["bike_type"], "road_endurance")   # "Rennrad" → first bike type with that name
        self.assertIn("Werkstatt", f["notes"])
        self.assertIn("Sitzhöhe 704 mm · Sattelposition 182 mm", f["notes"])
        fit = self.ok(self.api.post("/api/smartfit/import", json=self.payload(data)))
        self.assertEqual((fit["date"], fit["fitter"], fit["bike_model"]), ("2026-11-24", "Alex", "Roadster 7"))
        self.assertEqual(fit["measurements_after"]["sf_seat_height"], "703")
        c = fit["customer"]
        self.assertEqual((c["first_name"], c["last_name"], c["birth_year"], c["lower_leg_cm"], c["sit_bone_mm"]),
                         ("Erika Maria", "Mustermann", 1979, 45.3, 135.0))
        # the next report of the same person finds the customer
        self.assertEqual([m["id"] for m in self.parse()["matches"]], [c["id"]])

    def test_existing_customer(self):
        cid = self.ok(self.api.post("/api/customers", json={
            "first_name": "Erika", "last_name": "Muster", "email": "e@example.org", "notes": "Knie", "height_cm": 170}))["id"]
        data = self.parse()
        fit = self.ok(self.api.post("/api/smartfit/import", json=self.payload(data, cid, keys={"height_cm", "weight_kg"})))
        c = self.ok(self.api.get(f"/api/customers/{cid}"))
        self.assertEqual(fit["customer_id"], cid)
        self.assertEqual((c["first_name"], c["last_name"], c["email"], c["notes"]), ("Erika", "Muster", "e@example.org", "Knie"))
        self.assertEqual((c["height_cm"], c["weight_kg"], c["inseam_cm"]), (168.0, 61.0, None))

    def test_consent_declined(self):
        cid = self.ok(self.api.post("/api/customers", json={"first_name": "Erika", "last_name": "Mustermann"}))["id"]
        consent = {"signed_by": "Erika", "signed_on": "2026-11-01", "lang": "de"}
        s = json.loads(json.dumps(config.settings()))
        s["shop"].update(name="Testladen", address="Weg 1", email="laden@example.org")
        config.write_json("settings.json", s)
        self.ok(self.api.post(f"/api/customers/{cid}/consent", json={
            **consent, "choices": {"base": True, "smartfit": False, "video": True, "training": False}}))
        data = self.parse()
        res = self.api.post("/api/smartfit/import", json=self.payload(data, cid))
        self.assertEqual(res.status_code, 409, res.text)
        self.assertEqual(self.ok(self.api.get(f"/api/customers/{cid}"))["fittings"], [])   # nothing changed
        p = self.payload(data, cid, keys={"first_name"})
        p["fitting"]["measurements_before"] = p["fitting"]["measurements_after"] = {}
        self.ok(self.api.post("/api/smartfit/import", json=p))   # bike data only

    def test_errors(self):
        self.parse(b"%PDF-1.4 nothing", status=400)
        res = self.api.post("/api/smartfit/import", json={"customer": {}, "fitting": {}})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.api.post("/api/smartfit/import", json={"customer_id": 99, "customer": {}, "fitting": {}}).status_code, 404)

    def test_fixed_fields(self):
        """The import fields are added to older configurations and keep their unit."""
        config.write_json("measurements.json", {"groups": [{"key": "saddle", "fields": [{"key": "saddle_height", "unit": "mm"}]}]})
        groups = self.ok(self.api.get("/api/config"))["measurements"]["groups"]
        self.assertEqual([g["key"] for g in groups], ["smartfit", "saddle"])
        groups[0]["fields"][0].update(unit="cm", type="text", label="Sitzhöhe SF")
        groups[0]["fields"].pop()   # removed in the request
        s = self.ok(self.api.get("/api/admin/settings"))
        self.assertFalse(s["extended_body"])
        res = self.ok(self.api.put("/api/admin/settings/fitting", json={
            "pose_model": "full", "extended_body": True, "measurements": groups,
            "metrics": [{"key": m["key"], "label": m["label"]} for m in s["metrics"]["metrics"]], "profiles": s["metrics"]["profiles"]}))
        fields = res["measurements"]["groups"][0]["fields"]
        self.assertEqual((fields[0]["label"], fields[0]["unit"], fields[0].get("type")), ("Sitzhöhe SF", "mm", None))
        self.assertEqual(len(fields), 4)
        self.assertTrue(self.ok(self.api.get("/api/config"))["extended_body"])


if __name__ == "__main__":
    unittest.main()
