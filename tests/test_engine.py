import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from selrotiux import imports, runner, storage
from selrotiux.engine import Library, free_port
from selrotiux.preview import Snapshot, snapshot
from selrotiux.render import render
from selrotiux.session import Session


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.lib = Library(self.path / "workspace")

    def archive(self, files):
        with zipfile.ZipFile(self.lib.inbox / "example.zip", "w") as z:
            for name, text in files:
                z.writestr(name, text)
        return "example.zip"

    def test_zip_wrapper_catalogue_and_config(self):
        name = self.archive([("repo/index.html", "hello"), ("repo/styles/site.css", "body{}")])
        c = self.lib.stage(name)
        self.assertEqual(c.plan.compatibility, "Supported")
        self.assertFalse(self.lib.items())
        key = self.lib.install(c)
        self.assertTrue((self.lib.sources / key / "index.html").exists())
        self.lib.update(key, port=9333)
        config = json.loads((self.lib.folder(key) / "project.json").read_text())
        self.assertEqual(config["port"], 9333)
        self.assertEqual(Library(self.lib.base).get(key)["plan"].port, 9333)
        self.lib.update(key, archive=True)
        self.assertFalse(self.lib.items())
        self.assertTrue((self.lib.sources / key / "index.html").is_file())

    def test_invalid_paths(self):
        for name in ("../../danger", "C:/issue", "/absolute", "nested/../outside",
                     ".git/config", "x/.GIT/hooks/post-checkout", "COM1.txt", "a:stream", "bad."):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.lib.stage(self.archive([(name, "text")]))
        # The Windows ZIP writer normalizes backslashes. Simulate an incoming raw entry.
        with self.assertRaises(ValueError):
            imports.archive_parts(zipfile.ZipInfo("x\\y"))
        self.assertEqual(list(self.lib.sources.iterdir()), [])
        with self.assertRaises(ValueError):
            self.lib.stage("../else.zip")
        with self.assertRaises(ValueError):
            self.lib.folder("..")

    def test_zip_symlink_and_size(self):
        sym = zipfile.ZipInfo("link")
        sym.create_system = 3
        sym.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaises(ValueError):
            self.lib.stage(self.archive([(sym, "target")]))
        with patch.object(imports, "MAX_FILES", 1), self.assertRaises(ValueError):
            self.lib.stage(self.archive([("a", "1"), ("b", "2")]))
        with self.assertRaises(ValueError):
            self.lib.stage(self.archive([("Root/a", "1"), ("Root/A", "2")]))

    def test_github_allowlist(self):
        for bad in ("ssh://github.com/a/b", "https://github.com.example/a/b",
                    "https://user@github.com/a/b", "https://github.com/a/../b",
                    "https://github.com/a/b?x=1", "https://github.com/a/b;exit"):
            with self.assertRaises(ValueError):
                imports.git_plan(bad, "", self.path)
        for branch in ("--upload-pack", "../main", "foo;echo", "x y"):
            with self.assertRaises(ValueError):
                imports.git_plan("https://github.com/a/b", branch, self.path)
        _, command = imports.git_plan("Https://GitHub.com/User/Repo.git", "feature/next", self.path)
        self.assertIn("https://github.com/User/Repo.git", command)
        self.assertIn("feature/next", command)
        self.assertIn("--no-recurse-submodules", command)

    @patch("selrotiux.imports.subprocess.run")
    def test_git_failure_cleans_stage(self, run):
        run.return_value.returncode = 1
        run.return_value.stderr = b"offline"
        with self.assertRaisesRegex(ValueError, "offline"):
            self.lib.stage("https://github.com/example/test")
        self.assertFalse(self.lib.items())
        self.assertFalse(run.call_args.kwargs.get("shell"))
        self.assertEqual(run.call_args.kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")

    def test_review_python_before_execution(self):
        z = self.archive([("app.py", "from flask import Flask\napp=Flask(__name__)\napp.run(port=8765)"),
                          ("requirements.txt", "flask")])
        c = self.lib.stage(z)
        self.assertEqual(c.plan.kind, "Python web")
        self.assertEqual(c.plan.port, 8765)
        self.assertEqual(len(c.plan.install), 2)
        with patch("subprocess.Popen") as popen, self.assertRaises(PermissionError):
            self.lib.install(c)
        popen.assert_not_called()
        self.lib.discard(c)
        self.assertFalse(self.lib.folder(c.key, self.lib.sources).exists())

    def test_node_and_override(self):
        z = self.archive([("index.html", "Hi"), ("package.json", json.dumps({
            "scripts": {"start": "node server.js", "postinstall": "exit 8"}, "dependencies": {"a": "1"}}))])
        with patch("shutil.which", return_value="node"):
            c = self.lib.stage(z)
        self.assertEqual(c.plan.kind, "Node.js")
        self.assertIn("--ignore-scripts", c.plan.install[0])
        self.assertIn("postinstall", c.plan.scripts)
        self.assertEqual(self.lib.stage(z, entry="index.html").plan.kind, "Static")
        with self.assertRaises(ValueError):
            self.lib.stage(z, entry="../index.html")

    def test_unsupported_and_invalid_config(self):
        c = self.lib.stage(self.archive([("Dockerfile", "FROM alpine")]))
        with self.assertRaises(ValueError):
            self.lib.install(c, approved=True)
        for port in (-1, 80, 65536):
            with self.assertRaises(ValueError):
                imports.detect(self.path, self.lib.envs, port=port)
        self.assertGreater(free_port(0), 1023)

    def test_policy_and_changed_plan(self):
        with patch("shutil.which", return_value="node"):
            c = self.lib.stage(self.archive([("server.js", "console.log(1)")]))
            key = self.lib.install(c)
        self.assertTrue(self.lib.needs_approval(key, "standard"))
        self.lib.update(key, trusted=True)
        self.assertFalse(self.lib.needs_approval(key, "standard"))
        self.assertTrue(self.lib.needs_approval(key, "strict"))
        self.lib.update(key, port=3001)
        self.assertTrue(self.lib.needs_approval(key, "standard"))

    def test_log_rotation_and_stale_identity(self):
        folder = self.lib.base
        with patch.object(runner, "MAX_LOG", 10):
            runner.append(folder, b"first")
            runner.append(folder, b"second")
        self.assertEqual((folder / "previous.log").read_bytes(), b"first")
        runner.record(folder, pid=12, start="old", port=8123)
        with patch.object(runner, "identity", return_value="new"):
            self.assertNotIn("pid", runner.state(folder))

    def test_untrusted_names_in_launcher(self):
        db = storage.open_store(self.path)
        self.addCleanup(db.close)
        storage.save(db, storage.read(db), storage.Preferences("strict"))
        c = self.lib.stage(self.archive([("index.html", "abc")]), name="<script>bad</script>")
        self.lib.install(c)
        session = Session(db)
        html = render(session, False)
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", html)
        self.assertNotIn("<script>bad", html)
        self.assertIn("manage-" + c.key, session.actions())
        session.apply("import")
        render(session, False)
        self.assertNotIn("manage-" + c.key, session.actions())

    def test_preview_filters_and_rejects_other_hosts(self):
        url = "http://127.0.0.1:8050/"
        view = Snapshot(url)
        for path in ("//other.test/x", "http://127.0.0.1:8051/", "file:///x", "data:text/html,x"):
            self.assertEqual(view.fetch(path), ("", b""))
        with self.assertRaises(ValueError):
            snapshot("https://example.com/")
        with patch.object(Snapshot, "fetch", return_value=("text/html", b'<script>bad()</script>'
                          b'<h1 onclick="bad()">Good</h1><iframe src="/"></iframe>')):
            doc = snapshot(url)
        self.assertIn("<h1>Good</h1>", doc)
        self.assertNotIn("bad()", doc)
        self.assertNotIn("<iframe", doc)
