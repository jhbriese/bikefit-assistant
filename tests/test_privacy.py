"""Consent, personal links, data export and permanent deletion via the API."""
import io
import json
import re
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth, config, db, i18n, worker  # noqa: E402
from app.api import privacy_routes, routes  # noqa: E402
from app.privacy import consent, erase, mail  # noqa: E402

ALL = dict.fromkeys(consent.PURPOSES, True)
SECRET = "Geheimnis-Xylophon-4711"


class ApiCase(unittest.TestCase):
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
        for r in (privacy_routes.public_router, privacy_routes.router, privacy_routes.admin_router, routes.router):
            app.include_router(r)
        self.app = app
        user = {"id": 1, "display_name": "Alex", "role": "admin"}
        app.dependency_overrides = {auth.require_user: lambda: user, auth.require_admin: lambda: user}
        self.api = TestClient(app, headers={"X-Lang": "de"})
        self.public = TestClient(app, headers={"X-Lang": "de"})
        enqueue = mock.patch.object(worker, "enqueue")
        enqueue.start()
        self.addCleanup(enqueue.stop)
        self.cid = self.ok(self.api.post("/api/customers", json={
            "first_name": "Kim", "last_name": SECRET, "email": "kim@example.org"}))["id"]
        self.setup_shop()

    def tearDown(self):
        db._con.close()
        db._con = None
        for n, v in self._saved.items():
            setattr(config, n, v)
        config._settings_cache = None
        self._tmp.cleanup()

    def setup_shop(self, **privacy):
        s = json.loads(json.dumps(config.settings()))
        s["shop"].update(name="Testladen", address="Weg 1", email="laden@example.org")
        s["privacy"].update(public_url="https://fit.example.org", **privacy)
        config.write_json("settings.json", s)

    def ok(self, res):
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def link(self, mode="manual"):
        return self.ok(self.api.post(f"/api/customers/{self.cid}/consent/link", json={"mode": mode, "lang": "de"}))

    def token(self, mode="manual"):
        return {"X-Consent-Token": self.link(mode)["url"].split("&t=")[1]}

    def decide(self, choices, headers, signed_by="Kim", status=200):
        form = self.ok(self.public.get("/api/consent", headers=headers))["form"]
        res = self.public.post("/api/consent", headers=headers,
                               json={"choices": choices, "signed_by": signed_by, "version": form["version"]})
        self.assertEqual(res.status_code, status, res.text)
        return res.json()

    def paper(self, **choices):
        return self.ok(self.api.post(f"/api/customers/{self.cid}/consent", json={
            "choices": choices, "signed_by": "Kim", "signed_on": "2026-12-01", "lang": "de"}))

    def fitting(self):
        return self.ok(self.api.post(f"/api/customers/{self.cid}/fittings", json={}))["id"]

    def video(self, fid, view="side", content=b"video", status=200):
        res = self.api.post(f"/api/fittings/{fid}/videos", files={"file": ("ride.mp4", content, "video/mp4")}, data={"view": view})
        self.assertEqual(res.status_code, status, res.text)
        return res.json()


