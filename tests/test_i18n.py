"""Language packs, customised texts, migration of version 1.0 data and the settings API."""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import polib  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from app import config, db, i18n, labels, migrations  # noqa: E402
from app.api import admin_routes as A  # noqa: E402
from app.api import i18n_routes as L  # noqa: E402

PACKS = {c: polib.pofile(str(ROOT / "locales" / f"{c}.po")) for c in ("en", "de")}
placeholders = lambda s: set(re.findall(r"\{(\w+)\}", s))  # noqa: E731


class TempConfig(unittest.TestCase):
    """Every test gets its own data and config folder."""
    NAMES = ("DATA_DIR", "CONFIG_DIR", "ASSETS_DIR", "CUSTOM_LOCALES_DIR", "DB_PATH", "VIDEOS_DIR")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)
        self._saved = {n: getattr(config, n) for n in self.NAMES}
        config.DATA_DIR, config.CONFIG_DIR = d, d / "config"
        config.ASSETS_DIR, config.CUSTOM_LOCALES_DIR = d / "config/assets", d / "config/locales"
        config.DB_PATH, config.VIDEOS_DIR = d / "test.sqlite3", d / "videos"
        config._settings_cache = None
        self._token = i18n.current_lang.set("de")
        config.ensure_dirs()

    def tearDown(self):
        i18n.current_lang.reset(self._token)
        for n, v in self._saved.items():
            setattr(config, n, v)
        config._settings_cache = None
        self._tmp.cleanup()

    def fitting_payload(self):
        s = A.get_settings()
        return {"pose_model": "full", "measurements": s["measurements"]["groups"],
                "metrics": s["metrics"]["metrics"], "profiles": s["metrics"]["profiles"]}

    def save(self, payload):
        return A.save_fitting(A.FittingIn(**payload))


