"""Disposable files only. Never scan the real home directory in these tests."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch, MagicMock

from selrotiux import analyzer as a, storage, file_ops
from selrotiux.file_access import Access
from selrotiux.render import render
from selrotiux.session import Session


class Fixture:
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "home"
        self.home.mkdir()
        db = storage.open_store(self.home / ".local/share/selrotiux")
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.s.tab("files")
        self.p = self.s.projects
        self.lib = self.p.lib
        self.f = self.p.files
        self.access = self.f.access = Access(self.lib.base, self.home, self.home.parent / "usr",
                                             self.home.parent / "shared")
        self.p.job = lambda msg, task, done: done(task())
        self.old = self.make("tmp/test.tmp")

    def make(self, relative, days=40):
        path = self.home / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b"test")
        stamp = time.time() - a.DAY * days
        os.utime(path, (stamp, stamp))
        return path

    def click(self, name):
        render(self.s, False)
        self.s.apply(name)
        return render(self.s, True)

    def why(self, path, days=7):
        return a.reason(self.access, path, path.lstat(), (), time.time(), days)

class Rules(Fixture, unittest.TestCase):
    def test_rules(self):
        self.assertTrue(self.why(self.old))
        self.assertFalse(self.why(self.old, 90))
        self.assertFalse(self.why(self.make("temp/new.tmp", 2)))
        for path in ("a.tmp", "test.pyc", "tmp/config.json", "tmp/app.py", "tmp/notes.txt", "tmp/.env",
                     ".ssh/tmp/key.tmp", "node_modules/tmp/a.tmp", "venv/tmp/lib.tmp",
                     ".venv/tmp/cfg.tmp", "dist/tmp/a.tmp", "abc/.git/tmp/x.tmp", "Downloads/movie.crdownload",
                     ".cache/pip/wheels/name.whl", "tmp/x.tmp.py", ".local/share/selrotiux/tmp/x.tmp"):
            self.assertFalse(self.why(self.make(path)), path)
        empty = self.make("tmp/zero.tmp")
        empty.write_bytes(b"")
        os.utime(empty, (0,0))
        self.assertFalse(self.why(empty))
        self.assertTrue(self.why(self.make(".npm/_logs/2026-10-01T20_12_38_544Z-debug-0.log")))
        self.assertTrue(self.why(self.make(".cache/pip/selfcheck/" + "a" * 56)))
        self.assertTrue(self.why(self.make("work/.pytest_cache/v/cache/nodeids")))
        self.assertFalse(self.why(self.make("work/.pytest_cache/v/cache/my_data")))

    def test_home_and_dashboard(self):
        self.s.javascript = False
        self.assertIn("Smart Cleaner", self.click("analyzer"))
        self.s.back()
        self.assertEqual(self.f.state[0], "home")
        self.s.tab("dashboard")
        self.click("view-storage")
        self.click("analyzer")
        self.assertEqual(self.s.page, "files")
        self.s.back()
        self.assertEqual(self.s.page, "resource")

    def test_render_and_access(self):
        r = a.Report(self.home, total=4, count=1)
        r.kinds["Temporary"] = 4
        r.suggestions = [a.Candidate(self.old, self.old.lstat(), "Temporary")]
        r.eligible = 1
        self.f.go("usage", r)
        self.assertIn("Smart Cleaner", render(self.s, True))
        self.click("clean")
        self.assertNotIn("review-clean", self.s.actions())
        self.click("pick-0")
        self.click("age-90")
        self.assertNotIn("review-clean", self.s.actions())
        self.click("age-30")
        self.click("pick-page")
        self.click("review-clean")
        self.assertNotIn("recycle-clean", self.s.actions())
        self.click("unlock-clean")
        self.click("level-1")
        self.click("grant")
        self.s.back()
        render(self.s, False)
        self.assertIn("recycle-clean", self.s.actions())
        self.click("cancel")
        self.assertTrue(self.old.exists())

    def test_shared_and_linked(self):
        shared = self.make("../shared/temp/file.tmp").resolve()
        self.assertFalse(self.why(shared))
        self.assertFalse(a.reason(self.access, self.old, self.old.stat(), (self.home / "tmp",), time.time(), 7))

    def test_invalid_batch(self):
        item = a.Candidate(self.old, self.old.stat(), "fake")
        for items, days in (([],7), ([item],0), ([item,item],7)):
            with self.assertRaises(ValueError):
                a.recycle(self.access, self.lib, items, days)
        with self.assertRaises(PermissionError):
            a.recycle(self.access, self.lib, [item], 7)


@unittest.skipUnless(os.name == "posix", "Android descriptor operations")
class Device(Fixture, unittest.TestCase):
    def scan(self, base=None):
        return a.scan(self.access, self.lib, base or self.home)

    def test_counts(self):
        path = self.make("big/docs.zip")
        self.make("big/code.py")
        self.make("big/__pycache__/code.cpython-314.pyc")
        self.make("big/__pycache__/missing.cpython-314.pyc")
        self.make("big/.git/index")
        self.make("big/node_modules/lib.js")
        (path.parent / "link").symlink_to(self.home)
        r = self.scan(path.parent)
        self.assertEqual(r.total, 24)
        self.assertEqual(r.count, 6)
        self.assertEqual(r.skipped, 1)
        self.assertEqual(r.duplicates, 0)
        self.assertEqual(len(r.suggestions), 1)
        self.assertEqual(r.kinds["Dependencies"], 4)
        self.assertEqual(r.kinds["Version control"], 4)
        self.assertEqual(sum(r.folders.values()), r.total)
        self.assertEqual(sum(r.kinds.values()), r.total)
        self.assertEqual(self.access.level, 0)
        self.assertTrue(a.scan(self.access, self.lib, self.home, 1).partial)

    def test_mutations_after_scan(self):
        item, = self.scan().suggestions
        self.access.level = 1
        self.old.write_text("edit")
        self.assertEqual(a.recycle(self.access, self.lib, [item], 7), ([],1))
        self.make("tmp/test.tmp")
        item, = self.scan().suggestions
        self.old.unlink()
        self.old.symlink_to(self.make("source.py"))
        self.assertEqual(a.recycle(self.access, self.lib, [item], 7), ([],1))
        self.assertTrue(self.old.is_symlink())

    def test_locked_hidden(self):
        self.make(".pytest_cache/v/cache/nodeids")
        rows = self.scan().suggestions
        self.assertEqual(len(rows), 2)
        self.access.level = 1
        with self.assertRaises(PermissionError):
            a.recycle(self.access, self.lib, rows, 7)
        self.assertTrue(self.old.exists())
        self.access.level = 2
        moved, skipped = a.recycle(self.access, self.lib, rows, 7)
        self.assertEqual(skipped, 0)
        self.access.level = 0
        self.assertEqual(a.finish(self.access, moved, True), moved)
        self.access.level = 2
        self.assertFalse(a.finish(self.access, moved))

    def test_bin_conflict_and_modified(self):
        self.access.level = 1
        moved, _ = a.recycle(self.access, self.lib, self.scan().suggestions, 7)
        self.assertFalse(self.old.exists())
        self.old.write_text("new")
        self.assertEqual(a.finish(self.access, moved), moved)
        self.assertEqual(self.old.read_text(), "new")
        token = moved[0][0][0]
        (self.home / file_ops.BIN / token).write_text("changed since move")
        self.assertEqual(a.finish(self.access, moved, True), moved)
        self.assertEqual(len(file_ops.records(self.access)), 1)

    def test_review_restore_erase(self):
        self.access.level = 1
        for mode in ("restore","erase"):
            self.click("analyzer" if self.f.state[0]=="home" else "again")
            self.click("smart")
            self.click("pick-0")
            self.click("review-clean")
            self.click("recycle-clean")
            self.assertFalse(self.old.exists())
            self.assertNotIn("erase-clean", self.s.actions())
            if mode == "restore":
                self.click("undo-clean")
                self.assertEqual(self.old.read_bytes(), b"test")
            else:
                self.click("review-erase")
                self.click("cancel")
                self.assertTrue(file_ops.records(self.access))
                self.click("review-erase")
                self.click("erase-clean")
                self.assertFalse(self.old.exists())
            self.assertFalse(file_ops.records(self.access))

    def test_hardlink_metadata(self):
        # Android denies creating hard links. Model two names for the same inode.
        raw = list(self.old.stat())
        raw[3] = 2
        entries = []
        for name in ("a.tmp", "b.tmp"):
            entry = MagicMock()
            entry.name = name
            entry.is_dir.return_value = False
            entry.stat.return_value = os.stat_result(raw)
            entries.append(entry)
        with patch.object(os, "scandir") as listing:
            listing.return_value.__enter__.return_value = entries
            r = self.scan(self.old.parent)
        self.assertEqual(r.duplicates, 1)
        self.assertEqual(r.total, self.old.stat().st_size)
        self.assertFalse(r.suggestions)

    def test_limits(self):
        for i in range(45):
            self.make(f"many/{i}.zip").write_bytes(b"a"*(i+1))
        r = self.scan(self.home / "many")
        self.assertEqual(len(r.largest), 40)
        self.assertEqual(r.largest[0][0], 45)
        self.assertEqual(r.largest[-1][0], 6)

    def test_folder_menu(self):
        self.f.browse(self.old.parent)
        self.click("more")
        self.assertIn("4 B", self.click("analyze-folder"))
        self.click("largest")
        self.assertIn("test.tmp", self.click("large-0"))

    def test_new_link(self):
        item, = self.scan().suggestions
        self.access.level = 1
        with patch.object(a, "linked", return_value=(self.old.parent,)):
            self.assertEqual(a.recycle(self.access, self.lib, [item], 7), ([],1))
        self.assertTrue(self.old.exists())

    def test_quick_scan_matches_full(self):
        for name in ("app.py", "__pycache__/app.cpython-314.pyc", "work/.pytest_cache/v/cache/nodeids",
                     ".npm/_logs/2026-01-01T10_30_00_000Z-debug-0.log", ".cache/pip/selfcheck/" + "a"*56,
                     "node_modules/tmp/module.tmp", ".ssh/tmp/ignored.tmp", "a.tmp", "cache/archive.zip"):
            self.make(name)
        quick = a.scan(self.access, self.lib, self.home, clean_only=True)
        self.assertEqual(quick.eligible, 5)
        self.assertEqual(quick.suggestions, self.scan().suggestions)

    def test_erase_isolated_from_other_bin_items(self):
        self.access.level = 1
        other = self.make("notes.txt")
        file_ops.apply(self.access, "Recycle", [(other,other.stat())], None)
        previous = file_ops.records(self.access)
        moved, skipped = a.recycle(self.access, self.lib, self.scan().suggestions, 7)
        self.assertEqual(skipped, 0)
        self.assertFalse(a.finish(self.access, moved, True))
        self.assertEqual(previous, file_ops.records(self.access))
        file_ops.recover(self.access, previous[0])
        self.assertEqual(other.read_bytes(), b"test")
