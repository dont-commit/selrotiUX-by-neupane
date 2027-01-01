"""Launcher migrations, navigation and dashboard behaviour on both hosts."""
from pathlib import Path
from types import SimpleNamespace
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import zipfile

from selrotiux import android, dashboard, storage
from selrotiux.engine import Library
from selrotiux.organize import WIDGETS
from selrotiux.render import render
from selrotiux.session import Session


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.db = storage.open_store(self.base)
        self.addCleanup(self.db.close)
        storage.save(self.db, storage.read(self.db), storage.Preferences(mode="strict"))
        self.s = Session(self.db)
        self.lib = self.s.projects.lib
        self.org = self.lib.organizer
        with zipfile.ZipFile(self.lib.inbox / "demo.zip", "x") as z:
            z.writestr("index.html", "Namaste")
        self.keys = [self.lib.install(self.lib.stage("demo.zip", name=name))
                     for name in ("Summit", "River", "Valley")]

    def click(self, name):
        doc = render(self.s, False)
        url = self.s.prefix + name
        self.assertIn(f'href="{url}"', doc)
        self.assertEqual(self.s.decode(url), name)
        self.s.apply(name)
        return render(self.s, False)

    def test_v1_upgrade(self):
        folder = self.base / "old"
        (folder / "records").mkdir(parents=True)
        db = sqlite3.connect(folder / "records" / "projects.sqlite3")
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE projects(id TEXT PRIMARY KEY, name TEXT, source TEXT, plan TEXT,
                          trusted INTEGER, opened TEXT, archived INTEGER);
                          INSERT INTO projects VALUES('one','Old','','{}',1,'2025-01-01',0);
                          INSERT INTO projects VALUES('two','New','','{}',0,'2026-01-01',0);
                          PRAGMA user_version=1""")
        data = Library(folder).items()
        self.assertEqual([r["id"] for r in data], ["two", "one"])
        self.assertEqual(data[1]["trusted"], 1)
        self.assertEqual(data[1]["icon"], "auto")
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
        self.assertEqual(Library(folder).items(), data)

    def test_folder_lifecycle_files_and_case(self):
        fid = self.org.folder("  Trails ")
        self.org.assign(self.keys[0], fid)
        with self.assertRaises(ValueError):
            self.org.folder("trails")
        self.assertEqual(self.org.folders()[0]["total"], 1)
        self.org.folder("Treks", fid)
        self.assertIn("Treks", render(self.s, False))
        self.org.dissolve(fid)
        self.assertIsNone(self.lib.items()[0]["collection"])
        self.assertTrue((self.lib.sources / self.keys[0] / "index.html").is_file())
        with self.assertRaises(ValueError):
            self.org.assign(self.keys[0], fid)

    def test_folder_input(self):
        for name in ("", " ", "x"*37, "line\nname"):
            with self.assertRaises(ValueError):
                self.org.folder(name)
        self.org.folder("<b>unsafe</b>")
        self.assertIn("&lt;b&gt;unsafe&lt;/b&gt;", render(self.s, True))

    def test_customize_and_reopen(self):
        first, second, last = self.keys
        self.click("star-" + first)
        self.click("manage-" + first)
        self.click("icons")
        self.click("icon-summit")
        self.s.back()
        self.click("order")
        self.click("up-" + last)
        lib = Library(self.lib.base)
        self.assertEqual([item["id"] for item in lib.items()], [first, last, second])
        self.assertEqual(lib.get(first)["icon"], "summit")
        self.assertTrue(lib.get(first)["favourite"])
        with self.assertRaises(ValueError):
            self.org.set_icon(first, '"><script>')

    def test_search_without_javascript(self):
        self.s.projects.window = Mock()
        self.s.projects.window.prompt.return_value = {"query": "RIVER"}
        doc = self.click("search")
        self.assertIn("open-" + self.keys[1], doc)
        self.assertNotIn("open-" + self.keys[0], doc)
        self.s.back()
        self.assertEqual(self.s.page, "home")
        self.assertEqual(self.s.projects.launcher.query, "")

    def test_filter_routes_are_scoped(self):
        fid = self.org.folder("Hills")
        self.org.assign(self.keys[0], fid)
        self.org.star(self.keys[1])
        self.lib.opened(self.keys[2])
        self.assertIn("Valley", self.click("filter-recent"))
        self.assertNotIn("open-" + self.keys[0], self.s.actions())
        self.click("filter-starred")
        self.assertIn("open-" + self.keys[1], self.s.actions())
        self.click("folder-" + str(fid))
        self.assertNotIn("open-" + self.keys[1], self.s.actions())
        self.assertIn("open-" + self.keys[0], self.s.actions())
        self.click("filter-running")
        self.assertFalse(any(k.startswith("open-") for k in self.s.actions()))

    def test_drawer_and_back(self):
        self.s.tab("settings")
        self.click("drawer")
        self.s.back()
        self.assertEqual(self.s.page, "settings")
        self.click("drawer")
        self.click("go-starred")
        self.assertEqual(self.s.page, "home")
        self.assertEqual(self.s.projects.launcher.filter, "starred")
        self.s.back()
        self.assertEqual(self.s.projects.launcher.filter, "all")

    def test_widgets_persist(self):
        self.s.tab("dashboard")
        self.click("customize")
        self.click("interval-15")
        self.click("up-battery")
        self.click("size-battery")
        self.click("hide-cpu")
        widgets, delay = Library(self.lib.base).organizer.dashboard()
        self.assertEqual(delay, 15)
        self.assertEqual(widgets[0]["kind"], "battery")
        self.assertEqual(widgets[0]["wide"], 1)
        self.assertNotIn('id="w-cpu"', self.click("done"))
        self.click("customize")
        self.click("add-cpu")
        self.assertIn('id="w-cpu"', self.click("done"))
        with self.assertRaises(ValueError):
            self.org.interval(-1)

    def test_empty_dashboard(self):
        for widget in WIDGETS:
            self.org.edit(widget, "enabled")
        self.s.tab("dashboard")
        self.assertIn("Add a widget", render(self.s, False))
        self.assertNotIn("pulse", self.s.actions())

    def test_activity_and_archive(self):
        self.lib.opened(self.keys[1])
        self.assertEqual(self.org.recent()[0]["event"], "Opened")
        self.lib.update(self.keys[1], archive=True)
        self.assertEqual(self.org.recent()[0]["event"], "Uninstalled")
        with self.assertRaises(ValueError):
            self.org.star(self.keys[1])

    @patch("selrotiux.dashboard.battery", return_value=("50%", "Charging", 50))
    def test_skip_hidden_and_cache_battery(self, read):
        monitor = dashboard.Monitor(self.lib)
        monitor.sample(["running"])
        read.assert_not_called()
        monitor.sample(["battery"])
        monitor.sample(["battery"])
        self.assertEqual(read.call_count, 1)
        monitor.sample(["battery"], force=True)
        self.assertEqual(read.call_count, 2)

    def test_unavailable_resources(self):
        with patch.object(Path, "read_text", side_effect=PermissionError):
            self.assertEqual(dashboard.memory()[0], "Unavailable")
        with patch("shutil.which", return_value=None):
            self.assertEqual(dashboard.battery()[0], "Unavailable")
        with patch("shutil.which", return_value="battery"), patch("subprocess.run") as run:
            run.return_value.stdout = '{"percentage":145}'
            self.assertEqual(dashboard.battery()[0], "Unavailable")

    def test_suspend_and_drop_stale_refresh(self):
        tg = Mock()
        tg.Event = SimpleNamespace(destroy="destroy", webviewError="err", webviewDestroyed="gone",
                                   back="back", click="click", webviewNavigation="nav",
                                   webviewConsoleMessage="console", config="config", resume="resume")
        self.s.tab("dashboard")
        window = android.Window(tg, Mock(), self.s)
        self.addCleanup(window.pool.shutdown)
        window.pool.submit = Mock()
        window.handle(SimpleNamespace(type="pause", value={}))
        previous = self.s.prefix
        window.handle(SimpleNamespace(type="stop", value={}))
        window.pulse()
        window.pool.submit.assert_not_called()
        window.handle(SimpleNamespace(type="resume", value={}))
        self.assertNotEqual(self.s.prefix, previous)
        self.assertIn("Dashboard", window.view.setdata.call_args.args[0])
        window.pulse()
        window.pool.submit.assert_called_once()
        self.s.tab("home")
        window.deliver()
        window.view.evaluatejs.assert_not_called()