class ConsentTests(ApiCase):
    def test_link_lifecycle(self):
        link = self.link()
        self.assertTrue(link["url"].startswith("https://fit.example.org/consent.html#lang=de&t="))
        self.assertIn(link["url"], link["body"])
        self.assertNotRegex(link["body"] + link["subject"], r"\{\w+\}")
        head = {"X-Consent-Token": link["url"].split("&t=")[1]}
        self.assertNotIn(head["X-Consent-Token"].encode(), config.DB_PATH.read_bytes())   # only a hash is stored
        page = self.ok(self.public.get("/api/consent", headers=head))
        self.assertIsNone(page["current"])
        self.assertNotRegex(json.dumps(page), r"\{\w+\}")
        self.assertIn("Weg 1", json.dumps(page["form"], ensure_ascii=False))
        self.decide(ALL, head)
        state = self.ok(self.api.get(f"/api/customers/{self.cid}/consent"))
        self.assertEqual((state["current"]["choices"], state["current"]["method"]), (ALL, "link"))
        self.assertEqual(state["current"]["wording"], page["form"])
        self.assertEqual(self.ok(self.api.get("/api/customers"))[0]["consent"], ALL)
        # withdrawal with the same link, even after it has expired; a newer link does not disable it
        with db.cursor() as cur:
            cur.execute("UPDATE consent_links SET expires_at = '2020-01-01T00:00:00'")
        self.link()
        self.decide({}, head, signed_by="")
        state = self.ok(self.api.get(f"/api/customers/{self.cid}/consent"))
        self.assertFalse(any(state["current"]["choices"].values()))
        self.assertEqual(len(state["history"]), 2)

    def test_invalid_links_and_input(self):
        for head in ({}, {"X-Consent-Token": "x"}):
            self.assertEqual(self.public.get("/api/consent", headers=head).status_code, 404)
        head = self.token()
        self.decide({"training": True}, head, status=400)
        self.decide(ALL, head, signed_by=" ", status=400)
        res = self.public.post("/api/consent", headers=head, json={"choices": ALL, "signed_by": "Kim", "version": "old"})
        self.assertEqual(res.status_code, 409)
        self.assertIsNone(consent.current(self.cid))
        with db.cursor() as cur:
            cur.execute("UPDATE consent_links SET expires_at = '2020-01-01T00:00:00'")
        self.assertEqual(self.public.get("/api/consent", headers=head).status_code, 404)

    def test_on_site_link_works_once(self):
        head = self.token("on_site")
        self.decide(ALL, head)
        self.assertEqual(self.public.get("/api/consent", headers=head).status_code, 404)
        self.assertEqual(consent.current(self.cid)["method"], "on_site")

    def test_qr_code(self):
        import cv2
        import numpy as np
        import segno
        res = self.link("qr")
        self.assertTrue(res["qr"].startswith("data:image/svg+xml"))
        self.assertNotIn("qr", self.link())
        png = io.BytesIO()
        segno.make(res["url"], error="m", micro=False).save(png, kind="png", scale=8, border=4)
        img = cv2.imdecode(np.frombuffer(png.getvalue(), np.uint8), cv2.IMREAD_GRAYSCALE)
        self.assertEqual(cv2.QRCodeDetector().detectAndDecode(img)[0], res["url"])
        self.ok(self.public.get("/api/consent", headers={"X-Consent-Token": res["url"].split("&t=")[1]}))

    def test_pdf_and_copy_by_mail(self):
        base = f"/api/customers/{self.cid}/consent"
        self.assertEqual(self.api.get(f"{base}/pdf").status_code, 404)   # no decision yet
        head = self.token()
        self.assertEqual(self.public.get("/api/consent/pdf", headers=head).status_code, 404)
        self.assertFalse(self.decide({**ALL, "training": False}, head)["can_mail"])   # no mail server
        res = self.api.get(f"{base}/pdf")
        self.assertRegex(res.headers["content-disposition"], r'filename="[\w.-]+\.pdf"')
        self.assertTrue(res.content.startswith(b"%PDF"))
        self.assertTrue(self.public.get("/api/consent/pdf", headers=head).content.startswith(b"%PDF"))
        self.assertEqual(self.public.get("/api/consent/pdf").status_code, 404)
        self.assertEqual(self.api.post(f"{base}/mail").status_code, 400)
        s = config.settings()
        s["mail"].update(host="mail", sender="laden@example.org")
        config.write_json("settings.json", s)
        with mock.patch.object(mail.smtplib, "SMTP") as smtp:
            self.assertTrue(self.ok(self.public.get("/api/consent", headers=head))["can_mail"])
            self.assertFalse(self.ok(self.public.post("/api/consent/mail", headers=head))["can_mail"])
            self.assertEqual(self.public.post("/api/consent/mail", headers=head).status_code, 409)   # once per decision
            self.assertEqual(self.ok(self.api.post(f"{base}/mail"))["email"], "kim@example.org")     # staff: any time
            msg = smtp.return_value.send_message.call_args[0][0]
            self.assertEqual(smtp.return_value.send_message.call_count, 2)
        pdf, = msg.iter_attachments()
        self.assertEqual((msg["To"], pdf.get_content_type()), ("kim@example.org", "application/pdf"))
        self.assertTrue(pdf.get_content().startswith(b"%PDF"))
        self.assertNotRegex(msg["Subject"] + msg.get_body().get_content(), r"\{\w+\}")
        self.assertEqual(consent.current(self.cid)["mailed_to"], "kim@example.org")

    def test_body_measurements_need_consent(self):
        url = f"/api/customers/{self.cid}"
        data = {"first_name": "Kim", "inseam_cm": 82.5, "arm_length_cm": 63.5, "sit_bone_mm": 118}
        self.assertEqual(self.ok(self.api.put(url, json=data))["sit_bone_mm"], 118)
        self.paper(base=True)
        self.ok(self.api.put(url, json={**data, "phone": "1"}))   # unchanged values
        self.assertEqual(self.api.put(url, json={**data, "arm_length_cm": 64}).status_code, 409)
        self.assertTrue(self.ok(self.api.get(f"{url}/consent"))["stored"]["body"])
        self.ok(self.api.delete(f"{url}/measurements"))
        c = self.ok(self.api.get(url))
        self.assertEqual((c["arm_length_cm"], c["sit_bone_mm"], c["inseam_cm"]), (None, None, 82.5))
        self.assertFalse(self.ok(self.api.get(f"{url}/consent"))["stored"]["body"])

    def test_corrected_address_revokes_link(self):
        head = self.token()
        with db.cursor() as cur:
            cur.execute("UPDATE consent_links SET sent_to = 'kim@example.org'")
        customer = {"first_name": "Kim", "email": "kim@example.org"}
        self.ok(self.api.put(f"/api/customers/{self.cid}", json=customer))
        self.ok(self.public.get("/api/consent", headers=head))
        self.ok(self.api.put(f"/api/customers/{self.cid}", json={**customer, "email": "kim2@example.org"}))
        self.assertEqual(self.public.get("/api/consent", headers=head).status_code, 404)

    def test_external_server_operator(self):
        def storage():
            return next(i["text"] for i in consent.form("de")["info"] if "Speicherdauer" in i["text"])
        self.assertIn("von Testladen betriebenen Server", storage())
        old = consent.form("de")["version"]
        self.paper(base=True)
        self.ok(self.api.put("/api/admin/privacy", json={"privacy": {"host": "Hoster GmbH, Musterstadt"}, "mail": {}}))
        self.assertIn("den Hoster GmbH, Musterstadt im Auftrag von Testladen betreibt", storage())
        self.assertNotIn("von Testladen betriebenen", storage())
        self.assertNotEqual(consent.form("de")["version"], old)
        self.assertEqual(consent.current(self.cid)["wording"]["version"], old)   # recorded wording stays as it was

    def test_shop_details_are_required(self):
        s = config.settings()
        s["shop"]["address"] = ""
        config.write_json("settings.json", s)
        res = self.api.post(f"/api/customers/{self.cid}/consent/link", json={"mode": "on_site"})
        self.assertEqual(res.status_code, 400)
        self.assertFalse(self.ok(self.api.get(f"/api/customers/{self.cid}/consent"))["complete"])

    def test_staff_routes_need_sign_in(self):
        self.app.dependency_overrides = {}
        for method, url in (("GET", f"/api/customers/{self.cid}/consent"), ("GET", f"/api/customers/{self.cid}/export"),
                            ("GET", "/api/consent-form"), ("GET", "/api/admin/privacy"),
                            ("POST", "/api/admin/privacy/test-mail"), ("DELETE", f"/api/customers/{self.cid}/videos"),
                            ("POST", f"/api/customers/{self.cid}/consent/link")):
            self.assertEqual(self.public.request(method, url).status_code, 401, url)

    def test_declined_purposes_are_enforced(self):
        fid = self.fitting()   # no decision yet: allowed, the interface shows a notice
        values = {"measurements_before": {"saddle_height": "720"}}
        self.ok(self.api.put(f"/api/fittings/{fid}", json=values))
        self.video(fid)
        self.paper(base=True, training=True)
        self.video(fid, status=409)
        self.ok(self.api.put(f"/api/fittings/{fid}", json={**values, "notes": "x"}))   # unchanged values
        res = self.api.put(f"/api/fittings/{fid}", json={"measurements_before": {"saddle_height": "725"}})
        self.assertEqual(res.status_code, 409)
        state = self.ok(self.api.get(f"/api/customers/{self.cid}/consent"))
        self.assertEqual(state["stored"], {"videos": 1, "measurements": 1, "body": False})
        self.ok(self.api.delete(f"/api/customers/{self.cid}/videos"))
        self.ok(self.api.delete(f"/api/customers/{self.cid}/measurements"))
        state = self.ok(self.api.get(f"/api/customers/{self.cid}/consent"))
        self.assertEqual(state["stored"], {"videos": 0, "measurements": 0, "body": False})
        self.assertEqual(list(config.VIDEOS_DIR.iterdir()), [])
        self.assertEqual(self.ok(self.api.get(f"/api/fittings/{fid}"))["notes"], "x")
        self.paper()
        self.assertEqual(self.api.post(f"/api/customers/{self.cid}/fittings", json={}).status_code, 409)

    def test_steps_per_view(self):
        fid = self.fitting()
        steps = [(v["view"], v["step"]) for v in (self.video(fid, x) for x in ("side", "rear", "side", "rear"))]
        self.assertEqual(steps, [("side", 0), ("rear", 0), ("side", 1), ("rear", 1)])