class PackTests(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        en, de = ({e.msgid: e.msgstr for e in PACKS[c]} for c in ("en", "de"))
        self.assertEqual(list(en), list(de))
        for key in en:
            self.assertTrue(en[key] and de[key], key)
            self.assertEqual(placeholders(en[key]), placeholders(de[key]), key)

    def test_keys_used_in_code_exist(self):
        keys = {e.msgid for e in PACKS["en"]}
        files = [*(ROOT / "frontend/js").rglob("*.js"), *(ROOT / "backend/app").rglob("*.py")]
        source = "\n".join(f.read_text(encoding="utf-8") for f in files)
        for key in re.findall(r"""\bt\(\s*["'](\w+\.[\w.]+)["']""", source) + re.findall(r'"(error\.\w+)["|]', source):
            self.assertIn(key, keys)
        dynamic = tuple(re.findall(r"\bt\(`([\w.]+)\$\{", source) + re.findall(r"""\bf["'](\w+\.[\w.]+)\{""", source))
        for key in keys:
            used = re.search(rf"""["'`]{re.escape(key)}["'`|]""", source)
            self.assertTrue(used or key.startswith(("config.", *dynamic)), f"unused: {key}")

    def test_default_items_have_names(self):
        keys = {e.msgid for e in PACKS["en"]}
        for g in config.measurements_config(default=True)["groups"]:
            self.assertIn(labels.group_key(g["key"]), keys)
            for f in g["fields"]:
                self.assertIn(labels.field_key(f["key"]), keys)
        data = config.metrics_config(default=True)
        for m in data["metrics"]:
            self.assertIn(labels.metric_key(m["key"]), keys)
        for p in data["profiles"]:
            self.assertIn(labels.profile_key(p["key"]), keys)
            self.assertTrue(p["notes"])


class LanguageTests(TempConfig):
    def test_only_deviations_are_stored(self):
        i18n.set_texts("de", {"common.save": "Sichern", "common.cancel": "Abbrechen"})
        self.assertEqual(i18n.custom("de"), {"common.save": "Sichern"})
        self.assertEqual(i18n.tr("common.save"), "Sichern")
        i18n.set_texts("de", {"common.save": ""})
        self.assertEqual(i18n.tr("common.save"), "Speichern")

    def test_added_language_falls_back_to_english(self):
        L.add_language(L.LanguageIn(code="fr", name="Français", locale="fr-FR"))
        i18n.set_texts("fr", {"common.save": "Enregistrer"})
        texts = i18n.messages("fr")
        self.assertEqual((texts["common.save"], texts["common.cancel"]), ("Enregistrer", "Cancel"))
        self.assertEqual([i18n.match(c) for c in ("fr-CA", "FR", "xx", None)], ["fr", "fr", "de", "de"])
        self.assertFalse(any(k.startswith("config.") for k in texts))

    def test_default_language_cannot_be_deleted(self):
        L.add_language(L.LanguageIn(code="fr", name="Français"))
        L.set_default(L.DefaultIn(language="fr"))
        with self.assertRaises(HTTPException):
            L.reset_or_delete("fr")
        L.set_default(L.DefaultIn(language="de"))
        L.reset_or_delete("fr")
        self.assertEqual([x["code"] for x in i18n.languages()], ["de", "en"])

    def test_validation(self):
        for code in ("../x", "EN", "", "f", "de"):
            with self.assertRaises(HTTPException):
                L.add_language(L.LanguageIn(code=code, name="x"))
        for code in ("../../de", "xx"):
            with self.assertRaises(HTTPException):
                L.get_texts(code)
        for texts in ({"common.errorCode": "Fehler"}, {"common.nope": "x"}, {"common.save": "x {y}"}):
            with self.assertRaises(HTTPException):
                L.save_texts("de", L.TextsIn(name="Deutsch", texts=texts))

    def test_export_import(self):
        L.add_language(L.LanguageIn(code="fr", name="Français"))
        po = polib.pofile(i18n.export_po("fr"))
        self.assertEqual(len(po), len(PACKS["en"]))
        po.find("common.save").msgstr = "Enregistrer"
        po.find("common.errorCode").msgstr = "Erreur"   # placeholder missing
        self.assertEqual(i18n.import_po("fr", str(po).encode()), {"imported": 1, "skipped": 1})
        self.assertEqual(i18n.custom("fr"), {"common.save": "Enregistrer"})
        for bad in (b"", b"no po file", b"\xff\xfe\x00"):
            with self.assertRaises(HTTPException):
                i18n.import_po("fr", bad)

    def test_broken_custom_file_is_ignored(self):
        (config.CUSTOM_LOCALES_DIR / "de.po").write_text('msgid "x\nbroken', encoding="utf-8")
        with self.assertLogs("app.i18n", "ERROR"):
            self.assertEqual(i18n.tr("common.save"), "Speichern")


class SettingsTests(TempConfig):
    def test_saving_unchanged_names_stores_nothing(self):
        self.save(self.fitting_payload())
        self.assertEqual(i18n.custom("de"), {})

    def test_names_are_saved_in_current_language(self):
        data = self.fitting_payload()
        data["measurements"][0]["fields"][0]["label"] = "Sitzhöhe"
        data["measurements"][0]["fields"].append({"label": "Größe Öse", "unit": "mm"})
        data["profiles"].append({"label": "Bahnrad", "notes": "Holzbahn", "targets": {}})
        out = self.save(data)
        self.assertEqual(out["metrics"]["profiles"][-1]["key"], "bahnrad")
        self.assertEqual(out["measurements"]["groups"][0]["fields"][-1]["key"], "groesse_oese")
        token = i18n.current_lang.set("en")
        try:
            groups = labels.measurements()["groups"]
            self.assertEqual(groups[0]["fields"][0]["label"], "Seat height (BB – middle of saddle)")
            self.assertEqual(labels.metrics()["profiles"][-1]["label"], "Bahnrad")   # no translation yet
            self.save(self.fitting_payload())
            self.assertEqual(i18n.custom("en"), {})   # fallback texts do not become translations
        finally:
            i18n.current_lang.reset(token)

    def test_removed_items_lose_their_names_and_cleared_notes_stay_empty(self):
        data = self.fitting_payload()
        data["profiles"].append({"label": "Bahnrad", "targets": {}})
        data["profiles"][0]["notes"] = ""
        data = {**self.fitting_payload(), **{"profiles": self.save(data)["metrics"]["profiles"]}}
        self.assertEqual(data["profiles"][0]["notes"], "")
        data["profiles"].pop()
        self.save(data)
        self.assertEqual(i18n.custom("de"), {})

    def test_new_item_does_not_reuse_supplied_key(self):
        data = self.fitting_payload()
        data["profiles"] = [p for p in data["profiles"] if p["key"] != "gravel"]
        data["profiles"].append({"label": "Gravel", "targets": {}})
        self.assertEqual(self.save(data)["metrics"]["profiles"][-1]["key"], "gravel_2")

    def test_reset(self):
        data = self.fitting_payload()
        data["metrics"][0]["label"] = "Knie"
        self.assertEqual(self.save(data)["metrics"]["metrics"][0]["label"], "Knie")
        self.assertEqual(A.reset_fitting()["metrics"]["metrics"][0]["label"], "Kniewinkel gestreckt (unten)")


class MigrationTests(TempConfig):
    def test_version_1_files(self):
        old = {"groups": [
            {"label": {"de": "Sattel", "en": "Saddle"}, "fields": [
                {"key": "saddle_height", "label": {"de": "Sitzhöhe", "en": "Saddle height (BB – top of saddle)"}, "unit": "mm"}]},
            {"label": "Pedale", "fields": [{"key": "pedal", "label": "Pedaltyp", "unit": "", "type": "text"}]}]}
        metrics = {"metrics": [{"key": "knee_ext", "label": {"de": "Knie", "en": "Knee"}, "target": [1, 2], "hidden": True}],
                   "profiles": [{"key": "tt", "label": {"de": "Triathlon / Zeitfahren", "en": "TT"}, "targets": {"torso": [5, 20]}},
                                {"key": "bahn", "label": {"de": "Bahn"}, "notes": {"de": "x"}, "targets": {}}]}
        config.write_json("measurements.json", old)
        config.write_json("metrics.json", metrics)
        migrations.migrate_config()
        self.assertEqual(i18n.custom("de"), {
            "config.field.saddle_height": "Sitzhöhe", "config.group.pedale": "Pedale", "config.field.pedal": "Pedaltyp",
            "config.metric.knee_ext": "Knie", "config.profile.bahn": "Bahn"})
        self.assertEqual(i18n.custom("en"), {"config.metric.knee_ext": "Knee", "config.profile.tt": "TT"})
        self.assertNotIn("label", (config.CONFIG_DIR / "measurements.json").read_text(encoding="utf-8"))
        out = labels.metrics()
        self.assertEqual(out["metrics"][0], {"key": "knee_ext", "hidden": True, "no_help": True, "label": "Knie", "help": ""})
        self.assertEqual(out["profiles"][0]["targets"], {"torso": [5, 20]})
        self.assertEqual([p["notes"] for p in out["profiles"]], ["", "x"])
        self.assertEqual([g["key"] for g in labels.measurements()["groups"]], ["smartfit", "saddle", "pedale"])   # import fields added
        backup = json.loads((config.CONFIG_DIR / "backup-v1/measurements.json").read_text(encoding="utf-8"))
        self.assertEqual(backup, old)
        before = (config.CONFIG_DIR / "metrics.json").read_bytes()
        migrations.migrate_config()   # nothing left to do
        self.assertEqual(before, (config.CONFIG_DIR / "metrics.json").read_bytes())

    def test_version_1_1_remarks(self):
        """Remarks moved from the language packs back to the bike types: one text for all languages."""
        metrics = config.metrics_config(default=True)
        supplied = {p["key"]: p["notes"] for p in metrics["profiles"]}
        for p in metrics["profiles"]:
            del p["notes"]
        metrics["profiles"][1]["no_notes"] = True
        metrics["metrics"] = metrics["metrics"][:3]
        config.write_json("metrics.json", metrics)
        po = polib.POFile()
        po.append(polib.POEntry(msgid="config.profile.gravel.notes", msgstr="eigener Text"))
        po.append(polib.POEntry(msgid="common.save", msgstr="Sichern"))
        po.save(str(config.CUSTOM_LOCALES_DIR / "de.po"))
        migrations.migrate_notes()
        for lang in ("de", "en"):
            token = i18n.current_lang.set(lang)
            notes = {p["key"]: p["notes"] for p in labels.metrics()["profiles"]}
            i18n.current_lang.reset(token)
            self.assertEqual(notes, {**supplied, "road_race": "", "gravel": "eigener Text"})
        self.assertEqual(i18n.custom("de"), {"common.save": "Sichern"})
        self.assertEqual(len(labels.metrics()["metrics"]), len(config.metrics_config(default=True)["metrics"]))
        before = (config.CONFIG_DIR / "metrics.json").read_bytes()
        migrations.migrate_notes()
        self.assertEqual(before, (config.CONFIG_DIR / "metrics.json").read_bytes())

    def test_bike_types(self):
        db.init()
        try:
            cid = db.insert("customers", {"created_at": "x"})
            for value in ("Rennrad", "road", "E-Bike", "tt", ""):
                db.insert("fittings", {"customer_id": cid, "date": "x", "bike_type": value, "created_at": "x"})
            migrations.migrate_bike_types()
            self.assertEqual([r["bike_type"] for r in db.fetch_all("SELECT bike_type FROM fittings ORDER BY id")],
                             ["road_endurance", "road_endurance", "ebike", "tt", ""])
        finally:
            db._con.close()
            db._con = None


if __name__ == "__main__":
    unittest.main()
