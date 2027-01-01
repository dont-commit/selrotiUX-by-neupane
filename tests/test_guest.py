"""Linux destination review and delayed progress."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch
from urllib.parse import unquote
import os
import unittest
from zipfile import ZipFile

from selrotiux import android,guest,distros,storage,transfer
from selrotiux.render import render
from selrotiux.session import Session


class Guest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.fs=self.root/"containers/ubuntu/rootfs"
        (self.fs/"usr/bin").mkdir(parents=True)
        (self.fs/"usr/bin/apt-get").touch()
        for mock in (patch.object(distros,"root",return_value=self.root/"containers"),
                     patch.object(distros,"cli",return_value="/bin/proot-distro")):
            mock.start()
            self.addCleanup(mock.stop)
        db=storage.open_store(self.root/"profile")
        self.addCleanup(db.close)
        self.s=Session(db)
        self.s.update(mode="strict")
        self.p=self.s.projects
        self.p.window=Mock()
        self.lib=self.p.lib
        self.p.job=lambda message,fn,success:success(fn())
        with ZipFile(self.lib.inbox/"test.zip","w") as z:
            z.writestr("main.py","print(42)")
            z.writestr("requirements.txt","")
        self.c=self.lib.stage("test.zip")

    def test_picker(self):
        with patch.object(guest,"choices",return_value=["ubuntu"]):
            self.p.window.prompt.return_value=dict(distro="ubuntu",entry="",port="",name="")
            self.p.inspect("test.zip",True)
            self.assertIn("Install in",render(self.s,True))
            self.assertIn("python3-venv",render(self.s,False))
            self.s.apply("setup-runtime")
            self.assertIn("Approve packages",render(self.s,True))
            self.s.apply("target-0")
            self.assertFalse(self.p.candidate.plan.distro)
            self.assertFalse(self.p.candidate.setup)
            self.assertNotIn("setup-runtime",render(self.s,True))
            self.s.apply("target-1")
            self.assertFalse(self.p.candidate.setup)
            self.s.back()
            self.assertFalse((self.fs/"opt").exists())

    def test_linux_python(self):
        plan=self.lib.target(self.c,"ubuntu").plan
        self.assertEqual(plan.install[0][0],"python3")
        self.assertEqual(plan.command[0],f"/opt/selrotiux/{self.c.key}/venv/bin/python")
        args=guest.wrap(plan,self.c.key,[*plan.command,"a;b","$HOME"],8765)
        self.assertIn("PORT=8765",args)
        self.assertIn("--isolated",args)
        self.assertEqual(args[-2:],["a;b","$HOME"])
        self.assertIn("ubuntu",args)
        self.assertFalse(self.c.setup)
        with self.assertRaises(PermissionError):
            self.lib.install(self.c)

    def test_guest_node_without_host_node(self):
        with ZipFile(self.lib.inbox/"node.zip","w") as z:
            z.writestr("package.json",'{"scripts":{"dev":"vite"},"dependencies":{"vite":"*"}}')
        with patch("selrotiux.imports.shutil.which",return_value=None):
            c=self.lib.stage("node.zip")
            self.assertFalse(c.plan.command)
            self.lib.target(c,"ubuntu")
            self.assertIn("--ignore-scripts",c.plan.install[0])
            self.assertEqual(c.plan.command[0],"npm")
            self.assertIn("npm",guest.setup(c.plan)[1])

    def test_change_after_review(self):
        self.lib.target(self.c,"ubuntu")
        (self.fs.parent).rename(self.root/"old")
        self.fs.mkdir(parents=True)
        with self.assertRaises(ValueError):
            self.lib.install(self.c,True)
        self.assertFalse((self.fs/"opt").exists())

    def test_setup_is_fixed(self):
        self.lib.target(self.c,"ubuntu")
        self.c.setup=(["other"],)
        with self.assertRaises(ValueError):
            self.lib.install(self.c,True)
        self.assertFalse((self.fs/"opt").exists())

    def test_static_project(self):
        c=self.lib.target(self.lib.stage_file("site.html",b"<p>OK</p>"),"ubuntu")
        key=self.lib.install(c,approved=True)
        self.assertTrue(self.lib.needs_approval(key,"standard"))
        root=self.lib.source_root(key)
        self.assertEqual(root,self.fs/"opt/selrotiux"/key/"app")
        self.assertTrue((root.parent/"web/live.js").exists())
        self.assertEqual(self.lib.get(key)["plan"].distro,"ubuntu")
        self.s.tab("home")
        self.assertIn("ubuntu",render(self.s,True))
        self.assertTrue(transfer.export(self.lib,key).is_file())
        self.fs.rename(self.fs.parent/"old")
        with self.assertRaises((ValueError,OSError)):
            self.lib.source_root(key)

    @unittest.skipUnless(os.name=="posix","Unix links")
    def test_linked_opt_blocked(self):
        self.lib.target(self.c,"ubuntu")
        (self.fs/"opt").symlink_to(self.root)
        with self.assertRaises((ValueError,OSError)):
            self.lib.install(self.c,True)
        self.assertFalse((self.root/"selrotiux").exists())

    def test_reject_invalid_names(self):
        for name in ("../ubuntu","-ubuntu","missing"):
            with self.assertRaises(ValueError):
                self.lib.target(self.c,name)

    def window(self):
        tg=Mock()
        tg.Activity.return_value.getconfiguration.return_value={"dark_mode":False}
        self.s.tab("home")
        w=android.Window(tg,Mock(),self.s)
        self.addCleanup(w.pool.shutdown)
        return w

    def test_quick_job_skips_busy_document(self):
        w=self.window()
        w.view.setdata.reset_mock()
        w.submit(lambda:42,lambda x:None)
        w.paint()
        w.view.setdata.assert_not_called()
        w.complete()
        self.assertEqual(w.view.setdata.call_count,1)
        self.assertNotIn("page-busy",unquote(w.view.setdata.call_args.args[0]))

    def test_slow_job_single_paint(self):
        w=self.window()
        w.view.setdata.reset_mock()
        self.s.update(motion="reduced")
        self.p.message="Launch <demo>…"
        w.submit(lambda:42,lambda x:None)
        w.busy_due=0
        w.paint()
        w.paint()
        html=unquote(w.view.setdata.call_args.args[0])
        self.assertEqual(w.view.setdata.call_count,1)
        self.assertIn('charset="utf-8"',html)
        self.assertIn("Launch &lt;demo&gt;…",html)
        self.assertIn("regular reduced",html)
        self.assertLess(len(html),3000)
        self.assertNotIn("<script",html)
        w.complete()
        self.assertEqual(w.view.setdata.call_count,2)