class ErasureTests(ApiCase):
    def fill(self):
        fid = self.fitting()
        self.ok(self.api.put(f"/api/fittings/{fid}", json={"notes": SECRET, "recommendations": SECRET}))
        v = self.video(fid, content=SECRET.encode())
        folder = config.VIDEOS_DIR / str(v["id"])
        (folder / "frames").mkdir(exist_ok=True)
        (folder / "frames/1_o.jpg").write_text(SECRET)
        (folder / "analysis.json").write_text("{}")
        self.decide(ALL, self.token(), signed_by=SECRET)
        return fid, v["id"]

    def remains(self):
        return [str(p) for p in config.DATA_DIR.rglob("*") if p.is_file() and SECRET.encode() in p.read_bytes()]

    def test_nothing_is_left(self):
        fid, vid = self.fill()
        self.assertTrue(self.remains())
        self.ok(self.api.delete(f"/api/customers/{self.cid}"))
        self.assertEqual(self.remains(), [])
        self.assertEqual(list(config.VIDEOS_DIR.iterdir()), [])
        for table in ("customers", "fittings", "videos", "consents", "consent_links"):
            self.assertEqual(db.fetch_all(f"SELECT * FROM {table}"), [], table)
        for url in (f"/api/customers/{self.cid}", f"/api/fittings/{fid}", f"/api/videos/{vid}", f"/api/customers/{self.cid}/export"):
            self.assertEqual(self.api.get(url).status_code, 404)

    def test_other_customers_are_untouched(self):
        other = self.ok(self.api.post("/api/customers", json={"first_name": "Bo"}))["id"]
        self.fill()
        fid = self.ok(self.api.post(f"/api/customers/{other}/fittings", json={}))["id"]
        vid = self.video(fid)["id"]
        self.ok(self.api.delete(f"/api/customers/{self.cid}"))
        self.assertEqual(self.ok(self.api.get(f"/api/fittings/{fid}"))["videos"][0]["id"], vid)
        self.assertTrue(any((config.VIDEOS_DIR / str(vid)).iterdir()))

    def test_analysis_running_during_deletion(self):
        _, vid = self.fill()
        folder, stop = config.VIDEOS_DIR / str(vid), threading.Event()

        def write():
            n = 0
            while not stop.is_set():
                n += 1
                try:
                    (folder / f"{n}.tmp").write_text(SECRET)
                except OSError:
                    return
                time.sleep(0.001)
        t = threading.Thread(target=write)
        t.start()
        try:
            self.ok(self.api.delete(f"/api/customers/{self.cid}"))
        finally:
            stop.set()
            t.join()
        self.assertEqual(self.remains(), [])

    def test_failed_deletion_is_reported_and_can_be_repeated(self):
        self.fill()
        with mock.patch.object(erase, "_remove", return_value=False), self.assertLogs("app.privacy.erase", "ERROR"):
            self.assertEqual(self.api.delete(f"/api/customers/{self.cid}").status_code, 500)
        self.ok(self.api.get(f"/api/customers/{self.cid}"))
        self.ok(self.api.delete(f"/api/customers/{self.cid}"))
        self.assertEqual(self.remains(), [])

    def test_interrupted_deletion_is_finished_at_start(self):
        (config.VIDEOS_DIR / f"{erase.TRASH}5-abc").mkdir()
        (config.VIDEOS_DIR / f"{erase.TRASH}5-abc/video.mp4").write_text("x")
        erase.purge_trash()
        self.assertEqual(list(config.VIDEOS_DIR.iterdir()), [])


