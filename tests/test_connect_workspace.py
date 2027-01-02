import os
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from selrotiux.file_access import Access
from selrotiux.connect.workspace import Workspace, Problem


@unittest.skipUnless(os.name == "posix", "uses Android directory descriptors")
class Remote(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.folder = self.home / "Project"
        self.folder.mkdir()
        self.file = self.folder / "main.py"
        self.file.write_bytes(b"print(1)\r\n")
        self.access = Access(self.home/".data/workspace", home=self.home, prefix=self.home/"usr")
        self.busy = False
        self.w = Workspace(self.access, self.folder, lambda: self.busy)
        self.doc = self.w.read("main.py")

    def edit(self):
        self.access.level = 1
        self.w.unlock()
        return self.w.propose("main.py", self.doc["version"], "print(2)\n")

    def test_limits(self):
        with self.assertRaises(Problem):
            self.w.unlock()
        self.access.level = 1
        with self.assertRaises(Problem):
            self.w.propose("main.py", self.doc["version"], "blocked")
        for name in (".env", "credentials.json", "private.pem", ".git", "id_rsa", "binary.txt"):
            (self.folder/name).write_bytes(b"\0" if name=="binary.txt" else b"secret")
        (self.folder/"link.py").symlink_to(self.file)
        (self.folder/"dir").symlink_to(self.home)
        (self.folder/"big.txt").write_bytes(b"x"*262145)
        for name in (".env", "private.pem", "link.py", "dir/Project/main.py", "binary.txt",
                     "credentials.json", "../main.py", "/main.py", "big.txt", "id_rsa", "a//b"):
            with self.subTest(name=name), self.assertRaises((OSError, ValueError)):
                self.w.read(name)
        self.assertFalse({"private.pem", "link.py", "dir", ".env"} & {row["name"] for row in self.w.listing("")["items"]})
        from unittest.mock import patch
        info = list(self.file.stat())
        info[3] = 2
        with patch.object(self.access, "read", return_value=(b"text", os.stat_result(info))):
            self.assertRaises(Problem, self.w.read, "main.py")

    def test_review_undo(self):
        key = self.edit()
        self.assertEqual(self.file.read_bytes(), b"print(1)\r\n")
        self.assertRaises(Problem, self.w.decide, "other", True)
        self.w.decide(key, True)
        self.assertEqual(self.file.read_bytes(), b"print(2)\r\n")
        self.assertRaises(Problem, self.w.decide, key, True)
        self.w.restore()
        self.assertEqual(self.file.read_bytes(), b"print(1)\r\n")

    def test_denied(self):
        self.w.decide(self.edit(), False)
        self.assertEqual(self.file.read_bytes(), b"print(1)\r\n")

    def test_conflict(self):
        key = self.edit()
        self.file.write_text("local")
        self.assertRaises(Problem, self.w.decide, key, True)
        self.assertEqual(self.file.read_text(), "local")

    def test_relock(self):
        key = self.edit()
        self.access.level = 0
        self.assertRaises(Problem, self.w.decide, key, True)
        self.assertEqual(self.file.read_bytes(), b"print(1)\r\n")

    def test_replaced_root(self):
        key = self.edit()
        self.folder.rename(self.home/"Old")
        self.folder.mkdir()
        self.file.write_text("replacement")
        self.assertRaises(Problem, self.w.decide, key, True)
        self.assertRaises(Problem, self.w.read, "main.py")
        self.assertEqual(self.file.read_text(), "replacement")

    def test_watcher(self):
        key = self.edit()
        self.busy = True
        self.assertRaises(Problem, self.w.decide, key, True)
        self.assertEqual(self.file.read_bytes(), b"print(1)\r\n")

    def test_stale_grant_and_cancellation(self):
        with self.assertRaises(Problem):
            self.w.request("/read", {"key":"stale", "path":"main.py"})
        key = self.edit()
        self.w.request("/cancel", {"key":self.w.key, "id":key})
        self.assertRaises(Problem, self.w.decide, key, True)
        self.assertEqual(self.file.read_bytes(), b"print(1)\r\n")

    def test_expiry_and_size(self):
        from unittest.mock import patch
        key = self.edit()
        with patch("time.monotonic", return_value=self.w.pending.expires):
            self.assertRaises(Problem, self.w.decide, key, True)
        self.assertEqual(self.w.result["status"], "expired")
        self.assertRaises(Problem, self.w.propose, "main.py", self.doc["version"], "x"*131073)
        self.assertRaises(Problem, self.w.propose, "main.py", self.doc["version"], "x"*17000)
        self.assertEqual(self.file.read_bytes(), b"print(1)\r\n")

    def test_no_overwrite_on_undo(self):
        self.w.decide(self.edit(), True)
        self.file.write_text("newer content")
        self.assertRaises(Problem, self.w.restore)
        self.assertEqual(self.file.read_text(), "newer content")

    def test_busy_schedule_and_link(self):
        from selrotiux.connect.workspace import active
        from types import SimpleNamespace
        from unittest.mock import Mock
        import sqlite3
        index = self.home / "index.db"
        with closing(sqlite3.connect(index)) as db, db:
            db.execute("create table linked_roots(project,path)")
            db.execute("insert into linked_roots values('proj',?)", (str(self.folder),))
            db.execute("create table routines(id,body)")
            db.execute("create table schedules(routine,state)")
        lib = SimpleNamespace(index=index, display_status=Mock(return_value={"pid": 1}))
        projects = SimpleNamespace(lib=lib, automation=SimpleNamespace(store=SimpleNamespace(path=index)))
        self.assertTrue(active(projects, self.folder))
        lib.display_status.return_value = {}
        self.assertFalse(active(projects, self.folder))
        import json
        with closing(sqlite3.connect(index)) as db, db:
            db.execute("insert into routines values(1,?)", (json.dumps({"folder":str(self.folder)}),))
            db.execute("insert into schedules values(1,'active')")
        self.assertTrue(active(projects, self.folder))
