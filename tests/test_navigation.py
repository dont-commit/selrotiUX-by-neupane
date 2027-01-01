"""Navigation actions, visibility and Back precedence in the trusted launcher."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from selrotiux import android, storage
from selrotiux.navigation import TABS
from selrotiux.render import render
from selrotiux.session import Session


class Navigation(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = storage.open_store(Path(root.name))
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict", sample="yes")
        self.s.tab("dashboard")

    def frame(self):
        return render(self.s, False, frame=True)

    def tap(self, action):
        frame = self.frame()
        self.assertIn('href="' + frame.prefix + action + '"', frame.markup)
        self.s.apply(action)
        return self.frame()

    def test_basic_and_enhanced_destinations(self):
        for js in (False, True):
            self.s.javascript = js
            for tab in TABS:
                before = self.s.prefix
                frame = self.tap("nav-"+tab)
                self.assertIsNone(self.s.decode(before+"nav-"+tab))
                self.assertEqual(tab, frame.page)
                self.assertEqual(frame.markup.count('aria-current="page"'), 1)
                self.assertIn('class="destination '+tab+'" aria-current="page"', frame.markup)
                self.assertEqual(frame.markup.count('class="quick '), 4 if js else 0)
                self.assertEqual(frame.markup.count('<h1>'), 1)

    def test_back_and_reselect(self):
        self.tap("nav-home")
        self.tap("filter-recent")
        self.tap("nav-files")
        self.tap("more")
        self.assertNotIn("nav-settings", self.s.actions())
        self.s.back()
        self.assertEqual("files", self.s.page)
        self.tap("drawer")
        self.tap("close")
        self.assertEqual("files", self.s.page)
        self.tap("nav-home")
        self.assertEqual(self.s.projects.launcher.filter,"recent")
        self.assertEqual(self.tap("nav-home").focus,"top")
        self.assertEqual(self.s.projects.launcher.filter,"all")
        self.assertEqual(self.frame().focus,"")
        self.s.back()
        self.assertEqual(self.s.page,"dashboard")
        self.s.back()
        self.assertEqual(self.s.page,"exit")

    def test_shortcuts_are_navigation_only(self):
        self.assertEqual(self.tap("quick-dashboard-0").page,"sessions")
        self.assertFalse(self.s.projects.terminals.items)
        self.tap("return")
        self.assertEqual(self.tap("quick-home-0").page,"import")
        self.tap("return")
        self.assertEqual(self.tap("quick-files-1").page,"files")
        self.assertEqual(self.s.projects.files.state[0],"favourites")
        self.tap("nav-files")
        self.assertEqual(self.s.projects.files.state[0],"home")
        self.assertEqual(self.tap("quick-settings-0").page,"files")
        self.assertEqual(self.s.projects.files.access.level,0)
        self.s.back()
        self.assertEqual(self.s.page,"settings")

    def test_modal_actions_have_no_tab_bypass(self):
        self.tap("nav-settings")
        self.tap("standard")
        self.assertEqual(self.s.page,"confirm")
        self.assertIsNone(self.s.decode(self.s.prefix+"nav-home"))
        self.tap("return")
        self.assertEqual(self.s.page,"settings")
        self.assertEqual(self.s.prefs.mode,"strict")

    def test_guide_and_nested_project_back(self):
        self.tap("nav-settings")
        help_page = self.tap("navigation-guide")
        self.assertIn("Getting around",help_page.markup)
        self.assertEqual(self.tap("return").page,"settings")
        self.tap("nav-home")
        ui = self.s.projects.launcher
        ui.select("recent",ui.org.folder("Walks"))
        ui.offset, ui.query = 24, "Walk"
        self.s.back()
        self.assertEqual((ui.offset, ui.query), (0, "Walk"))
        self.s.back()
        self.assertEqual((ui.query, ui.filter), ("", "recent"))
        self.s.back()
        self.assertIsNotNone(ui.collection)
        self.assertEqual(ui.filter,"all")
        self.s.back()
        self.assertIsNone(ui.collection)
        self.assertEqual(self.s.page,"home")

    def test_android_back_dismisses_only_current_overlay_before_search(self):
        tg = Mock()
        tg.Event = SimpleNamespace(**{k:k for k in ("destroy","webviewNavigation","webviewConsoleMessage",
              "webviewDestroyed","webviewError","config","back","resume")})
        tg.Activity.return_value.getconfiguration.return_value = {}
        self.s.tab("home")
        win = android.Window(tg,Mock(),self.s)
        self.addCleanup(win.pool.shutdown)
        display = win.display
        back = SimpleNamespace(type="back",value={})
        self.assertFalse(display.event("selrotiux:overlay:1:other"))
        display.event("selrotiux:search:1")
        display.event("selrotiux:overlay:1:"+display.frame.token)
        win.handle(back)
        win.view.evaluatejs.assert_called_with("window.dismissOverlay?.()")
        win.handle(back)
        win.view.evaluatejs.assert_called_with("window.clearProjectSearch?.()")
        win.handle(back)
        self.assertEqual(self.s.page,"dashboard")
