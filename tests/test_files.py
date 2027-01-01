import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from selrotiux import storage
from selrotiux.session import Session
from selrotiux.render import render
from selrotiux.file_access import Access
from selrotiux.files import scan


class FileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        db = storage.open_store(self.root / "app")
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.s.tab("files")
        self.p = self.s.projects
        self.ui = self.p.files
        self.home = self.root / "home"
        self.system = self.root / "system"
        self.home.mkdir()
        self.system.mkdir()
        self.access = self.ui.access = Access(self.p.lib.base, self.home, self.system)
        self.p.job = lambda message, task, done: done(task())

    def click(self, action):
        render(self.s, False)
        self.s.apply(action)

    def test_unlock(self):
        self.click("permissions")
        render(self.s, True)
        self.assertNotIn("level-2", self.s.actions())
        for i in (1,2):
            self.click("level-"+str(i))
            self.assertEqual(self.access.level, i-1)
            self.click("grant")
        self.click("level-1")
        self.assertEqual(self.access.level, 0)
        self.assertEqual(Session(self.s.db).projects.files.access.level, 0)

    def test_launch_review(self):
        candidate = self.p.lib.stage_file("My test.py", b"print(1)")
        self.p.review(candidate)
        self.click("install")
        self.p.window = Mock()
        self.p.window.prompt.return_value = {"args": '--title "a b" ; $x'}
        self.p.lib.launch = Mock(return_value={"exit":0})
        self.click("arguments")
        self.assertEqual(self.s.page, "authorize")
        self.p.lib.launch.assert_not_called()
        self.click("allow")
        self.assertEqual(self.p.lib.launch.call_args.args[-1], ("--title","a b",";","$x"))
        self.assertEqual(self.s.page, "logs")

    def test_static(self):
        candidate = self.p.lib.stage_file("space page.html", b"<p>ok")
        self.p.review(candidate)
        self.assertEqual(candidate.plan.entry, "index.html")
        self.click("cancel")
        self.assertEqual(self.s.page, "files")
        self.assertFalse((self.p.lib.sources / candidate.key).exists())

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST") == "1", "Termux Node runtime")
    def test_node_arguments(self):
        import time
        lib = self.p.lib
        candidate = lib.stage_file("demo.js", b"console.log(JSON.stringify(process.argv.slice(2)))")
        key = lib.install(candidate)
        args = ("a b", ";", "{port}")
        with self.assertRaises(PermissionError):
            lib.launch(key, "standard", args=args)
        try:
            lib.launch(key, "strict", True, expected=candidate.plan, args=args)
            for _ in range(80):
                if lib.status(key).get("exit") is not None:
                    break
                time.sleep(.05)
            self.assertEqual(lib.status(key).get("exit"), 0)
            self.assertIn('["a b",";","{port}"]', lib.logs(key))
            self.assertNotIn("a b", lib.history(key)[0]["command"])
        finally:
            lib.stop(key)

    @unittest.skipUnless(os.name == "posix", "Termux directory handles")
    def test_writes(self):
        path = self.home / "hello"
        with self.assertRaises(PermissionError):
            self.access.save(path,b"a",None)
        self.access.level = 1
        self.access.save(path,b"a",None)
        old = self.access.read(path)[1]
        self.access.save(path,b"b",old)
        with self.assertRaises(ValueError):
            self.access.save(path,b"c",old)
        for target in (self.system/"test", self.home/".config"):
            with self.assertRaises(PermissionError):
                self.access.save(target,b"x",None)
        self.access.level = 2
        self.access.save(self.system/"test",b"x",None)
        with self.assertRaises(PermissionError):
            self.access.save(self.p.lib.base/"test",b"x",None)

    @unittest.skipUnless(os.name == "posix", "Termux directory handles")
    def test_links(self):
        (self.home/"link").symlink_to(self.system)
        (self.system/"hi.py").write_bytes(b"ok")
        self.access.level = 2
        with self.assertRaises(OSError):
            self.access.save(self.home/"link"/"new",b"hi",None)
        self.assertEqual(scan(self.access,self.home,True,"hi")[0],[])

    @unittest.skipUnless(os.name == "posix", "Termux directory handles")
    def test_browse(self):
        (self.home/"<test>.py").write_bytes(b"print(2)")
        (self.home/".secret").write_bytes(b"abc")
        self.click("location-0")
        self.assertIn("&lt;test&gt;",render(self.s,True))
        self.assertNotIn(".secret",render(self.s,False))
        self.click("item-0")
        self.click("add-project")
        self.assertEqual(self.s.page, "review")
        self.assertEqual(len(list((self.p.lib.sources/self.p.candidate.key).iterdir())),1)
