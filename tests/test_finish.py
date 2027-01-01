"""Motion, task escalation, and screen layout contracts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from selrotiux import android, storage
from selrotiux.render import render
from selrotiux.session import Session


class Finish(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = storage.open_store(Path(root.name))
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict",sample="no")
        self.s.tab("dashboard")

    def window(self):
        tg = Mock()
        tg.Activity.return_value.getconfiguration.return_value = {}
        w = android.Window(tg,Mock(),self.s)
        self.addCleanup(w.pool.shutdown)
        self.addCleanup(w.help_pool.shutdown)
        w.display.event("selrotiux:mounted:"+w.display.frame.token)
        w.view.evaluatejs.reset_mock()
        self.s.projects.message = "Refreshing…"
        return w

    def test_fast_work_skips_indicator(self):
        w = self.window()
        w.submit(lambda:True,lambda _:None)
        w.paint()
        w.view.evaluatejs.assert_not_called()
        w.complete()
        self.assertEqual(self.s.page,"dashboard")
        self.assertNotIn("selrotiWait",str(w.view.evaluatejs.call_args_list))

    def test_brief_work_preserves_page(self):
        w = self.window()
        old = w.display.frame
        w.submit(lambda:True,lambda _:None)
        w.busy_due = 0
        w.paint()
        self.assertFalse(w.busy_shown)
        self.assertIs(w.display.frame,old)
        self.assertIn("selrotiWait",w.view.evaluatejs.call_args.args[0])
        self.assertIn(old.token,w.view.evaluatejs.call_args.args[0])
        w.complete()
        self.assertIn("selrotiDone",str(w.view.evaluatejs.call_args_list))
        self.assertNotEqual(old.prefix,self.s.prefix)

    def test_slow_work_escalates_once(self):
        w = self.window()
        w.submit(lambda:True,lambda _:None)
        for _ in range(3):
            w.busy_due = 0
            w.paint()
        self.assertEqual(w.display.frame.page,"busy")
        self.assertTrue(w.busy_shown)
        self.assertEqual(w.view.evaluatejs.call_count,2)
        w.complete()
        self.assertEqual(self.s.page,"dashboard")

    def test_settings_search_and_basic_mode(self):
        self.s.tab("settings")
        w = self.window()
        markup = w.display.frame.markup
        self.assertEqual(markup.count('class="setting-section"'),3)
        self.assertIn("Search settings",markup)
        self.assertTrue(w.display.event("selrotiux:search:1"))
        self.assertTrue(w.display.searching)
        self.s.javascript = False
        self.s.update(motion="reduced",text_size="large")
        html = render(self.s,True)
        self.assertIn("dark large reduced",html)
        self.assertNotIn("<script",html)
        for title in ("Workspace tools","System and software","Maintenance","Recovery","Motion"):
            self.assertIn(title,html)

    def test_files_capacity_and_unavailable(self):
        self.s.tab("files")
        with patch("selrotiux.dashboard.storage",return_value=("30 GiB","Of 100",30)):
            html = render(self.s,False,frame=True).markup
            self.assertIn("70% used",html)
            self.assertIn("30 GiB free",html)
        with patch("selrotiux.dashboard.storage",return_value=("Unavailable","",None)):
            html = render(self.s,True,frame=True).markup
            self.assertNotIn('class="capacity"',html)
            self.assertIn("Storage analyzer",html)

    def test_empty_library_and_import(self):
        self.s.tab("home")
        markup = render(self.s,False,frame=True).markup
        self.assertIn("library-art",markup)
        self.s.apply("import")
        self.assertIn("link-source",render(self.s,True,frame=True).markup)
        self.assertTrue({"github","link-folder","reload"} <= self.s.actions())