class ExportTests(ApiCase):
    def test_complete_export(self):
        fid = self.fitting()
        self.ok(self.api.put(f"/api/fittings/{fid}", json={
            "notes": "intern <b>", "recommendations": "Sattel höher", "measurements_before": {"saddle_height": "720"}}))
        self.video(fid, content=b"v" * 3_000_000)
        self.video(fid, "rear")
        self.decide({**ALL, "training": False}, self.token())
        other = self.ok(self.api.post("/api/customers", json={"first_name": "Fremd"}))
        res = self.api.get(f"/api/customers/{self.cid}/export?lang=de")
        self.assertEqual(res.headers["content-type"], "application/zip")
        self.assertRegex(res.headers["content-disposition"], r'filename="bikefit_kim_[\w-]+\.zip"')
        zf = zipfile.ZipFile(io.BytesIO(res.content))
        self.assertIsNone(zf.testzip())
        data = json.loads(zf.read("data.json"))
        self.assertEqual(data["customer"]["last_name"], SECRET)
        self.assertEqual(data["fittings"][0]["measurements_before"], {"saddle_height": "720"})
        self.assertEqual([v["view"] for v in data["fittings"][0]["videos"]], ["side", "rear"])
        self.assertFalse(data["consents"][0]["choices"]["training"])
        self.assertNotIn("token", json.dumps(data))
        page = zf.read("index.html").decode()
        for text in (SECRET, "Sattel höher", "intern &lt;b&gt;", "720", "Von hinten", "Aufsichtsbehörde", "Nein"):
            self.assertIn(text, page)
        self.assertNotRegex(page, r"\{\w+\}")
        self.assertNotIn(other["first_name"], page + json.dumps(data))
        for v in data["fittings"][0]["videos"]:
            self.assertTrue(any("/original." in p for p in v["files"]))
            self.assertLessEqual(set(v["files"]), set(zf.namelist()))
        links = re.findall(r'(?:href|src)="(videos/[^"]+)"', page)
        self.assertTrue(links and set(links) <= set(zf.namelist()))
        en = zipfile.ZipFile(io.BytesIO(self.api.get(f"/api/customers/{self.cid}/export?lang=en").content)).read("index.html").decode()
        self.assertIn("From behind", en)


