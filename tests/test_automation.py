"""Finite automation, storage, dashboard routing and real Termux PTY checks."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from selrotiux import routine_exec, shortcuts, storage
from selrotiux.__main__ import destination
from selrotiux.automation import Plan, Store, TEMPLATES, steps
from selrotiux.file_access import Access
from selrotiux.render import render
from selrotiux.session import Session


class Automation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        db = storage.open_store(self.root)
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.p = self.s.projects
        self.p.job = lambda msg, task, done: done(task())
        self.addCleanup(self.p.terminals.shutdown)
        self.p.window = Mock()
        self.ui = self.p.automation
        self.store = self.ui.store
        self.folder = self.root / "Some files"
        self.folder.mkdir()
        self.p.files.access = Access(self.p.lib.base,self.root)
        self.plan = Plan("Test <text>","python --version",str(self.folder))

    def press(self, action):
        render(self.s,False)
        self.s.apply(action)
        return render(self.s,True)

    def test_library(self):
        self.s.tab("dashboard")
        self.assertIn("Command library",self.press("commands"))
        for i,template in enumerate(TEMPLATES):
            self.assertIn(template[0], self.press(f"template-{i}"))
            self.ui.plan.validate()
            self.s.back()
        self.s.back()
        self.assertEqual(self.s.page,"dashboard")

    def test_commands_shortcut(self):
        self.assertIn(b"--open commands",shortcuts.launcher(self.root,self.root,"commands"))
        destination(self.s,"commands")
        self.assertEqual(self.s.page,"commands")
        self.assertEqual(self.p.terminals.items,[])
        self.s.back()
        self.assertEqual(self.s.page,"dashboard")

    def test_sessions_return(self):
        self.p.terminals.hub("dashboard")
        self.press("commands")
        self.press("template-0")
        with patch.object(self.ui.plan.__class__,"prepare",return_value=(1,1,[["df"]])), patch.object(self.p.terminals,"routine"):
            self.press("review-routine")
            self.press("run-routine")
        self.p.terminals.hub("routine")
        for page in ("routine","commands","dashboard"):
            self.s.back()
            self.assertEqual(self.s.page,page)

    def test_inputs(self):
        self.assertEqual(steps("echo 'two words' '$HOME' ';x'\npwd"),[["echo","two words","$HOME",";x"],["pwd"]])
        for text in ("","x | cat","echo '","pwd\n"*9,"a\0b","x"*4097,"echo "+"a "*65):
            with self.assertRaises(ValueError):
                steps(text)
        for changes in (dict(name=""),dict(count=0),dict(delay=-1),dict(gap=True),dict(folder=".")):
            with self.assertRaises(ValueError):
                self.store.save(replace(self.plan,**changes))

    def test_persistence(self):
        key = self.store.save(self.plan)
        self.store.pin(key,True)
        new = replace(self.plan,delay=10,count=3)
        self.store.save(new,key,self.plan)
        self.assertEqual(Store(self.root).all()[key],(new,True))
        with self.assertRaises(ValueError):
            self.store.remove(key,self.plan)
        with self.assertRaises(ValueError):
            self.store.save(self.plan,key,self.plan)
        self.store.remove(key,new)
        self.assertEqual(self.store.all(),{})

    def test_editor(self):
        self.ui.open("settings")
        self.p.window.prompt.return_value = {"content":"echo 'hi'\npwd"}
        self.press("new-routine")
        self.press("delay-10")
        self.press("count-3")
        self.press("gap-5")
        self.p.window.prompt.return_value = {"content":"<Demo>"}
        self.assertIn("&lt;Demo&gt;",self.press("save-routine"))
        self.press("pin-command-1")
        self.s.tab("dashboard")
        self.assertIn("&lt;Demo&gt;",self.press("quick-1"))
        self.assertEqual(self.p.terminals.items,[])
        self.assertEqual(self.ui.plan.count,3)
        self.assertIn("Delete",self.press("remove-routine"))
        self.press("delete-routine")
        self.assertNotIn("quick-1",self.p.actions)

    def test_pin_limits(self):
        for i in range(6):
            self.store.widget(str(i),True)
            self.store.pin(self.store.save(self.plan),True)
        with self.assertRaises(ValueError):
            self.store.widget("7",True)
        with self.assertRaises(ValueError):
            self.store.pin(self.store.save(self.plan),True)
        self.store.widget("2",False)
        self.store.widget("7",True)
        self.assertNotIn("2",self.store.projects())

    def project(self):
        lib = self.p.lib
        with ZipFile(lib.inbox / "demo.zip","x") as z:
            z.writestr("index.html","local")
        return lib.install(lib.stage("demo.zip",name="Site <one>"))

    def test_widget(self):
        key = self.project()
        self.p.show("manage",key)
        render(self.s,True)
        self.press(next(name for name in self.p.actions if name.startswith("pin-project-")))
        self.s.tab("dashboard")
        self.assertIn("Site &lt;one&gt;",render(self.s,True))
        self.press("widget-logs-0")
        self.assertEqual(self.s.page,"logs")
        self.assertEqual(self.p.current,key)
        self.s.tab("dashboard")
        with patch.object(self.p.lib,"display_status",return_value=dict(pid=99999999,start="t:1",port=8100)):
            self.press("widget-stop-0")
            self.assertEqual(self.s.page,"service-stop")
            self.assertEqual(self.p.services.selected[0][2],(99999999,"t:1"))
            self.s.back()
            self.assertEqual(self.s.page,"dashboard")
        self.press("customize")
        self.assertIn("Site &lt;one&gt;",self.press("personal-widgets"))
        self.s.back()
        self.assertEqual(self.s.page,"widgets")

    def test_invalid_database(self):
        with self.store.db() as db:
            db.execute("INSERT INTO routines(body) VALUES ('broken')")
        self.s.tab("dashboard")
        self.assertIn("widgets unavailable",render(self.s,True))

    def test_fail_fast(self):
        commands = [["one"],["two"],["three"]]
        with patch("builtins.print"), patch("time.sleep") as sleep, patch("subprocess.run",side_effect=[Mock(returncode=n) for n in (0,1)]) as run:
            self.assertEqual(routine_exec.run(commands,10,3,5),1)
            self.assertEqual(run.call_count,2)
            sleep.assert_called_once_with(10)

    @unittest.skipUnless(os.name=="posix","Termux folders")
    def test_paths(self):
        link = self.root / "link"
        link.symlink_to(self.folder)
        with self.assertRaises(OSError):
            replace(self.plan,folder=str(link)).prepare(self.p.files.access)
        with self.assertRaises(ValueError):
            replace(self.plan,text="selroti-test-no-such-command").prepare(self.p.files.access)
        previous = self.plan.prepare(self.p.files.access)
        self.folder.rename(self.root / "changed")
        self.folder.mkdir()
        self.assertNotEqual(previous,self.plan.prepare(self.p.files.access))

    def launch(self,plan):
        self.ui.open()
        self.ui.edit(plan)
        self.press("review-routine")
        self.assertEqual(len(self.p.terminals.items),0)
        self.press("run-routine")
        return self.p.terminals.active

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST"),"Real Termux terminal")
    def test_repeat_pty(self):
        item = self.launch(replace(self.plan,text="pwd\nprintf '%s' 'a ; $(pwd)'",count=2,gap=5))
        self.assertTrue(item.closed.wait(12))
        data = item.snapshot()[1]
        self.assertEqual(data.count(str(self.folder).encode()),2)
        self.assertEqual(data.count(b"a ; $(pwd)"),2)
        self.assertIn(b"Completed",data)

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST"),"Real Termux terminal")
    def test_cancel_timer(self):
        item = self.launch(replace(self.plan,delay=10,text="touch surprise"))
        for _ in range(60):
            if b"Waiting" in item.snapshot()[1]:
                break
            time.sleep(.05)
        self.assertIn(b"Waiting",item.snapshot()[1])
        item.send(b"\x03")
        self.assertTrue(item.closed.wait(4))
        self.assertFalse((self.folder/"surprise").exists())

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST"),"Real project service")
    def test_live_widget(self):
        key = self.project()
        lib = self.p.lib
        self.store.widget(key,True)
        self.s.tab("dashboard")
        try:
            lib.launch(key,"strict",approved=True)
            html = render(self.s,True)
            self.assertIn("127.0.0.1:",html)
            self.press("widget-stop-0")
            self.press("confirm-stop")
            self.assertFalse(lib.status(key).get("pid"))
        finally:
            if lib.status(key).get("pid"):
                lib.stop(key)
