"""Phase 4 checks using disposable profiles, never the user's databases."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from selrotiux import storage, transfer, recovery, system_tools as host, runner
from selrotiux.session import Session
from selrotiux.render import render


class Advanced(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.db = storage.open_store(self.base)
        self.addCleanup(self.db.close)
        self.s = Session(self.db)
        self.s.update(mode="strict")
        self.lib = self.s.projects.lib
        for name in ("one", "two"):
            with ZipFile(self.lib.inbox / (name + ".zip"), "x") as z:
                z.writestr("index.html", name)
                z.writestr("CHANGELOG.md", "Changes " + name)
        self.key = self.lib.install(self.lib.stage("one.zip", name="Hills", port=3012))

    def test_export_settings(self):
        lib = self.lib
        root = lib.sources / self.key
        (root / "node_modules").mkdir()
        (root / "node_modules" / "test").write_text("hello")
        lib.update(self.key, trusted=True)
        file = transfer.export(lib, self.key)
        with ZipFile(file) as z:
            self.assertNotIn("node_modules/test", z.namelist())
        full = transfer.export(lib, self.key, True)
        with ZipFile(full) as z:
            self.assertIn("node_modules/test", z.namelist())
        new = lib.install(lib.stage(full.name))
        self.assertEqual(lib.get(new)["plan"].port, 3012)
        self.assertEqual(lib.get(new)["name"], "Hills")
        self.assertFalse(lib.get(new)["trusted"])
        self.assertFalse((lib.sources / new / "node_modules").exists())

    def test_malformed_export(self):
        with ZipFile(self.lib.inbox / "bad.zip", "x") as z:
            z.writestr("index.html", "x")
            z.writestr(transfer.MARK, '{"format":"selrotiux/1","entry":"../x","port":"bad"}')
        with self.assertRaises(ValueError):
            self.lib.stage("bad.zip")

    def test_update_and_rollback(self):
        lib, key = self.lib, self.key
        lib.update(key, trusted=True)
        local = lib.sources / key / "index.html"
        local.write_text("edits")
        candidate, changes = transfer.comparison(lib, key, "two.zip")
        self.assertIn("Changes two", changes)
        with self.assertRaises(PermissionError):
            lib.install(candidate)
        new = lib.install(candidate, approved=True)
        self.assertFalse(lib.get(new)["trusted"])
        self.assertEqual((lib.sources / new / "index.html").read_text(), "two")
        self.assertEqual(len(lib.archives()), 3)
        transfer.restore(lib, key, new)
        self.assertEqual(local.read_text(), "edits")
        self.assertEqual(lib.get(key)["previous"], new)
        self.assertFalse(lib.get(key)["trusted"])
        self.assertEqual(len(lib.items()), 1)

    def test_archived(self):
        self.lib.update(self.key, archive=True)
        self.assertEqual(transfer.archived(self.lib)[0]["id"], self.key)
        transfer.restore(self.lib, self.key)
        self.assertEqual(len(self.lib.items()), 1)
        with self.assertRaises(ValueError):
            transfer.restore(self.lib, self.key)

    def test_git_refs(self):
        folder = self.base / ".git"
        folder.mkdir()
        (folder / "HEAD").write_text("ref: refs/heads/main")
        (folder / "packed-refs").write_text("a"*40 + " refs/heads/main")
        self.assertEqual(transfer.revision(self.base), ("main", "a"*40))
        (folder / "HEAD").write_text("ref: refs/heads/../../bad")
        with self.assertRaises(ValueError):
            transfer.revision(self.base)

    def test_checkpoint_recovery(self):
        self.lib.update(self.key, trusted=True)
        self.lib.rules(self.key, 1, 128, 512)
        self.db.close()
        name = recovery.backup(self.base)
        self.assertIsNone(recovery.backup(self.base, auto=True))
        self.lib.index.write_bytes(b"corruption")
        with self.assertRaises(sqlite3.DatabaseError):
            recovery.backup(self.base)
        self.assertEqual(recovery.snapshots(self.base), [name])
        saved = recovery.restore(self.base, name)
        self.assertEqual((saved / "workspace/records/projects.sqlite3").read_bytes(), b"corruption")
        self.assertFalse(self.lib.get(self.key)["trusted"])
        self.assertFalse(self.lib.get(self.key)["ram_limit"])
        self.assertTrue((self.lib.sources / self.key / "index.html").exists())

    def test_incomplete_checkpoint(self):
        name = recovery.backup(self.base)
        (self.base / "checkpoints" / name / "preferences.sqlite3").write_bytes(b"oops")
        with self.assertRaises(sqlite3.DatabaseError):
            recovery.restore(self.base, name)
        self.assertEqual(len(self.lib.items()), 1)

    def test_rules(self):
        with patch.object(self.lib, "stop") as stop:
            self.lib.close_projects()
            stop.assert_not_called()
            self.lib.rules(self.key, 1, 128, 512)
            self.lib.close_projects()
            stop.assert_called_once_with(self.key)
        with self.assertRaises(ValueError):
            self.lib.rules(self.key, 1, -1, 512)
        self.assertFalse(runner.over_limit(0, "invalid", 128))

    def test_child_environment(self):
        from selrotiux.engine import environment
        with patch.dict(os.environ, SELROTI_RELEASE_TOKEN="test", PYTHONPATH="other", NODE_PATH="global"):
            env = environment(4321, self.base)
        self.assertEqual(env["VIRTUAL_ENV"], str(self.base))
        self.assertTrue(env["PATH"].startswith(str(self.base)))
        self.assertEqual(env["npm_config_global"], "false")
        self.assertFalse({"SELROTI_RELEASE_TOKEN", "PYTHONPATH", "NODE_PATH"}.intersection(env))

    def test_navigation(self):
        self.s.tab("settings")
        for page in ("recovery", "updates", "history"):
            render(self.s, False)
            self.s.apply(page)
            render(self.s, True)
            self.assertNotIn("apply", self.s.actions())
            self.s.back()
            self.assertEqual(self.s.page, "settings")
        for page in ("rules", "versions", "logs"):
            self.s.projects.show("manage", self.key)
            render(self.s, False)
            self.s.apply(page)
            render(self.s, False)
            self.s.back()
            self.assertEqual(self.s.page, "manage")

    def test_logs_and_history(self):
        with self.lib.db() as db:
            self.lib.audit(db, self.key, ["python", "file name.py"])
        self.assertIn("file name.py", self.lib.history()[0]["command"])
        self.s.projects.show("logs", self.key)
        render(self.s, False)
        self.s.apply("save-log")
        self.assertIn("Import", self.s.projects.tools.file.read_text())
        self.s.back()
        render(self.s, False)
        self.s.apply("clear-log")
        render(self.s, False)
        self.s.apply("clear")
        self.assertFalse(self.lib.logs(self.key))

    @patch("selrotiux.system_tools.run")
    def test_package_review(self, execute):
        execute.side_effect = ["python:\n Installed: 3\n Candidate: 3\nnodejs-lts:\n Installed: 2\n Candidate: 3",
                               "Inst nodejs-lts [2] (3)\nConf nodejs-lts"]
        plan = host.plan(self.lib, "nodejs-lts", "update")
        self.assertIn("nodejs-lts=3", plan.command)
        self.assertIn("-s", execute.call_args.args[0])
        with patch.object(host, "plan", return_value=host.Transaction(("other",), ("different",))):
            with self.assertRaises(ValueError):
                host.apply(self.lib, "nodejs-lts", "update", plan)
        self.assertEqual(execute.call_count, 2)

    @patch("selrotiux.system_tools.packages", return_value={"python": ("3","3"), "nodejs": ("2","3")})
    def test_protect_runtime(self, _):
        with self.assertRaises(ValueError):
            host.plan(self.lib, "python", "remove")
        with patch.object(host, "run", return_value="Remv nodejs\nRemv npm"):
            with self.assertRaises(ValueError):
                host.plan(self.lib, "nodejs", "remove")
        with self.assertRaises(ValueError):
            host.plan(self.lib, "nodejs; other", "install")

    @patch("selrotiux.system_tools.urlopen")
    @patch("selrotiux.system_tools.__version__", "0.4.0a1")
    def test_app_updates(self, request):
        request.return_value.__enter__.return_value.read.return_value = json.dumps([
            {"tag_name": "v1.0.0", "draft": True}, {"tag_name": "0.4.0a2", "body": "notes"},
            {"tag_name": "v0.4.0a1"}, {"tag_name": "bad"}])
        self.assertEqual(host.release("https://github.com/example/repo"), ("Update available", "0.4.0a2", "notes"))
        self.assertLess(host.version("v1.0.0rc2"), host.version("1.0.0"))
        with self.assertRaises(ValueError):
            host.release("https://example@github.com/example/repo")


@unittest.skipUnless(os.getenv("SELROTI_DEVICE_TEST") == "1" and os.name == "posix", "Termux only")
class DeviceAdvanced(unittest.TestCase):
    def test_project_readings_and_exit(self):
        from selrotiux.engine import Library
        with tempfile.TemporaryDirectory() as tmp:
            lib = Library(Path(tmp))
            with ZipFile(lib.inbox / "test.zip", "x") as z:
                z.writestr("index.html", "OK")
            key = lib.install(lib.stage("test.zip"))
            try:
                lib.launch(key, "strict")
                self.assertIn("MiB RAM", host.process_metrics(lib, key))
                lib.close_projects()
                self.assertTrue(lib.status(key).get("pid"))
                lib.rules(key, 1, 0, 512)
                lib.close_projects()
                self.assertFalse(lib.status(key).get("pid"))
            finally:
                lib.stop(key)

    def test_device_packages(self):
        from selrotiux.engine import Library
        with tempfile.TemporaryDirectory() as tmp:
            lib = Library(Path(tmp))
            plan = host.plan(lib, "python", "update")
            self.assertIn("--no-remove", plan.command)
            self.assertEqual(set(host.companions()), set(host.PLUGINS))

    def test_device_memory_stop(self):
        from selrotiux.engine import Library
        with tempfile.TemporaryDirectory() as tmp:
            lib = Library(Path(tmp))
            with ZipFile(lib.inbox / "memory.zip", "x") as z:
                z.writestr("main.py", "import time\nblock=bytearray(132*1024**2)\ntime.sleep(25)")
            key = lib.install(lib.stage("memory.zip"), approved=True)
            lib.rules(key, 0, 128, 128)
            try:
                lib.launch(key, "strict", approved=True)
                for _ in range(60):
                    if not lib.status(key).get("pid"):
                        break
                    time.sleep(.15)
                self.assertIn("Stopped by your 128 MiB", lib.logs(key))
                self.assertFalse(lib.status(key).get("pid"))
            finally:
                lib.stop(key)
