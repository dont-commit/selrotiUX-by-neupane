import base64
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from selrotiux import ai, android, progress, storage, work_help
from selrotiux.render import render
from selrotiux.session import Session


class Activity(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        db = storage.open_store(Path(root.name))
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.s.tab("home")
        self.agent = self.s.projects.ai
        self.agent.init()
        self.agent.choose("local")
        self.status = progress.Status("Installing tools")
        self.status.start -= 11
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown)
        self.help = work_help.WorkHelp(self.agent,self.pool)

    def act(self,action):
        self.help.action(action,self.status.terminal(),self.status.snapshot()[2])

    def test_delay_and_finish(self):
        with patch.object(progress.time,"monotonic",return_value=self.status.start+9.99):
            self.assertIsNone(self.status.terminal())
            self.act("open")
            self.assertFalse(self.help.opened)
        with patch.object(progress.time,"monotonic",return_value=self.status.start+10):
            self.assertEqual(self.status.terminal()["idle"],10)
            self.status.finish()
        self.assertTrue(self.status.terminal()["done"])
        self.assertEqual(self.status.terminal()["idle"],10)

    def test_fragmented_package_output(self):
        out = self.status.run(progress.Output)
        for chunk in (b"Get:12 https://example.invalid/SECRET/ suite/main arm64 ffmpeg arm64 1.2 [35 kB]\rSet",
                      b"ting up nano:arm64 (8.0) ...\nAuth:SECRET\nIgn:2 https://SECRET",
                      b"\nTemporary failure resolving 'SECRET'\nBuilding dependency tree...\n"):
            out.feed(chunk)
        tail = self.status.terminal()
        self.assertTrue(tail["stream"])
        for text in ("ffmpeg 1.2 [35 kB]","Setting up nano:arm64 (8.0)","Ign:2","resolve","Building dependency"):
            self.assertIn(text,str(tail))
        self.assertNotIn("SECRET",str(tail))
        self.assertEqual(self.status.snapshot()[0],"Resolving dependencies")

    def test_basic_and_bound(self):
        for n in range(120):
            self.status.update("Step <tag> "+str(n))
        self.assertEqual(len(self.status.terminal()["lines"]),60)
        self.s.page = "busy"
        self.s.javascript = False
        self.s.projects.progress = self.status
        text = render(self.s,False)
        self.assertIn("work-basic",text)
        self.assertIn("Step &lt;tag&gt; 119",text)
        self.assertNotIn("<tag>",text)
        self.assertNotIn("<script",text)

    def test_review_and_ask_once(self):
        self.status.update("Local /home/private https://site.invalid/user token=SECRET")
        with patch.object(ai,"request",return_value=("Keep waiting",20)) as request:
            self.act("open")
            request.assert_not_called()
            frozen = self.help.state()["snippet"]
            self.status.update("NEW")
            action = self.help.nonce+"-"+base64.urlsafe_b64encode(b"Is this stuck?").decode()
            self.act(action)
            self.help.future.result(3)
            self.help.poll()
            self.act(action)
            request.assert_called_once()
            message = json.loads(request.call_args.args[2])["messages"][-1]["content"]
            self.assertIn(frozen,message)
            for hidden in ("private","site.invalid","SECRET","NEW"):
                self.assertNotIn(hidden,message)
            self.assertIn("Is this stuck?",message)
            self.assertEqual(self.help.state()["answer"],"Keep waiting")
            self.act("refresh")
            self.assertIn("NEW",self.help.state()["snippet"])
            self.act("close")
            self.assertIsNone(self.help.state())

    def test_git_and_package_plan(self):
        feed = self.status.run(progress.Output).feed
        feed(b"remote: Receiving objects:  45% (9/20), 1.2 MiB\rResolving deltas: 100% (6/6)\n")
        feed(b"Inst nano (8.3 Ubuntu:26.04 [arm64])\n")
        lines = str(self.status.terminal()["lines"])
        self.assertIn("45% (9/20)",lines)
        self.assertIn("100% (6/6)",lines)
        self.assertIn("Plan · Inst nano 8.3",lines)

    def test_closed_question_and_wrong_nonce_rejected(self):
        self.act("open")
        action = self.help.nonce+"-SGVsbG8="
        self.act("refresh")
        with patch.object(ai,"request") as request:
            self.act(action)
            self.act("close")
            self.act(action)
            request.assert_not_called()

    def test_provider_error_and_limits(self):
        with patch.object(ai,"request",side_effect=ValueError("Offline")):
            self.act("open")
            self.act(self.help.nonce+"-SGVscG8=")
            self.assertRaises(ValueError,self.help.future.result,3)
            self.assertTrue(self.help.poll())
            self.assertEqual(self.help.error,"Offline")
            self.s.db.execute("UPDATE ai_limits SET requests=0")
            self.s.db.commit()
            self.act(self.help.nonce+"-SGVscG8=")
            self.assertIn("limit",self.help.error)
            self.assertIsNone(self.help.future)

    def test_delayed_injection(self):
        tg = Mock()
        tg.Activity.return_value.getconfiguration.return_value = {}
        w = android.Window(tg,Mock(),self.s)
        self.addCleanup(w.pool.shutdown)
        self.addCleanup(w.help_pool.shutdown)
        w.submit(lambda:None,lambda _:None)
        w.busy_due = w.next_progress = 0
        w.paint()
        w.live_progress = True
        w.progress_tick()
        self.assertNotIn("mountActivity",w.view.evaluatejs.call_args.args[0])
        w.status.start -= 11
        w.next_progress = 0
        w.progress_tick()
        self.assertIn("Summon AI",w.view.evaluatejs.call_args.args[0])
        w.complete()
        self.assertIsNone(self.s.projects.progress)
