"""Distro management, live widgets, selection and access boundaries."""
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from selrotiux import distros,storage
from selrotiux.engine import Library
from selrotiux.file_access import Access
from selrotiux.render import render
from selrotiux.session import Session


class Tools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name).resolve()
        db = storage.open_store(self.path/"app")
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.p = self.s.projects
        self.p.job = lambda message,task,done: done(task())
        self.p.window = Mock()
        self.f = self.p.files
        self.home = self.path/"home"
        self.home.mkdir()
        self.f.access = Access(self.p.lib.base,self.home,self.path/"system")
        self.script = self.home/"hello.sh"
        self.script.write_text("echo 123")
        self.note = self.home/"a.txt"
        self.note.write_text("test")
        self.rows = [(path,path.stat()) for path in (self.note,self.script)]
        self.f.state = ("folder",(self.home,"","",self.rows,""),0)
        self.s.tab("files")

    def click(self,key):
        render(self.s,True)
        self.s.apply(key)
        return render(self.s,True)

    def test_basic_selection(self):
        self.s.javascript = False
        self.assertIn("Select items",render(self.s,False))
        self.click("select-items")
        html = self.click("item-1")
        self.assertIn("1 selected",html)
        self.assertIn("8 B",html)
        self.assertNotIn("Compress",html)
        self.assertTrue({"move","copy","recycle","run-script","rename","details","copy-path"}<=self.s.actions())
        html = self.click("pick-all")
        self.assertIn("12 B",html)
        self.assertNotIn("rename",self.s.actions())
        self.assertIn("hello.sh",self.click("details"))
        self.s.back()
        self.assertEqual(len(self.f.selection),2)
        self.click("cancel-select")
        self.assertIsNone(self.f.selection)

    @unittest.skipUnless(os.name=="posix","Termux files")
    def test_favourites(self):
        self.click("pick-1")
        self.click("favourite-files")
        self.f.reset()
        self.assertIn("hello.sh",self.click("favourites"))
        self.click("unfav-0")
        self.assertFalse(self.f.favourites())
        self.assertTrue(self.script.exists())

    def test_read_only(self):
        self.click("pick-0")
        self.click("move")
        self.assertEqual(self.f.state[0],"access")
        self.assertIsNone(self.f.clip)
        self.click("level-1")
        self.click("grant")
        self.s.back()
        self.assertEqual(len(self.f.selection),1)
        self.click("move")
        self.assertIn("Paste here",render(self.s,False))
        self.assertTrue(self.note.exists())
        self.click("cancel-clip")
        self.assertIsNone(self.f.clip)

    def test_protected_and_managed(self):
        self.f.access.level=1
        protected=self.home/".secret"
        protected.touch()
        self.f.begin(protected,protected.stat())
        self.click("recycle")
        self.assertEqual(self.f.state[0],"access")
        self.s.back()
        managed=self.p.lib.index
        self.f.begin(managed,managed.stat())
        self.f.access.level=2
        with self.assertRaises(ValueError):
            self.click("recycle")
        self.assertTrue(managed.exists())

    def test_copy_paths(self):
        self.click("pick-0")
        self.click("pick-all")
        with patch("shutil.which",return_value="termux-clipboard-set"),patch("subprocess.run") as run:
            self.click("copy-path")
            self.assertEqual(run.call_args.args[0],["termux-clipboard-set"])
            self.assertEqual(run.call_args.kwargs["input"],f"{self.note}\n{self.script}".encode())

    def test_widgets(self):
        self.s.tab("dashboard")
        active = SimpleNamespace(title="work <demo>",closed=threading.Event(),key=None)
        self.p.terminals.items=[active]
        html=render(self.s,True)
        self.assertIn("Resume · work &lt;demo&gt;",html)
        self.assertIn("view-linux",self.s.actions())
        self.s.apply("view-terminals")
        self.assertIs(self.p.terminals.active,active)
        active.closed.set()
        self.s.tab("dashboard")
        self.click("view-terminals")
        self.assertEqual(self.s.page,"sessions")
        self.s.tab("dashboard")
        self.click("view-timers")
        self.assertEqual(self.s.page,"schedules")
        self.s.back()
        self.assertEqual(self.s.page,"dashboard")

    def test_layout_migration(self):
        lib = self.p.lib
        with lib.db() as db:
            db.execute("DELETE FROM widgets WHERE kind IN ('linux','timers','terminals')")
            db.execute("UPDATE widgets SET enabled=0 WHERE kind='ram'")
        other=Library(lib.base)
        before=other.organizer.dashboard()[0]
        self.assertFalse(next(w["enabled"] for w in before if w["kind"]=="ram"))
        self.assertEqual(len(before),10)
        other.organizer.edit("timers","wide")
        after=Library(lib.base).organizer.dashboard()[0]
        self.assertFalse(next(w["wide"] for w in after if w["kind"]=="timers"))

    @unittest.skipUnless(os.name=="posix","Termux files")
    def test_favourites_filter_and_stale_link(self):
        hidden = self.home/".config"
        hidden.touch()
        self.f.favourite(((hidden,None),),False)
        self.f.reset()
        self.assertNotIn(".config",self.click("favourites"))
        self.f.visible={"hidden"}
        self.assertIn(".config",render(self.s,False))
        hidden.unlink()
        hidden.symlink_to(self.note)
        self.assertNotIn(".config",render(self.s,False))

    @unittest.skipUnless(os.name=="posix","Termux files")
    def test_multi_copy_and_recycle(self):
        dest = self.home/"dest"
        dest.mkdir()
        self.f.access.level=1
        self.click("select-items")
        self.click("pick-all")
        self.click("copy")
        self.f.browse(dest)
        self.click("paste")
        self.click("confirm-op")
        self.assertEqual((dest/self.script.name).read_bytes(),self.script.read_bytes())
        self.click("select-items")
        self.click("pick-all")
        self.click("recycle")
        self.click("confirm-op")
        self.assertEqual(list(dest.iterdir()),[])
        self.assertTrue(self.note.exists())


