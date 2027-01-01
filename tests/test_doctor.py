"""Offline diagnostics using disposable libraries, never real repairs."""
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from selrotiux import doctor, storage, runner
from selrotiux.render import render
from selrotiux.session import Session


class Doctor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.db = storage.open_store(self.home)
        self.addCleanup(self.db.close)
        self.s = Session(self.db)
        self.s.update(mode="strict")
        self.p = self.s.projects
        self.lib = self.p.lib
        self.p.job = lambda label, work, done: done(work())

    def site(self, html=b"<h1>Ready</h1>"):
        self.key = self.lib.install(self.lib.stage_file("Private.html", html))
        self.root = self.lib.source_root(self.key)
        self.folder = self.lib.folder(self.key)

    def titles(self):
        return {c.title for c in doctor.project(self.lib, self.key).checks}

    def click(self, name):
        render(self.s, False)
        self.s.apply(name)
        return render(self.s, True)

    def test_environment_readonly(self):
        self.site()
        before = list(self.db.iterdump())
        with patch.object(doctor, "local", return_value=None), patch.object(doctor.shutil, "disk_usage") as disk:
            disk.return_value.free = 100
            rows = doctor.environment(self.lib,self.p.files.access).checks
        states = {c.title:c.level for c in rows}
        self.assertEqual(states["Free space"], "review")
        self.assertEqual(states["Background execution"], "info")
        self.assertEqual(states["Preferences database"], "ok")
        self.assertEqual(states["Project catalogue"], "ok")
        self.assertEqual(before,list(self.db.iterdump()))
        self.assertEqual(0,self.p.files.access.level)

    def test_package_simulation(self):
        with patch.object(doctor.shutil, "which", return_value="cmd"), patch.object(doctor,"local",side_effect=["","done"]) as run:
            self.assertEqual("ok",doctor.package_health().level)
            self.assertEqual(("apt-get","-s","check"),run.call_args.args)
        with patch.object(doctor.shutil,"which",return_value="cmd"), patch.object(doctor,"local",return_value="pending"):
            self.assertEqual("review",doctor.package_health().level)
        with patch.object(doctor,"local",return_value="45"):
            self.assertEqual("review",doctor.standby().level)

    def test_assets_and_missing_entry(self):
        self.site(b'<link rel="stylesheet" href="x.css"><script src="//example.org/a.js"></script>')
        self.assertIn("Unavailable site assets", self.titles())
        (self.root / "x.css").write_text("body{}")
        self.assertIn("Local assets", self.titles())
        (self.root / "index.html").unlink()
        self.assertIn("Entry file unavailable", self.titles())
        self.root.rename(self.home / "moved")
        self.assertIn("Project folder unavailable", self.titles())

    def test_collision_and_active(self):
        self.site()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            sock.listen()
            port = sock.getsockname()[1]
            self.lib.update(self.key, port=port)
            self.assertIn("Port unavailable", self.titles())
            self.assertEqual("review",doctor.occupied(self.lib).level)
            with patch.object(self.lib,"status",return_value={"pid":12,"port":port}):
                self.assertIn("Preview port", self.titles())
                self.assertNotIn("Port unavailable",self.titles())
        self.assertIn("Loopback port", self.titles())

    def test_recognition_and_last_run(self):
        cases = {"Error: Cannot find module 'express'":"Missing Node module",
                 "ModuleNotFoundError: No module named 'flask'":"Missing Python module",
                 "EOFError: EOF when reading a line":"Interactive input needed",
                 "EACCES":"Access denied", "EADDRINUSE":"Port collision", "ENOSPC":"Storage exhausted",
                 "Failed building wheel":"Package build failed"}
        for log, title in cases.items():
            self.assertEqual(doctor.explain(log).title, title)
            self.assertIsNone(doctor.last_issue({"exit":0},log))
            self.assertIsNone(doctor.explain(log+"\n[now] PORT=8181 $ node index.js\nUnclear"))

    def test_log_explanation_and_redaction(self):
        self.site()
        runner.record(self.folder, exit=1)
        runner.append(self.folder, "EADDRINUSE <script>secret()</script>")
        self.p.show("logs",self.key)
        page = render(self.s,False)
        self.assertIn("Port collision", page)
        self.assertNotIn("<script>secret",page)
        self.assertIn("Port collision",self.click("diagnose"))
        html = self.click("summary")
        self.assertNotIn("secret()",html)
        self.assertNotIn("Private",html)
        self.s.back()
        self.assertEqual(self.s.page,"diagnostics")
        self.s.back()
        self.assertEqual(self.s.page,"logs")

    def test_corrupt_process(self):
        self.site()
        (self.folder / "state.json").write_text("broken")
        self.p.show("manage",self.key)
        self.assertIn("Unreadable process record",self.click("diagnose"))
        self.assertNotIn("stop",self.s.actions())

    def test_navigation(self):
        self.site()
        self.s.tab("settings")
        with patch.object(doctor, "local", return_value=""):
            self.assertIn("Environment doctor",self.click("doctor"))
            self.assertIn("Check project", self.click("recheck"))
            self.click("choose")
            self.assertIn("Entry file",self.click("pick-0"))
            self.s.back()
            self.assertEqual("doctor-projects",self.s.page)
            self.s.back()
            self.s.back()
            self.assertEqual("settings",self.s.page)
            self.click("drawer")
            self.click("doctor")
            self.s.back()
            self.assertEqual("drawer",self.s.page)

    def test_syntax_without_execution(self):
        marker = self.home / "ran"
        self.assertEqual(doctor.syntax(f"open({str(marker)!r},'w')".encode()).level, "ok")
        self.assertFalse(marker.exists())
        self.assertIn("line 2",doctor.syntax(b"x=1\nif : pass").detail)

    def test_node_dependency_checks(self):
        with patch.object(doctor.shutil,"which",return_value="node"):
            self.key = self.lib.install(self.lib.stage_file("app.js",b"process.exit(9)"))
            root = self.lib.source_root(self.key)
            (root / "package.json").write_text('{"dependencies":{"example":"1.2.3","missing":"^1"}}')
            installed = root / "node_modules/example"
            installed.mkdir(parents=True)
            (installed / "package.json").write_text('{"version":"1.1.0"}')
            self.assertTrue({"Version mismatch","Missing dependencies"} <= self.titles())
            folder = self.lib.folder(self.key)
            runner.record(folder, exit=1)
            runner.append(folder, "Error: Cannot find module 'missing'")
            self.p.show("manage",self.key)
            page = self.click("diagnose")
            self.assertNotIn("Missing Node module", page)
            self.assertIn("could not load missing",page)
            self.assertIn("Cannot find module",self.click("original"))
            self.s.back()
            self.assertEqual(self.s.page,"diagnostics")
            self.click("step-0")
            self.assertEqual(self.s.page,"dependencies")
            self.s.back()
            self.assertEqual(self.s.page,"diagnostics")
            (root / "package.json").write_text('{"scripts":{"start":"node new.js"}}')
            self.assertIn("Launch settings changed",self.titles())
            (root / "package.json").write_text("{")
            self.assertIn("Source inspection",self.titles())

    def test_python_environment(self):
        candidate = self.lib.stage_file("demo.py", b"print('ok')")
        checks = list(doctor.runtime_checks(self.lib, candidate.key,
                      {"plan": candidate.plan, "linked":""}, self.lib.source_root(candidate.key)))
        self.assertEqual(checks[0].title, "Broken Python environment")
