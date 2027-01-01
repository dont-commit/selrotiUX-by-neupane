import base64
import io
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from selrotiux import storage, studio, transfer
from selrotiux.render import render
from selrotiux.session import Session


class Viewers(unittest.TestCase):
    def test_render(self):
        for kind,data in (("Markdown",b"# Example\n<script>bad</script>"), ("CSV",b"a,b\n<script>,0"),
                          ("JSON",b'{"name":"<script>"}'), ("Text",b"</textarea><script>")):
            self.assertNotIn("<script>",studio.preview(kind,data))

    def test_zip(self):
        content = io.BytesIO()
        with ZipFile(content,"w") as z:
            z.writestr("demo.txt",b"private contents")
        result = studio.preview("ZIP",content.getvalue())
        self.assertIn("demo.txt",result)
        self.assertNotIn("private contents",result)

    @unittest.skipUnless(hasattr(sqlite3.Connection,"deserialize"), "SQLite snapshots")
    def test_sqlite(self):
        db = sqlite3.connect(":memory:")
        db.execute("create table names (name)")
        db.execute("insert into names values ('Android')")
        db.commit()
        self.assertIn("Android",studio.database(db.serialize()))
        db.close()


@unittest.skipUnless(os.name=="posix","Termux descriptors")
class Linked(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        env = patch.dict(os.environ,HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        self.root = self.home/"Workshop"
        self.root.mkdir()
        self.path = self.root/"main.py"
        self.path.write_text("print('hello')")
        db = storage.open_store(self.home/".profile")
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.lib = self.s.projects.lib

    def test_cancel_unlink_restore(self):
        c = self.lib.stage_link(self.root)
        self.lib.discard(c)
        self.assertTrue(self.path.exists())
        self.assertFalse(c.plan.install)
        key = self.lib.install(c,approved=True)
        self.assertEqual(self.lib.source_root(key),self.root)
        self.lib.update(key,archive=True)
        transfer.restore(self.lib,key)
        self.assertTrue(self.path.exists())
        self.root.rename(self.home/"old")
        self.root.mkdir()
        with self.assertRaises(ValueError):
            self.lib.source_root(key)

    def test_editor(self):
        doc = self.s.projects.studio
        doc.open(self.path)
        with self.assertRaises(ValueError):
            doc.receive("0-1-eA==")
        self.s.projects.files.access.level=1
        doc.open(self.path)
        self.assertIn("codepad",render(self.s,False))
        text = "x = 'नमस्ते'\n" * 250
        value = base64.urlsafe_b64encode(text.encode()).decode()
        for i in range(0,len(value),4096):
            end = i+4096 >= len(value)
            self.assertEqual(doc.receive(f"{i//4096}-{int(end)}-"+value[i:i+4096]),end)
        self.assertNotEqual(text,self.path.read_text())
        doc.save()
        self.assertEqual(text,self.path.read_text())

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST"),"Device launch")
    def test_launch(self):
        (self.root/"support.py").write_text("message = 'Android'")
        c = self.lib.stage_link(self.root)
        key = self.lib.install(c,approved=True)
        self.path.write_text("import support; print('Edited on',support.message)")
        with self.assertRaises(PermissionError):
            self.lib.launch(key,"standard")
        try:
            self.lib.launch(key,"strict",True,expected=c.plan)
            for _ in range(100):
                if self.lib.status(key).get("exit") is not None:
                    break
                time.sleep(.05)
            self.assertIn("Edited on Android",self.lib.logs(key))
        finally:
            self.lib.stop(key)
