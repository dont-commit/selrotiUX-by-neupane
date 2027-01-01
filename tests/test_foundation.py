import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import unquote

from selrotiux import android, metrics, storage
from selrotiux.render import render
from selrotiux.session import Session


class Foundation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.db = storage.open_store(self.path)
        self.addCleanup(self.db.close)
        self.s = Session(self.db)

    def click(self, *actions):
        for action in actions:
            doc = render(self.s, dark=False)
            urls = re.findall('href="(selroti://[^"]+)"', doc)
            self.assertIn(action, [self.s.decode(url) for url in urls])
            self.s.apply(action)

    def setup_sample(self):
        self.click("setup", "strict", "include")

    def test_new_profile_schema_and_back(self):
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(), (2,))
        self.s.tab("settings")
        self.assertEqual(self.s.page, "welcome")
        self.click("setup", "standard", "back", "back")
        self.assertEqual(Session(self.db).page, "welcome")
        self.s.back()
        self.assertEqual(self.s.page, "exit")

    def test_preferences_survive_restart(self):
        self.setup_sample()
        self.click("list", "open", "himal", "back")
        self.s.tab("settings")
        self.click("light")
        self.db.close()
        db = storage.open_store(self.path)
        self.addCleanup(db.close)
        self.assertEqual(Session(db).page, "home")
        self.assertEqual(storage.read(db), storage.Preferences("strict", "light", "list", "yes", "himal"))

    def test_sample_optional(self):
        self.click("setup", "standard", "skip")
        self.assertIsNone(self.s.decode(self.s.prefix + "open"))
        self.click("add", "open", "terai", "back")
        self.s.tab("settings")
        self.click("hide", "add")
        self.assertEqual(self.s.prefs.palette, "terai")

    def test_downgrade_requires_approval(self):
        self.setup_sample()
        self.s.tab("settings")
        self.click("standard", "back")
        self.assertEqual(storage.read(self.db).mode, "strict")
        self.click("standard", "approve")
        self.assertEqual(storage.read(self.db).mode, "standard")

    def test_exact_scoped_requests_only(self):
        render(self.s, False)
        valid = self.s.prefix + "setup"
        for value in [None, {}, "https://app/setup", valid + "#", valid + "?x",
                      valid + "/../setup", valid + "%00", valid + "\n", valid * 300,
                      self.s.prefix + "approve", "javascript:alert(0)"]:
            self.assertIsNone(self.s.decode(value))
        self.assertEqual(self.s.decode(valid), "setup")
        render(self.s, False)
        self.assertIsNone(self.s.decode(valid))
        with self.assertRaises(ValueError):
            self.s.apply("approve")

    def test_no_external_scripts_or_requests(self):
        self.setup_sample()
        html = render(self.s, True)
        self.assertIn("default-src 'none'", html)
        self.assertEqual(html.count("<script"), 1)
        self.assertNotIn("src=", html)
        self.s.tab("settings")
        html = render(self.s, True)
        nonce = re.search('<script nonce="(.*?)"', html)[1]
        self.assertIn("script-src 'nonce-" + nonce + "'", html)
        self.assertNotIn(nonce, self.s.prefix)

    def test_stale_profile_cannot_overwrite(self):
        old = Session(self.db)
        self.setup_sample()
        with self.assertRaisesRegex(ValueError, "another session"):
            old.update(theme="dark")
        self.assertEqual(old.prefs.theme, "system")
        self.assertEqual(storage.read(self.db).mode, "strict")

    def test_invalid_database_fails_closed(self):
        self.db.execute("UPDATE preferences SET value='unknown' WHERE key='mode'")
        self.db.commit()
        with self.assertRaises(ValueError):
            Session(self.db)
        self.db.execute("PRAGMA user_version = 8")
        with self.assertRaises(ValueError):
            storage.open_store(self.path)
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone(), (8,))

    def test_invalid_configuration(self):
        with self.assertRaises(ValueError):
            self.s.update(layout="../../other")
        self.assertEqual(storage.read(self.db).layout, "grid")

    def test_damage_preserved(self):
        target = self.path / "bad"
        target.mkdir()
        file = target / "preferences.sqlite3"
        original = b"damaged file" * 100
        file.write_bytes(original)
        with self.assertRaises(sqlite3.DatabaseError):
            storage.open_store(target)
        self.assertEqual(file.read_bytes(), original)

    @patch("selrotiux.metrics.shutil.disk_usage", side_effect=OSError)
    def test_dashboard_missing_storage(self, _):
        self.assertEqual(dict(metrics.snapshot())["Free storage"], "Unavailable")
        self.setup_sample()
        self.s.tab("dashboard")
        self.click("refresh")

    def window(self):
        tg = Mock()
        kinds = ("destroy", "webviewDestroyed", "webviewError", "back", "click",
                 "webviewNavigation", "webviewConsoleMessage", "config")
        tg.Event = SimpleNamespace(**{key: key for key in kinds})
        tg.Activity.return_value.getconfiguration.return_value = {"dark_mode": False}
        tg.Button.side_effect = lambda _, name, bar: Mock(id=name)
        window = android.Window(tg, Mock(), self.s)
        return window

    def test_native_navigation_and_exit(self):
        self.setup_sample()
        win = self.window()
        self.assertIn('aria-current="page"', unquote(win.view.setdata.call_args.args[0]))
        win.view.allownavigation.assert_called_once_with(False)
        win.view.allowcontenturi.assert_called_once_with(False)
        win.handle(SimpleNamespace(type="webviewNavigation", value={"url":self.s.prefix+"nav-settings"}))
        self.assertIn("Appearance", unquote(win.view.setdata.call_args.args[0]))
        back = SimpleNamespace(type="back", value={})
        self.assertTrue(win.handle(back))
        self.assertEqual(self.s.page,"dashboard")
        self.assertFalse(win.handle(back))
        win.activity.finish.assert_called_once()

    def test_delivery_and_duplicate_event(self):
        win = self.window()
        event = SimpleNamespace(type="webviewNavigation", value={"url": self.s.prefix + "setup"})
        win.handle(event)
        win.handle(event)
        self.assertEqual(self.s.page, "setup")
        self.assertEqual(win.view.setdata.call_count, 2)
        self.assertTrue(win.handle(SimpleNamespace(type="destroy", value={"finishing": False})))
        self.assertFalse(win.handle(SimpleNamespace(type="destroy", value={"finishing": True})))

    def test_console_is_never_a_command(self):
        self.setup_sample()
        self.s.tab("settings")
        win = self.window()
        win.view.allowjavascript.assert_called_once_with(True)
        win.view.evaluatejs.assert_not_called()
        win.handle(SimpleNamespace(type="webviewConsoleMessage", value={"msg": self.s.prefix + "standard"}))
        self.assertEqual(self.s.page, "settings")
        win.handle(SimpleNamespace(type="webviewConsoleMessage", value={"msg": "selrotiux:ready"}))
        win.view.evaluatejs.assert_called_once_with(android.READY)

    def test_failed_save_keeps_current_state(self):
        self.setup_sample()
        win = self.window()
        with patch("selrotiux.storage.save", side_effect=sqlite3.OperationalError):
            win.handle(SimpleNamespace(type="webviewNavigation", value={"url": self.s.prefix + "list"}))
        self.assertEqual(self.s.prefs.layout, "grid")
        win.conn.toast.assert_called_once()