class Containers(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        (self.root/"demo/rootfs").mkdir(parents=True)
        for mock in (patch.object(distros,"root",return_value=self.root),
                     patch.object(distros,"cli",return_value="/bin/proot-distro")):
            mock.start()
            self.addCleanup(mock.stop)

    def test_arguments(self):
        self.assertEqual(distros.operation("login","demo","bob").argv[1:],
                         ("login","--isolated","--user","bob","demo"))
        install=distros.operation("install","alpine","alpine:latest")
        self.assertEqual(install.argv[1:],("install","--name","alpine","alpine:latest"))
        for value in ("../other","--bad","a b",";x","/tmp"):
            with self.assertRaises(ValueError):
                distros.operation("rename","demo",value)
            with self.assertRaises(ValueError):
                distros.operation("install","new",value)
        with self.assertRaises(ValueError):
            distros.operation("install","demo","ubuntu")

    def test_stale_and_busy(self):
        op=distros.operation("remove","demo")
        with patch.object(distros,"snapshot",return_value={"demo":1}):
            with self.assertRaises(ValueError):
                op.check()
        (self.root/"demo").rename(self.root/"old")
        (self.root/"demo/rootfs").mkdir(parents=True)
        with self.assertRaises(ValueError):
            op.check()

    def test_sessions(self):
        with patch.object(distros,"query",side_effect=["demo\nalpine\n","PID CONTAINER TYPE USER\n432 demo login root now anything"]):
            self.assertEqual(distros.snapshot(),{"alpine":0,"demo":1})

    def test_delete_review(self):
        db=storage.open_store(self.root/"profile")
        self.addCleanup(db.close)
        s=Session(db)
        s.update(mode="strict")
        p=s.projects
        p.window=Mock()
        p.terminals.start=Mock()
        p.distros.select("demo")
        render(s,True)
        s.apply("linux-remove")
        self.assertIn("Permanently",render(s,True))
        p.window.prompt.return_value={"name":"other"}
        with self.assertRaises(ValueError):
            s.apply("confirm-linux")
        p.terminals.start.assert_not_called()
