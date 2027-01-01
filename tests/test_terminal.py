import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from selrotiux import storage
from selrotiux.session import Session
from selrotiux.render import render
from selrotiux.terminal import Pty, MAX_BACKLOG


class Console(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        db = storage.open_store(self.root/".app")
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="strict")
        self.s.tab("dashboard")
        self.p = self.s.projects
        self.hub = self.p.terminals
        self.addCleanup(self.hub.shutdown)

    def test_pages(self):
        render(self.s,False)
        self.s.apply("terminals")
        self.assertIn("New session",render(self.s,True))
        self.s.apply("new-shell")
        self.assertIn("Open terminal",render(self.s,True))
        self.s.back()
        self.s.back()
        self.assertEqual(self.s.page,"dashboard")

    def test_channel(self):
        item = Mock(title="</script>",key=None)
        item.snapshot.return_value = (10,b"<script>bad</script>")
        self.hub.display(item)
        html = render(self.s,False)
        self.assertNotIn("<script>bad</script>",html)
        self.assertIsNone(self.s.decode(self.s.prefix+"pty-key-YQ=="))
        self.hub.message("key-YQ==")
        item.send.assert_not_called()
        self.hub.message("ready")
        self.hub.message("key-YQ==")
        item.send.assert_called_once_with(b"a")
        with self.assertRaises(ValueError):
            self.hub.message("key-!!!!")

    def test_exit_warning(self):
        item = Mock(key=None)
        item.closed.is_set.return_value = False
        self.hub.items.append(item)
        self.s.tab("home")
        self.s.back()
        self.assertEqual(self.s.page,"dashboard")
        self.s.back()
        self.assertEqual(self.s.page,"exit-terminals")
        render(self.s,False)
        self.s.apply("keep-terminals")
        self.assertEqual(self.s.page,"sessions")
        self.s.back()
        item.closed.is_set.return_value = True
        self.s.back()
        self.assertEqual(self.s.page,"exit")

    def wait_for(self,item,marker):
        for _ in range(150):
            if marker in item.snapshot()[1]:
                return
            time.sleep(.04)
        self.fail(repr(item.snapshot()[1][-500:]))

    @unittest.skipUnless(os.name=="posix","PTY")
    def test_shell(self):
        item = Pty("demo")
        self.addCleanup(item.close)
        item.shell(self.root)
        item.resize(49,22)
        item.send(b"stty size\r")
        self.wait_for(item,b"22 49")
        item.send(b"sleep 10\r")
        time.sleep(.25)
        item.send(b"\x03")
        time.sleep(.12)
        item.send(b"echo $((7*8))\r")
        self.wait_for(item,b"56")
        item.send(b"exit\r")
        self.assertTrue(item.closed.wait(3))

    def project(self,name,content,marker):
        lib = self.p.lib
        c = lib.stage_file(name,content)
        key = lib.install(c,approved=True)
        self.p.job = lambda msg,task,done: done(task())
        self.p.run(key,interactive=True)
        self.assertEqual(self.s.page,"authorize")
        render(self.s,False)
        self.s.apply("allow")
        item = self.hub.active
        self.wait_for(item,marker)
        self.assertTrue(lib.status(key).get("pid"))
        self.assertIs(self.hub.find(key),item)
        self.s.back()
        self.assertEqual(self.s.page,"sessions")
        self.hub.display(item)
        item.send(b"Android\r")
        self.wait_for(item,b"Hello Android")
        self.assertTrue(item.closed.wait(3))
        item.proc.wait(timeout=5)
        self.assertEqual(lib.status(key).get("exit"),0)
        self.assertNotIn("Hello Android",lib.logs(key))
        self.assertLessEqual(len(item.snapshot()[1]),MAX_BACKLOG)

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST")=="1","Device")
    def test_python(self):
        self.project("demo.py",b"import sys; assert sys.stdin.isatty(); print('Hello',input('Name? '))",b"Name?")

    @unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST")=="1","Device")
    def test_node(self):
        self.project("demo.js",b"""const rl=require('readline').createInterface({input:process.stdin,output:process.stdout});
rl.question('Name? ',x=>{console.log('Hello '+x);rl.close()})""",b"Name?")
