"""Exercise the permission boundary without cloud credentials."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from selrotiux import ai, ai_tools as tools, storage
from selrotiux.render import render
from selrotiux.session import Session


class PermissionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = storage.open_store(Path(folder.name))
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.s.javascript = False
        self.s.tab("dashboard")
        p = self.s.projects
        p.window = Mock(foreground=True)
        p.window.prompt.return_value = {"content":"Check my Python version"}
        p.job = lambda message,task,done: done(task())
        self.ui = p.ai
        self.request = self.enterContext(patch.object(ai,"request",return_value=("python",9)))
        self.runner = self.enterContext(patch.object(tools,"run",return_value=tools.Result("Exit 0","<secret-output>",True)))
        self.inspect = self.enterContext(patch.object(tools,"identity",return_value=("installed",)))
        for action in ["ai","connection","providers","provider-local","return"]:
            self.tap(action)

    def tap(self,action):
        render(self.s,False)
        self.s.apply(action)
        return render(self.s,True)

    def suggest(self):
        self.tap("terminal-check")
        return self.tap("send")

    def test_chat_cannot_grant_permission(self):
        self.tap("write")
        self.tap("send")
        self.assertEqual(self.s.page,"ai")
        self.assertNotIn("allow-once",self.s.actions())
        self.inspect.assert_not_called()
        self.runner.assert_not_called()

    def test_only_an_exact_id(self):
        for reply in ("none","python; date","python\nstorage","python --version",
                      "Python","/bin/python","<b>python</b>",'{"name":"python"}',"python\u202e"):
            self.request.return_value = (reply,0)
            self.assertIn("Nothing ran",self.suggest())
            self.assertIsNone(self.ui.pending)
            self.assertNotIn("allow-once",self.s.actions())
        self.runner.assert_not_called()
        self.inspect.assert_not_called()

    def test_one_run_separate_share(self):
        html = self.suggest()
        self.assertIn("Low risk",html)
        self.assertIn("python -I -S --version",html)
        payload = json.loads(self.request.call_args.args[-1])
        self.assertEqual(payload["messages"][0]["content"],tools.INSTRUCTIONS)
        self.runner.assert_not_called()
        stale = self.s.prefix+"allow-once"
        callback = self.s.projects.actions["allow-once"]
        self.assertIn("&lt;secret-output&gt;",self.tap("allow-once"))
        self.assertIsNone(self.s.decode(stale))
        with self.assertRaises(ValueError):
            callback()
        self.runner.assert_called_once()
        self.assertNotIn("secret-output",str(self.ui.history))
        self.assertIn("secret-output",self.tap("explain-check"))
        self.assertFalse(self.ui.check_mode)
        self.request.assert_called_once()
        self.tap("detach")
        self.tap("send")
        self.assertNotIn(b"secret-output",self.request.call_args.args[-1])
        self.assertIsNone(self.ui.latest)

    def test_decline_back_and_background(self):
        self.suggest()
        stale = self.s.projects.actions["allow-once"]
        self.s.projects.window.foreground = False
        with self.assertRaises(ValueError):
            stale()
        self.s.projects.window.foreground = True
        self.tap("deny")
        self.assertIsNone(self.ui.pending)
        self.suggest()
        with self.assertRaises(ValueError):
            stale()
        self.s.back()
        self.assertIsNone(self.ui.pending)
        self.runner.assert_not_called()

    def test_sensitive_result(self):
        self.request.return_value = ("processes",9)
        self.tap("device")
        self.tap("check-mode")
        self.assertIn("Private information",self.tap("send"))
        self.tap("allow-once")
        self.tap("close-check")
        self.tap("last-check")
        self.assertNotIn("secret-output",self.tap("explain-check"))
        self.tap("send")
        self.assertNotIn(b"secret-output",self.request.call_args.args[-1])
        self.assertNotIn("secret-output","\n".join(self.s.db.iterdump()))

    def test_unavailable(self):
        self.inspect.return_value = ()
        self.assertIn("unavailable",self.suggest())
        self.assertNotIn("allow-once",self.s.actions())
        self.runner.assert_not_called()


class RunnerTests(unittest.TestCase):
    def test_expiry_and_changed_tool(self):
        with patch.object(tools,"identity",side_effect=[("v1",),("v2",)]),patch("subprocess.Popen") as start:
            plan = tools.propose("python")
            self.assertIn("expired",tools.run(replace(plan,expires=0)).status)
            self.assertIn("changed",tools.run(plan).status)
            start.assert_not_called()

    def test_profiles(self):
        for provider,spec in ai.PROVIDERS.items():
            if provider=="custom":
                continue
            c = ai.Config(provider,spec.model,spec.url)
            _,raw = ai.payload(c,"fake",[("user","Check CPU")],False,instructions=tools.INSTRUCTIONS)
            body = json.loads(raw)
            prompt = body["system"] if provider=="anthropic" else body["messages"][0]["content"]
            self.assertEqual(prompt,tools.INSTRUCTIONS)

    @unittest.skipUnless(os.name=="posix","POSIX subprocess handling")
    def test_output_and_time_limits(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(tools,"BIN",Path(folder)):
            exe = Path(folder)/"python"
            for program,expected in (("print('x'*9000)","output limit"),("import time;time.sleep(8)","time limit"),
                                     ("import os;print(os.getenv('TEST_ENV_MARKER','clean'))","Exit 0")):
                exe.write_text("#!"+sys.executable+"\n"+program+"\n")
                exe.chmod(0o700)
                with patch.object(tools,"TIMEOUT",2),patch.dict(os.environ,{"TEST_ENV_MARKER":"private"}):
                    result = tools.run(tools.propose("python"))
                self.assertIn(expected,result.status)
                if result.success:
                    self.assertEqual(result.output,"clean")
            exe.unlink()
            exe.symlink_to(sys.executable)
            self.assertFalse(tools.propose("python").identity)

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST")=="1","Termux only")
    def test_termux_process(self):
        for key in ("python","architecture","storage","memory"):
            with self.subTest(key=key):
                result = tools.run(tools.propose(key))
                self.assertTrue(result.success,result.status)
                self.assertTrue(result.output)
                if key=="python":
                    self.assertIn("Python 3.",result.output)
