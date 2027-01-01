import os
from pathlib import Path
import tempfile
import unittest

from selrotiux import file_ops as ops, visibility, storage
from selrotiux.files import scan
from selrotiux.file_access import Access


class Filters(unittest.TestCase):
    def test_names(self):
        for name in ("main.py","settings.json","notes.md","backup.zip","build","temp","script.tmp.py"):
            self.assertIsNone(visibility.classify(name,False))
        self.assertIsNone(visibility.classify("dist",True))
        self.assertEqual(visibility.classify(".git",True),"dev")
        self.assertEqual(visibility.classify(".env",False),"hidden")

    def test_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = storage.open_store(Path(tmp))
            self.assertFalse(visibility.enabled(db))
            visibility.toggle(db,"dev")
            db.close()
            db = storage.open_store(Path(tmp))
            self.assertEqual(visibility.enabled(db),{"dev"})
            db.close()


@unittest.skipUnless(os.name == "posix", "Termux file operations")
class Operations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.home = root / "home"
        self.home.mkdir()
        self.a = Access(root/"profile"/"workspace",self.home,root/"system")
        self.a.workspace.mkdir(parents=True)
        self.file = self.home / "demo.py"
        self.file.write_text("hello")
        self.a.level = 1

    def act(self,action,path,dest=None):
        ops.apply(self.a,action,[(path,path.lstat())],dest)

    def test_filter_scan(self):
        groups = {"hidden":[".env"],"dev":["node_modules",".git",".venv","venv","build"],
                  "cache":["__pycache__",".pytest_cache",".mypy_cache","x.pyc"],
                  "temp":["a.tmp","b.temp"],"system":[".DS_Store","Thumbs.db"]}
        (self.home/"package.json").touch()
        for names in groups.values():
            for name in names:
                if name in ("node_modules",".git",".venv","venv","build","__pycache__",".pytest_cache",".mypy_cache"):
                    (self.home/name).mkdir()
                    (self.home/name/"nested.py").touch()
                else:
                    (self.home/name).touch()
        for key,names in groups.items():
            actual = {p.name for p,_ in scan(self.a,self.home,{key})[0]}
            self.assertEqual(actual,set(names)|{"demo.py","package.json"})
        self.assertFalse(scan(self.a,self.home,set(),"nested")[0])
        self.assertEqual(len(scan(self.a,self.home,{"dev"},"","Scripts")[0]),6)

    def test_roundtrip(self):
        folder = self.home/"notes"
        ops.apply(self.a,"New folder",[],folder)
        self.act("Copy",self.file,folder)
        self.act("Rename",self.file,self.home/"other")
        self.act("Move",self.home/"other",folder)
        self.act("Recycle",folder)
        record, = ops.records(self.a)
        folder.mkdir()
        with self.assertRaises(FileExistsError):
            ops.recover(self.a,record)
        folder.rmdir()
        ops.recover(self.a,record)
        self.assertEqual((folder/"other").read_text(),"hello")
        self.act("Recycle",folder)
        ops.recover(self.a,ops.records(self.a)[0],True)
        self.assertFalse(ops.records(self.a))

    def test_guard(self):
        folder = self.home / "visible"
        folder.mkdir()
        (folder / ".env").touch()
        with self.assertRaises(PermissionError):
            self.act("Recycle",folder)
        self.a.level = 0
        with self.assertRaises(PermissionError):
            self.act("Recycle",self.file)
        self.a.level = 1
        with self.assertRaises(PermissionError):
            self.act("Rename",self.file,self.home/".secret")
        link = self.home/"link"
        link.symlink_to(self.file)
        with self.assertRaises(ValueError):
            self.act("Recycle",link)
        self.assertTrue(self.file.exists())
