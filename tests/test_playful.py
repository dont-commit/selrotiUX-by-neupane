import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch, Mock
from selrotiux import dashboard, playful, storage
from selrotiux.session import Session
from selrotiux.render import render


class Playful(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = storage.open_store(Path(tmp.name))
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.s.tab("dashboard")

    def test_settings_keep_confirmation(self):
        self.s.tab("settings")
        self.assertIn("Appearance", render(self.s, False))
        self.s.apply("standard")
        self.assertEqual(self.s.page, "confirm")
        self.assertEqual(self.s.prefs.mode, "strict")
        self.s.back()
        self.assertEqual(self.s.page, "settings")

    def test_import_sources(self):
        self.s.projects.show("import")
        for picker in (None, "termux-storage-get"):
            with patch("shutil.which", return_value=picker):
                html = render(self.s, False)
            self.assertEqual("picker" in self.s.actions(), bool(picker))
            self.assertIn("github", self.s.actions())
            self.assertIn("Private inbox location", html)
            self.assertIn("empty-inbox", html)

    def test_review_and_launch_controls(self):
        projects = self.s.projects
        with ZipFile(projects.lib.inbox / "Demo.zip", "w") as archive:
            archive.writestr("index.html", "Hello")
        projects.review(projects.lib.stage("Demo.zip", name="Sample & Notes"))
        self.assertIn("Sample &amp; Notes", render(self.s, True))
        projects.installed(projects.lib.install(projects.candidate))
        self.assertIn("launchpad", render(self.s, False))
        self.assertTrue({"launch", "port", "assign", "icons", "logs"} <= self.s.actions())
        with patch.object(projects.lib, "display_status", return_value={"pid": 22, "port": 8080}):
            self.assertIn("127.0.0.1:8080", render(self.s, True))
        self.assertTrue({"stop", "restart", "preview", "external"} <= self.s.actions())
        self.assertFalse({"launch", "remove", "port"} & self.s.actions())

    def test_workspace_route(self):
        html = render(self.s, False)
        self.assertIn("My space", html)
        self.assertIn("0 projects", html)
        self.s.apply("view-running")
        self.assertEqual(self.s.page, "home")

    def test_charge(self):
        self.assertIn('opacity="1"', playful.chart("battery", 50, "Charging"))
        self.assertIn('opacity="0"', playful.chart("battery", 50, "Discharging"))
        self.assertIn('width="62.0"', playful.chart("battery", 50))

    def test_details(self):
        ui = self.s.projects.launcher
        self.s.projects.job = lambda message, task, done: done(task())
        for key in ("ram", "storage", "cpu", "activity", "battery"):
            with patch("selrotiux.dashboard.shutil.which", return_value=None):
                render(self.s, True)
                self.s.apply("view-" + key)
                html = render(self.s, True)
                self.assertIn("Measured", html)
                self.assertNotIn("view-running", self.s.actions())
                self.assertIn("measure-again", self.s.actions())
                self.s.back()
                self.assertEqual(self.s.page, "dashboard")

    def test_real_battery_fields(self):
        with patch("shutil.which", return_value="battery"), patch("subprocess.run") as run:
            run.return_value.stdout = '{"percentage":85,"status":"CHARGING","temperature":32,"health":"GOOD"}'
            key, reading, rows = dashboard.Monitor(Mock()).inspect("battery")
            self.assertEqual(reading[0], "85%")
            self.assertIn(("Health", "Good"), rows)

    def test_hidden_widget_unavailable(self):
        self.s.projects.lib.organizer.edit("ram", "enabled")
        render(self.s, False)
        self.assertNotIn("view-ram", self.s.actions())

    def test_custom_widget_width_survives_upgrade(self):
        from selrotiux.engine import Library
        lib = self.s.projects.lib
        lib.organizer.edit("battery", "wide")
        lib.organizer.edit("storage", "wide")
        with lib.db() as db:
            db.execute("PRAGMA user_version=4")
        self.assertEqual(Library(lib.base).organizer.dashboard(), lib.organizer.dashboard())
        self.assertFalse(next(w["wide"] for w in lib.organizer.dashboard()[0] if w["kind"]=="storage"))
