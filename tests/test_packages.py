"""Phase 10 package tests. Never execute a real Termux package change."""
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from selrotiux import storage, dependencies as deps, system_tools as host
from selrotiux.session import Session
from selrotiux.render import render


class Packages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = storage.open_store(Path(self.tmp.name))
        self.addCleanup(self.db.close)
        self.s = Session(self.db)
        self.s.update(mode="strict")
        self.p = self.s.projects
        self.lib = self.p.lib
        self.ui = self.p.packages

    def node(self):
        with patch("selrotiux.imports.shutil.which", return_value="node"):
            key = self.lib.install(self.lib.stage_file("app.js", b"//test"))
        self.root = self.lib.source_root(key)
        self.manifest = self.root / "package.json"
        self.manifest.write_text('{"dependencies":{"@team/core":"1.2.3","missing":"^1"}}')
        scope = self.root / "node_modules/@team/core"
        scope.mkdir(parents=True)
        (scope / "package.json").write_text('{"version":"1.2.2"}')
        return key

    def test_browser(self):
        with patch.object(host, "run", side_effect=[
                "bash|1|installed|yes\njq|1|installed|no", "Listing...\njq/stable 2 arm [upgradable from: 1]",
                "Package: jq\nVersion: 2\nDescription: filter\n\nPackage: abc\nVersion: 1\nDescription: magic"]):
            self.ui.rows = host.catalogue()
        self.assertTrue(self.ui.rows["bash"].protected)
        self.p.show("packages")
        self.assertIn("1 → 2", render(self.s, False))
        self.s.apply("updates")
        self.assertNotIn("bash", render(self.s, True))
        self.s.apply("pkg-0")
        self.assertIn("Review update", render(self.s, False))
        self.s.back()
        self.ui.select("All")
        self.ui.find("magic")
        self.assertIn("abc", render(self.s, False))
        self.s.back()
        self.assertEqual(self.s.page, "settings")

    def test_apt_guards(self):
        with patch.object(host, "catalogue", return_value={"jq": host.Package("jq","1"), "apt": host.Package("apt","1",protected=True)}):
            for name in ("apt", "not-listed", "../jq", "jq;id", "--version"):
                with self.assertRaises(ValueError):
                    host.plan(self.lib, name, "remove")
            with patch.object(host, "run", side_effect=["jq:\n Installed: 1\n Candidate: 2", "Remv jq\nRemv other"]):
                with self.assertRaises(ValueError):
                    host.plan(self.lib, "jq", "remove")
            with patch.object(host, "run", side_effect=["jq:\n Installed: 1\n Candidate: 2", "Inst jq [1] (2)\nConf jq"]):
                tx = host.plan(self.lib, "jq", "update")
                self.assertIn("jq=2", tx.command)

    def test_dependency_page(self):
        key = self.node()
        report = deps.inspect(self.lib, key)
        self.ui.loaded(report)
        html = render(self.s, True)
        self.assertIn("Different version", html)
        self.assertIn("Missing", html)
        self.assertIn("sync", self.s.actions())
        self.ui.previous = "dependencies"
        self.ui.review = deps.plan(self.lib, key, "add", "@team/core", "1.2.3")
        self.p.show("changes")
        self.assertIn("--ignore-scripts", render(self.s, False))
        self.s.apply("cancel")
        self.assertEqual(self.s.page, "dependencies")
        self.s.back()
        self.assertEqual(self.s.page, "manage")

    def test_bad_input(self):
        key = self.node()
        for name in ("--prefix", "a;ls", "x@y", "file:/a", "https://host", "@x/../a", "a b"):
            with self.assertRaises(ValueError):
                deps.plan(self.lib, key, "add", name)
        with self.assertRaises(ValueError):
            deps.plan(self.lib, key, "add", "pkg", "--global")
        with patch.object(self.lib, "status", return_value={"pid":123}):
            with self.assertRaises(ValueError):
                deps.plan(self.lib, key, "sync")
        (self.root / ".npmrc").write_text("global=true")
        with self.assertRaises(ValueError):
            deps.plan(self.lib, key, "add", "abc")

    def test_custom_manifests_and_ranges(self):
        key = self.node()
        self.manifest.write_text('{"dependencies":{"@team/core":"1.2"},"workspaces":["apps/*"]}')
        info = deps.inspect(self.lib, key)
        self.assertEqual(info.issue("@team/core"), "")
        self.assertTrue(info.warning)
        with self.assertRaises(ValueError):
            deps.plan(self.lib, key, "update", "@team/core")

    def test_review_sync(self):
        key = self.node()
        self.ui.previous = "dependencies"
        self.ui.review = deps.plan(self.lib, key, "sync")
        self.p.show("changes")
        doc = render(self.s, False)
        self.assertIn("@team/core 1.2.3", doc)
        self.assertIn("missing ^1", doc)
        self.assertIn("Approve sync", doc)

    def test_package_review_cancel(self):
        self.ui.previous = "package"
        self.ui.name = "jq"
        self.ui.rows = {"jq": host.Package("jq")}
        self.ui.review = ("jq", "install", host.Transaction(("apt-get", "install", "jq"), ("Inst jq", "Inst extra")))
        self.p.show("changes")
        self.assertIn("Also affects extra", render(self.s, False))
        self.s.apply("cancel")
        render(self.s, False)
        self.assertNotIn("approve", self.s.actions())
        self.assertEqual(self.s.page, "package")

    @unittest.skipUnless(os.name == "posix", "symlink support required")
    def test_linked_lockfile(self):
        key = self.node()
        (self.root / "package-lock.json").symlink_to(self.manifest)
        with self.assertRaises(ValueError):
            deps.plan(self.lib, key, "sync")

    def test_linked_read_only(self):
        key = self.node()
        with patch.object(self.lib, "get", return_value=dict(self.lib.get(key), linked=str(self.root))):
            self.ui.loaded(deps.inspect(self.lib, key))
            self.assertIn("read only", render(self.s, False))
            self.assertNotIn("add-dep", self.s.actions())
            with self.assertRaises(ValueError):
                deps.plan(self.lib, key, "sync")

    @unittest.skipUnless(os.name == "posix", "flock required")
    def test_changed_manifest(self):
        key = self.node()
        tx = deps.plan(self.lib, key, "sync")
        self.manifest.write_text("{}")
        with patch("subprocess.Popen") as popen, self.assertRaises(ValueError):
            deps.apply(self.lib, tx)
        popen.assert_not_called()

    def test_pin(self):
        root = Path(self.tmp.name)
        path = root / "requirements.txt"
        path.write_bytes(b"# demo\r\nMy_lib>=1 # keep\r\nother\r\n")
        site = root / ("Lib" if os.name == "nt" else "lib/python3.14") / "site-packages"
        (site / "my_lib-1.3.dist-info").mkdir(parents=True)
        stamp = ((path.name, deps.sha256(path.read_bytes()).hexdigest()),)
        report = deps.Report("", "", root, root, True, {}, {}, (), "", stamp)
        tx = deps.Review(report, "add", "my-lib", "", ())
        deps.save_pin(tx)
        self.assertEqual(path.read_bytes(), b"# demo\r\nmy-lib==1.3  # keep\r\nother\r\n")
        with self.assertRaises(ValueError):
            deps.save_pin(tx)

    @unittest.skipUnless(os.getenv("SELROTI_DEVICE_TEST") == "1" and os.name == "posix", "Termux only")
    def test_device_environment(self):
        rows = host.catalogue()
        self.assertTrue(rows["python"].current)
        self.assertTrue(rows["apt"].protected)
        key = self.lib.install(self.lib.stage_file("example.py", b"pass"), approved=True)
        self.lib.update(key, trusted=True)
        report = deps.apply(self.lib, deps.plan(self.lib, key, "check"))
        self.assertIn("pip", report.installed)
        self.assertTrue(self.lib.get(key)["trusted"])
        req = report.root / "requirements.txt"
        req.write_text("-r ../other.txt")
        with self.assertRaises(ValueError):
            deps.plan(self.lib, key, "sync")
        req.write_text("# test")
        deps.apply(self.lib, deps.plan(self.lib, key, "sync"))
        self.assertFalse(self.lib.get(key)["trusted"])