class SettingsTests(ApiCase):
    def put(self, status=200, mail=None, **privacy):
        res = self.api.put("/api/admin/privacy", json={"privacy": privacy, "mail": mail or {}})
        self.assertEqual(res.status_code, status, res.text)
        return res.json()

    def test_address(self):
        for given, stored in (("bikefit.example.org", "https://bikefit.example.org"), ("https://a.example.org/", "https://a.example.org"),
                              ("http://odin:8000", "http://odin:8000"), ("", "")):
            self.assertEqual(self.put(public_url=given)["privacy"]["public_url"], stored)
        for bad in ("javascript:alert(1)", "a b.de", "https://x.de/path", "https://u:p@x.de", "https://", "x.de:99999"):
            self.put(400, public_url=bad)
        self.put(400, policy_url="javascript:alert(1)")
        self.assertEqual(self.put(policy_url="shop.example.org/datenschutz")["privacy"]["policy_url"], "https://shop.example.org/datenschutz")

    def test_password_is_never_returned(self):
        res = self.put(mail={"host": "mail", "password": "pw-123"})
        self.assertTrue(res["mail"]["has_password"])
        self.assertNotIn("pw-123", json.dumps(res) + (config.CONFIG_DIR / "settings.json").read_text())
        self.assertEqual((config.CONFIG_DIR / "secrets.json").stat().st_mode & 0o777, 0o600)
        self.assertTrue(self.put(mail={"host": "mail"})["mail"]["has_password"])   # unchanged
        self.assertFalse(self.put(mail={"host": "mail", "password": ""})["mail"]["has_password"])

    def test_sending(self):
        self.put(public_url="fit.example.org", mail={"host": "mail", "sender": "laden@example.org", "username": "u", "password": "p"})
        with mock.patch.object(mail.smtplib, "SMTP") as smtp:
            server = smtp.return_value
            res = self.link("mail")
            msg = server.send_message.call_args[0][0]
            server.starttls.assert_called_once()
            server.login.assert_called_once_with("u", "p")
            self.assertEqual((msg["To"], msg["From"].addresses[0].display_name), ("kim@example.org", "Testladen"))
            self.assertIn(res["url"], msg.get_content().replace("\r\n", "\n"))
            self.assertEqual(consent.last_link(self.cid)["sent_to"], "kim@example.org")
            db.delete("consent_links", consent.last_link(self.cid)["id"])
            server.send_message.side_effect = OSError("no route")
            with self.assertLogs("app.privacy.mail", "WARNING"):
                res = self.api.post(f"/api/customers/{self.cid}/consent/link", json={"mode": "mail"})
            self.assertEqual(res.status_code, 502)
            self.assertIsNone(consent.last_link(self.cid))


if __name__ == "__main__":
    unittest.main()
