import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from zipfile import ZipFile

from selrotiux import git_tools as git, storage
from selrotiux.render import render
from selrotiux.session import Session
from selrotiux.static_site import Static, ThreadingHTTPServer
from selrotiux.preview import snapshot


@unittest.skipUnless(shutil.which("git"), "Git required")
class GitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.edit("init")
        self.path = self.root / "index.html"
        self.path.write_text("first\n")

    def edit(self, action, *args):
        git.apply(self.root, git.inspect(self.root), action, args, level=2)

    def file(self, index=0):
        repo = git.inspect(self.root)
        row = repo.changes[index]
        diff = git.read_change(self.root, repo, row)
        self.edit("file", row, diff)
        return diff[0]

    def commit(self):
        self.edit("commit", "Local Tester", "local@example.invalid", "Test snapshot")

    def test_local_cycle(self):
        self.assertEqual(self.file().strip(), "first")
        self.file()
        self.assertEqual(git.inspect(self.root).changes[0].state, "?")
        self.file()
        self.commit()
        self.assertIn("Test snapshot", git.inspect(self.root).history[0])
        details = git.commit_details(self.root, git.inspect(self.root), 0)
        self.assertIn("Local Tester", details)
        self.assertIn("+first", details)
        self.edit("create", "first/topic")
        self.path.write_text("second\n")
        self.assertIn("+second", self.file())
        self.file()
        self.file()
        self.commit()
        self.edit("switch", "main")
        self.assertEqual(self.path.read_text(), "first\n")
        self.path.unlink()
        self.assertIn("-first", self.file())
        self.commit()
        self.assertFalse(self.path.exists())

    def test_stale_file_and_index(self):
        repo = git.inspect(self.root)
        row = repo.changes[0]
        diff = git.read_change(self.root, repo, row)
        self.path.write_text("changed")
        with self.assertRaises(ValueError):
            self.edit("file", row, diff)
        self.file()
        repo = git.inspect(self.root)
        self.path.write_text("third")
        self.file(0 if not git.inspect(self.root).changes[0].staged else 1)
        with self.assertRaises(ValueError):
            git.apply(self.root, repo, "commit", ("A","a@test","B"), level=2)

    def test_permissions_and_config(self):
        repo = git.inspect(self.root)
        for level in (0,1):
            with self.assertRaises(PermissionError):
                git.apply(self.root, repo, "file", level=level)
        with (self.root / ".git/config").open("a") as config:
            config.write("\n[include]\npath = other\n")
        with self.assertRaisesRegex(ValueError, "Custom"):
            git.inspect(self.root)

    def test_new_repository_exclusions(self):
        (self.root / ".env").write_text("local")
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules/example.js").write_text("test")
        self.assertEqual([c.path for c in git.inspect(self.root).changes], ["index.html"])

    def test_ignored_file_blocks_switch(self):
        self.file()
        self.commit()
        self.edit("create", "topic")
        ignore = self.root / ".git/info/exclude"
        ignore.write_text("")
        env = self.root / ".env"
        env.write_text("tracked")
        self.file()
        self.commit()
        self.edit("switch", "main")
        ignore.write_text(".env\n")
        env.write_text("local")
        with self.assertRaises(ValueError):
            self.edit("switch", "topic")
        self.assertEqual(env.read_text(), "local")

    def test_no_hooks_or_parent_discovery(self):
        hooks = self.root / ".git/hooks"
        hooks.mkdir(exist_ok=True)
        hook = hooks / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o700)
        self.file()
        self.commit()
        child = self.root / "sub"
        child.mkdir()
        self.assertFalse(git.inspect(child).index)
        for bad in ("--force", "foo..bar", "a.lock"):
            with self.assertRaises(ValueError):
                self.edit("create", bad)
        self.path.write_text("unsaved")
        with self.assertRaises(ValueError):
            self.edit("create", "topic")

    def test_literal_paths_and_identity(self):
        other = self.root / "-[abc] & notes"
        other.write_text("notes")
        self.file()
        self.assertTrue(any(c.path == other.name and c.staged for c in git.inspect(self.root).changes))
        with self.assertRaises(ValueError):
            self.edit("commit", "Test", "bad", "summary")
        self.commit()
        self.assertEqual(git.inspect(self.root).changes[0].path, self.path.name)

    @unittest.skipUnless(os.name == "posix", "Unix links")
    def test_links(self):
        self.path.unlink()
        self.path.symlink_to(self.root / ".git/config")
        with self.assertRaises(ValueError):
            self.file()
        (self.root / ".git/refs/link").symlink_to(self.path)
        with self.assertRaises(ValueError):
            git.inspect(self.root)

    def test_ui_review_and_navigation(self):
        db = storage.open_store(self.root / "profile")
        self.addCleanup(db.close)
        session = Session(db)
        session.update(mode="strict")
        p = session.projects
        p.job = lambda label, work, success: success(work())
        with ZipFile(p.lib.inbox / "web.zip", "w") as z:
            z.writestr("index.html", "<script>untrusted()</script>")
        p.installed(p.lib.install(p.lib.stage("web.zip")))
        render(session, False)
        session.apply("git")
        self.assertIn("No repository", render(session, False))
        self.assertNotIn("init", session.actions())
        for action in ("access","grant","grant","init","apply","diff-0"):
            render(session, False)
            session.apply(action)
        self.assertIn("&lt;script&gt;untrusted", render(session, True))
        self.assertNotIn("<script>untrusted", render(session, True))
        session.apply("apply")
        self.assertIn("1 staged", render(session, False))
        session.back()
        self.assertEqual(session.page, "manage")
        with patch.object(p.lib,"url",return_value="http://127.0.0.1:8161/"), patch("subprocess.run") as run:
            p.preview(external=True, live=True)
            self.assertEqual(run.call_args.args[0][-1],"http://127.0.0.1:8161/?selroti-live")


class LiveTest(unittest.TestCase):
    def test_opt_in_and_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "index.html"
            path.write_bytes(b"<h1>First</h1>")
            with patch.object(Path, "cwd", return_value=path.parent), ThreadingHTTPServer(("127.0.0.1",0), Static) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    url = f"http://127.0.0.1:{server.server_port}/"
                    with urlopen(url) as response:
                        self.assertEqual(response.read(), path.read_bytes())
                        tag = response.headers["ETag"]
                    with urlopen(url+"?selroti-live") as response:
                        body = response.read()
                        self.assertIn(b"location.reload()", body)
                        self.assertEqual(len(body), int(response.headers["Content-Length"]))
                    path.write_bytes(b"<h1>Second</h1>")
                    with urlopen(Request(url,method="HEAD")) as response:
                        self.assertNotEqual(tag, response.headers["ETag"])
                        self.assertEqual(response.read(), b"")
                    self.assertIn("Second", snapshot(url))
                finally:
                    server.shutdown()
                    worker.join()
