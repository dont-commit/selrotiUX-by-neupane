"""Bounded launcher work, accessible controls, migration and recoverable failures."""
import errno
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile

from selrotiux import android, storage, runner
from selrotiux.launcher import PAGE_SIZE
from selrotiux.render import render
from selrotiux.session import Session


class Polish(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = storage.open_store(self.root)
        self.addCleanup(self.db.close)
        self.s = Session(self.db)
        self.s.update(mode="strict")
        self.s.tab("home")
        self.lib = self.s.projects.lib
        with ZipFile(self.lib.inbox / "one.zip", "x") as z:
            z.writestr("index.html", "test")
        self.key = self.lib.install(self.lib.stage("one.zip", name="Rock & Snow"))

    def many(self):
        with self.lib.db() as db:
            db.executemany("INSERT INTO projects(id,name,plan,position) VALUES(?,?,?,?)",
                           [(f"{i:024x}", f"Trail {i}", json.dumps({"kind":"Static"}), i)
                            for i in range(1, 140)])

    def window(self):
        tg = Mock()
        tg.Event = SimpleNamespace(destroy="destroy", webviewError="err", webviewDestroyed="gone",
                                   back="back", click="click", webviewNavigation="nav",
                                   webviewConsoleMessage="console", config="config")
        tg.Activity.return_value.getconfiguration.return_value = {"dark_mode": False}
        win = android.Window(tg, Mock(), self.s)
        self.addCleanup(win.pool.shutdown)
        return win

    def test_v1_migration(self):
        self.db.execute("DELETE FROM preferences WHERE key IN ('text_size', 'motion')")
        self.db.execute("PRAGMA user_version=1")
        self.db.commit()
        self.assertEqual(storage.read(self.db).mode, "strict")
        self.db.close()
        upgraded = storage.open_store(self.root)
        self.addCleanup(upgraded.close)
        self.assertEqual(storage.read(upgraded), storage.Preferences(mode="strict"))
        self.assertEqual(upgraded.execute("pragma user_version").fetchone()[0], 2)

    def test_accessibility_controls(self):
        self.s.tab("settings")
        self.s.apply("large")
        self.s.apply("reduced")
        html = render(self.s, True)
        self.assertIn("dark large reduced", html)
        self.assertIn('aria-current="true">Large', html)
        self.assertEqual(Session(self.db).prefs.motion, "reduced")
        self.s.tab("home")
        html = render(self.s, True)
        self.assertIn("Manage<span class=\"sr\"> Rock &amp; Snow", html)
        self.assertIn('aria-current="true">All', html)
        self.assertIn('id="results"', html)
        self.assertIn("Projects · selrotiUX", html)

    def test_large_library_bounded_status_reads(self):
        self.many()
        with patch.object(self.lib, "status", wraps=self.lib.status) as status:
            html = render(self.s, False)
            self.assertEqual(status.call_count, PAGE_SIZE)
        self.assertIn("1–24 of 140", html)
        self.assertNotIn("previous-page", self.s.actions())
        old = self.s.prefix + "open-" + self.key
        self.s.apply("next-page")
        self.assertIn("25–48 of 140", render(self.s, False))
        self.assertIsNone(self.s.decode(old))
        self.assertNotIn("open-" + self.key, self.s.actions())
        self.s.apply("previous-page")
        self.assertIn("open-" + self.key, render(self.s, False))

    def test_find_on_another_page(self):
        self.many()
        self.s.projects.window = Mock()
        self.s.projects.window.prompt.return_value = {"query":"Trail 132"}
        render(self.s, False)
        self.s.apply("search")
        html = render(self.s, False)
        self.assertIn("Trail 132", html)
        self.assertNotIn("next-page", self.s.actions())
        self.assertNotIn("open-" + self.key, self.s.actions())
        self.s.back()
        self.assertIn("next-page", render(self.s, False))

    def test_corrupt_process_record(self):
        path = self.lib.folder(self.key) / "state.json"
        for damaged in (b"{", b"null", b"[]", b'{"pid":1}', b"x" * 5000):
            path.write_bytes(damaged)
            self.s.tab("home")
            self.assertIn("Check status", render(self.s, False))
            self.s.apply("open-" + self.key)
            self.assertIn("Process controls are paused", render(self.s, False))
            self.assertNotIn("launch", self.s.actions())
            with self.assertRaises(ValueError):
                self.lib.update(self.key, archive=True)
            self.assertEqual(path.read_bytes(), damaged)
        runner.record(path.parent, exit=0)
        self.assertIn("launch", render(self.s, False))

    def test_corrupt_entry_does_not_block_others(self):
        self.many()
        with self.lib.db() as db:
            db.execute("UPDATE projects SET plan='bad' WHERE id=?", (self.key,))
        html = render(self.s, False)
        self.assertIn("Damaged record", html)
        self.assertIn("Trail 5", html)
        self.assertNotIn("open-" + self.key, self.s.actions())

    def test_unavailable_page_clears_actions(self):
        win = self.window()
        old = self.s.prefix + "open-" + self.key
        self.s.projects.show("manage", self.key)
        self.lib.update(self.key, archive=True)
        win.paint()
        self.assertEqual(self.s.page, "unavailable")
        self.assertIsNone(self.s.decode(old))
        self.assertEqual(set(self.s.projects.actions), {"home", "settings"})
        self.s.apply("home")
        win.paint()
        self.assertIn("Start your library", unquote(win.view.setdata.call_args.args[0]))

    def test_no_js_launch(self):
        self.s.javascript = False
        win = self.window()
        win.view.allowjavascript.assert_not_called()
        html = unquote(win.view.setdata.call_args.args[0])
        self.assertNotIn("<script", html)
        self.assertIn("native-find", html)
        self.assertIn("search", self.s.actions())

    def test_manual_refresh_off_ui_thread(self):
        win = self.window()
        self.s.tab("dashboard")
        win.paint()
        with patch("selrotiux.dashboard.battery", return_value=("51%", "Testing", 51)):
            self.s.apply("refresh")
            self.assertEqual(self.s.page, "busy")
            win.complete()
        self.assertEqual(self.s.page, "dashboard")
        self.assertIn("51%", unquote(win.view.setdata.call_args.args[0]))

    def test_recoverable_messages(self):
        cases = [(BadZipFile(), "ZIP"), (OSError(errno.ENOSPC,"full"), "Storage"),
                 (sqlite3.OperationalError("database is locked"), "retry"),
                 (subprocess.TimeoutExpired(["private command"], 2), "timed out")]
        for error, expected in cases:
            self.assertIn(expected, android.problem(error))
            self.assertNotIn("private command", android.problem(error))

    def test_bad_zip_keeps_inbox(self):
        path = self.lib.inbox / "partial.zip"
        path.write_bytes(b"incomplete")
        win = self.window()
        self.s.projects.show("import")
        self.s.projects.inspect("partial.zip")
        win.complete()
        self.assertEqual(self.s.page, "import")
        self.assertIn("Copy it again", self.s.projects.error)
        self.assertEqual(path.read_bytes(), b"incomplete")
        self.assertEqual(len(self.lib.items()), 1)

    def test_encoding_keeps_unique_actions(self):
        from urllib.parse import quote
        with patch("secrets.token_hex", return_value="fixed"):
            raw = render(self.s, True)
            self.assertEqual(render(self.s, True, encoded=True), quote(raw, safe=""))
        previous = self.s.prefix
        encoded = render(self.s, True, encoded=True)
        self.assertNotIn(previous, unquote(encoded))
        self.assertIn(self.s.prefix, unquote(encoded))

    def test_close_rule_continues_after_bad_record(self):
        another = self.lib.install(self.lib.stage("one.zip"))
        for key in (self.key, another):
            self.lib.rules(key, 1, 0, 512)
        with patch.object(self.lib, "stop", side_effect=[ValueError("bad record"), None]) as stop:
            with patch("sys.stderr") as errors:
                self.lib.close_projects()
            self.assertEqual(stop.call_count, 2)
            errors.write.assert_called()
