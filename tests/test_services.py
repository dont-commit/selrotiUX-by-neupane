"""Service actions, process ownership and lifecycle in disposable profiles."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from selrotiux import engine, runner, services, storage
from selrotiux.session import Session
from selrotiux.render import render


class Profile:
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        db = storage.open_store(self.path)
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.p = self.s.projects
        self.lib = self.p.lib
        with ZipFile(self.lib.inbox / "demo.zip", "x") as z:
            z.writestr("index.html", "test")
        self.key = self.lib.install(self.lib.stage("demo.zip", name="Test <one>"))
        self.ui = self.p.services
        self.p.job = lambda msg, task, done: done(task())


class Pages(Profile, unittest.TestCase):
    def click(self, name):
        render(self.s, True)
        self.s.apply(name)
        return render(self.s, False)

    def test_review(self):
        self.s.tab("dashboard")
        self.assertIn("Test &lt;one&gt;", self.click("services"))
        self.click("svc-" + self.key)
        self.click("timer-900")
        self.click("retries-1")
        self.click("on-close-1")
        html = self.click("review")
        self.assertIn("Stop on close", html)
        self.assertIn("15 min", html)
        self.assertIn("Once", html)
        with patch.object(self.lib, "launch", return_value={}) as run:
            self.click("approve")
            self.assertEqual(run.call_args.kwargs["service"], (1, 900))
            self.assertTrue(run.call_args.kwargs["approved"])
        self.click("log")
        self.s.back()
        self.assertEqual(self.s.page, "service")
        self.s.back()
        self.assertEqual(self.s.page, "services")
        self.s.back()
        self.assertEqual(self.s.page, "dashboard")

    def test_bulk_excludes_pty(self):
        self.ui.hub("home")
        with patch.object(self.lib, "display_status", return_value=dict(pid=12, start="s", port=8123, interactive=True)):
            render(self.s, False)
            self.assertNotIn("stop-all", self.s.actions())
            self.click("svc-" + self.key)
            self.assertNotIn("pause", self.s.actions())
            self.assertNotIn("review", self.s.actions())

    def test_bulk_confirms(self):
        self.ui.hub("home")
        with patch.object(self.lib, "display_status", return_value=dict(pid=12, start="s", port=1234)):
            self.assertIn("Test &lt;one&gt;", self.click("stop-all"))
            self.click("cancel")
            self.assertEqual(self.s.page, "services")
        selected = [(self.key, "Test", (12, "old"))]
        with patch.object(self.lib, "status", return_value=dict(pid=12, start="new")), patch("os.killpg", create=True) as kill:
            self.assertIn("Stopped 0", services.stop_group(self.lib, selected))
            with self.assertRaises(ValueError):
                services.suspend(self.lib, self.key, (12, "old"), False)
            kill.assert_not_called()

    def test_damaged_and_stale(self):
        folder = self.lib.folder(self.key)
        runner.record(folder, pid=42, start="stale", port=6789, service=True, worker=43, worker_start="also stale")
        self.assertEqual(services.label(self.lib.status(self.key)), "Process lost")
        runner.record(folder, service=True, exit=0, until="bad")
        self.assertIn("error", self.lib.display_status(self.key))

    def test_recover_orphan(self):
        folder = self.lib.folder(self.key)
        runner.record(folder, pid=12, start="sup", port=8090, worker=34, worker_start="w", service=True)
        with patch.object(runner, "identity", side_effect=lambda pid: "w" if pid == 34 else None):
            state = self.lib.status(self.key)
            self.assertTrue(state["orphan"])
            self.assertEqual(services.ticket(state), (34, "w"))

    def test_default_manual(self):
        self.p.show("manage", self.key)
        self.click("service")
        self.assertIn("Retry · Off", self.click("review"))
        self.click("cancel")
        self.s.back()
        self.assertEqual(self.s.page, "manage")
        self.assertEqual(services.elapsed(3699), "1h 1m")


@unittest.skipUnless(os.name == "posix" and os.environ.get("SELROTI_DEVICE_TEST") == "1", "Termux only")
class Device(Profile, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.lib.stop, self.key)

    def service(self, restart=False):
        return self.lib.launch(self.key, "strict", approved=True, restart=restart,
                               expected=self.lib.get(self.key)["plan"], service=(1, 900),
                               previous=services.ticket(self.lib.status(self.key)))

    def wait(self, check, timeout=8):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            state = self.lib.status(self.key)
            if check(state):
                return state
            time.sleep(.05)
        self.fail(str(self.lib.status(self.key)) + self.lib.logs(self.key)[-450:])

    def test_service_lifecycle(self):
        first = self.service()
        self.assertTrue(first["worker"])
        self.wait(lambda s: engine.listening(s["port"]))
        self.lib.close_projects()
        other = engine.Library(self.lib.base)
        self.assertEqual(other.launch(self.key, "strict")["pid"], first["pid"])
        target = services.worker(first)
        services.suspend(other, self.key, target, False)
        self.wait(services.paused)
        services.suspend(other, self.key, target, True)
        self.wait(lambda s: not services.paused(s))
        second = self.service(True)
        self.assertNotEqual(first["pid"], second["pid"])
        with self.assertRaises(ValueError):
            other.stop(self.key, expected=services.ticket(first))
        self.assertFalse(engine.listening(first["port"]))
        services.suspend(other, self.key, services.worker(second), False)
        self.wait(services.paused)
        other.rules(self.key, 1, 0, 512)
        other.close_projects()
        self.assertFalse(other.status(self.key).get("pid"))
        self.assertIsNone(runner.identity(second["worker"]))

    def test_review_guards(self):
        plan = self.lib.get(self.key)["plan"]
        for options in ((9, 0), (0, -1), (1, 4)):
            with self.assertRaises(PermissionError):
                self.lib.launch(self.key, "strict", True, expected=plan, service=options)
        with self.assertRaises(PermissionError):
            self.lib.launch(self.key, "strict", service=(0, 0))
        with patch.object(self.lib, "get", return_value=dict(self.lib.get(self.key), linked="sample")):
            with self.assertRaises(PermissionError):
                self.lib.launch(self.key, "strict", True, expected=plan, service=(1, 0))

    def helper(self, code, retries, seconds=0, limit=0):
        folder = self.lib.folder(self.key)
        proc = subprocess.Popen([sys.executable, "-I", runner.__file__, str(folder), "8123", str(limit),
                                 "512", "--service", str(retries), str(seconds), sys.executable,
                                 "-I", "-c", code], start_new_session=True, cwd=self.path)
        self.addCleanup(proc.wait, timeout=12)
        self.addCleanup(self.lib.stop, self.key)
        return proc

    def test_retry_budget(self):
        self.helper("raise SystemExit(9)", 1).wait(timeout=10)
        state = self.lib.status(self.key)
        self.assertEqual(state["exit"], 9)
        self.assertEqual(state["attempt"], 1)
        self.assertEqual(self.lib.logs(self.key).count("Worker exited with code 9"), 2)

    def test_retry_recovers(self):
        self.helper("from pathlib import Path;p=Path('flag');c=0 if p.exists() else 7;p.touch();exit(c)", 3).wait(timeout=10)
        state = self.lib.status(self.key)
        self.assertEqual(state["attempt"], 1)
        self.assertEqual(state["exit"], 0)
        self.assertEqual(state["reason"], "Finished")

    def test_stop_multiple(self):
        first = self.service()
        key = self.lib.install(self.lib.stage("demo.zip"))
        self.addCleanup(self.lib.stop, key)
        second = self.lib.launch(key, "strict", approved=True, expected=self.lib.get(key)["plan"], service=(0,0))
        selected = [(self.key, "first", services.ticket(first)), (key, "second", services.ticket(second))]
        self.assertIn("Stopped 2 of 2", services.stop_group(self.lib, selected))
        for item in (self.key, key):
            self.assertFalse(self.lib.status(item).get("pid"))

    def test_stop_during_backoff(self):
        proc = self.helper("raise SystemExit(6)", 3)
        self.wait(lambda s: s.get("retry_at"))
        self.lib.stop(self.key)
        proc.wait(timeout=4)
        self.assertEqual(self.lib.status(self.key)["reason"], "Stopped")
        self.assertNotIn("Retry 1 of", self.lib.logs(self.key))

    def test_timer(self):
        self.helper("import time;time.sleep(20)", 3, 2).wait(timeout=6)
        self.assertEqual(self.lib.status(self.key)["reason"], "Timer ended")

    def test_memory_no_retry(self):
        self.helper("import time;x=bytearray(145*1024*1024);time.sleep(10)", 3, limit=128).wait(timeout=7)
        self.assertIn("memory rule", self.lib.status(self.key)["reason"])
        self.assertNotIn("Retry 1 of", self.lib.logs(self.key))
