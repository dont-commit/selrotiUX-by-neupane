import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock, MagicMock

from selrotiux import ai, assisted as setup, storage
from selrotiux.session import Session
from selrotiux.render import render

POLICY = "tree:\n  Installed: (none)\n  Candidate: 2.2.1"
PLAN = """0 upgraded, 1 newly installed, 0 to remove and 3 not upgraded.
Inst tree (2.2.1 Main:stable [arm64])
Conf tree (2.2.1 Main:stable [arm64])"""
VERIFIED = "install ok installed 2.2.1"


class Transactions(unittest.TestCase):
    def setUp(self):
        self.lib = MagicMock()
        self.lib.items.return_value = []
        self.t = setup.target("tree")
        self.run = self.enterContext(patch.object(setup.host,"run"))

    def check(self,**kw):
        return setup.perform(self.lib,self.t,**kw)

    def test_only_named_tools(self):
        for key in ("apt","tree --help","tree\npython","tree; date","../tree"):
            with self.assertRaises(ValueError):
                setup.target(key)
        for key,tool in setup.TOOLS.items():
            self.assertRegex(tool.termux,setup.host.APT_NAME)
            self.assertRegex(tool.linux,setup.host.APT_NAME)
        self.run.assert_not_called()

    def test_install_and_verify(self):
        self.run.side_effect = [POLICY,PLAN,POLICY,PLAN,"ok",VERIFIED]
        review = self.check()
        self.assertEqual(review.state,"review")
        self.assertEqual(self.run.call_count,2)
        self.assertIn("-s",self.run.call_args.args[0])
        result = self.check(approved=review)
        self.assertEqual(result.state,"complete")
        args = self.run.call_args_list[4].args[0]
        self.assertEqual(args,review.transaction.command)
        self.assertIn("--no-remove",args)
        self.assertIn("tree=2.2.1",args)
        self.lib.audit.assert_called_once()
        self.assertEqual(self.run.call_args.args[0][0],"dpkg-query")

    def test_verify_mismatch(self):
        self.run.side_effect = [POLICY,PLAN,POLICY,PLAN,"ok","install ok unpacked 2.2.1"]
        self.assertEqual(self.check(approved=self.check()).problem,"verify")

    def test_already_present(self):
        self.run.side_effect = [POLICY.replace("(none)","2.2.1"),VERIFIED]
        result = self.check()
        self.assertEqual(result.state,"installed")
        self.assertIsNone(result.transaction)

    def test_expired_changed_and_conflict(self):
        self.run.side_effect = [POLICY,PLAN,POLICY,PLAN.replace("Main","Other")]
        review = self.check()
        self.assertEqual(self.check(approved=replace(review,deadline=0)).problem,"changed")
        self.assertEqual(self.check(approved=review).problem,"changed")
        for extra in ("Remv apt","Purg other","Inst broken [0.2] (1.0)","Conf other (1.2)"):
            self.run.side_effect = [POLICY,PLAN+"\n"+extra]
            self.assertEqual(self.check().problem,"conflict")
        self.lib.audit.assert_not_called()

    def test_no_install_after_refresh(self):
        self.run.side_effect = ["","ok",POLICY,PLAN]
        self.assertEqual(self.check().problem,"lists")
        refresh = self.check(refresh=True)
        self.assertEqual(refresh.state,"refresh")
        review = self.check(approved=refresh)
        self.assertEqual(review.state,"review")
        self.assertEqual(self.run.call_count,4)
        self.assertEqual(self.run.call_args_list[1].args[0][-1],"update")
        self.assertIn("-s",self.run.call_args.args[0])

    def test_diagnosis_private(self):
        for error,expected in (("No space left","space"),("Temporary failure resolving","network"),
                               ("signature failure","trust"),("Could not get lock","locked"),
                               ("dpkg was interrupted","interrupted"),("unmet dependencies","conflict")):
            self.run.side_effect = ValueError(error+" PRIVATE")
            issue = self.check()
            self.assertEqual(issue.problem,expected)
            self.assertNotIn("PRIVATE",issue.summary())

    def test_target_bound(self):
        self.enterContext(patch.object(setup.distros,"cli",return_value="/bin/proot-distro"))
        identity = self.enterContext(patch.object(setup.guest,"identity",return_value="one"))
        target = setup.target("python","PRIVATE")
        self.assertEqual(target.package,"python3")
        cmd = target.command(("apt-get","-s","install","python3"))
        self.assertIn("--isolated",cmd)
        self.assertEqual(cmd[-6:],("PRIVATE","--","/usr/bin/apt-get","-s","install","python3"))
        identity.return_value = "two"
        result = setup.perform(self.lib,target)
        self.assertEqual(result.problem,"changed")
        self.assertNotIn("PRIVATE",result.summary())
        self.run.assert_not_called()

    def test_running_project(self):
        self.lib.items.return_value = [{"id":"active"}]
        self.lib.status.return_value = {"pid":123}
        self.assertEqual(self.check().problem,"busy")
        self.run.assert_not_called()

    def test_lookup_is_temporary_and_scoped(self):
        self.enterContext(patch.object(setup.distros,"cli",return_value="/bin/proot-distro"))
        self.enterContext(patch.object(setup.guest,"identity",return_value="one"))
        resolve = self.enterContext(patch.object(setup.socket,"gethostbyname",return_value="192.0.2.1"))
        t = replace(setup.target("tree","ubuntu"),android_lookup=True)
        cmd = t.command(("apt-get","update"))
        self.assertNotIn("--bind",t.command(("apt-cache","policy","tree")))
        self.assertNotIn("--bind",t.command(("apt-get","-s","install","tree")))
        resolve.assert_not_called()
        def verify(argv,timeout):
            path = argv[argv.index("--bind")+1].removesuffix(":/etc/hosts")
            self.assertIn("archive.ubuntu.com",Path(path).read_text())
            self.bound = Path(path)
        self.run.side_effect = verify
        setup._execute(self.lib,t,cmd)
        self.assertFalse(self.bound.exists())
        self.assertEqual(resolve.call_count,len(setup.MIRRORS))


class SetupUi(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = storage.open_store(Path(folder.name))
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="standard")
        self.s.tab("dashboard")
        self.s.javascript = False
        self.p = self.s.projects
        self.p.job = lambda msg,task,done:done(task())
        self.p.window = Mock(foreground=True)
        self.p.window.prompt.return_value = {"content":"I need tree"}
        self.api = self.enterContext(patch.object(ai,"request",return_value=("tree",5)))
        self.run = self.enterContext(patch.object(setup.host,"run"))
        self.enterContext(patch.object(setup.guest,"choices",return_value=[]))
        for name in ("ai","connection","providers","provider-local","return","guided-setup"):
            self.tap(name)

    def tap(self,key):
        render(self.s,False)
        self.s.apply(key)
        return render(self.s,True)

    def test_permission(self):
        self.run.side_effect = [POLICY,PLAN,POLICY,PLAN,POLICY,PLAN,"ok",VERIFIED]
        self.tap("find-tool")
        self.api.assert_not_called()
        self.assertIn("Where to install",self.tap("send"))
        self.assertIn(setup.INSTRUCTIONS,json.loads(self.api.call_args.args[2])["messages"][0]["content"])
        self.run.assert_not_called()
        self.assertIn("tree=2.2.1",self.tap("where-0"))
        old = self.p.actions["approve-setup"]
        self.tap("cancel-setup")
        self.tap("where-0")
        with self.assertRaises(ValueError):
            old()
        self.p.window.foreground = False
        with self.assertRaises(ValueError):
            self.tap("approve-setup")
        self.p.window.foreground = True
        callback = self.p.actions["approve-setup"]
        self.assertIn("Installation verified",self.tap("approve-setup"))
        with self.assertRaises(ValueError):
            callback()
        self.api.assert_called_once()

    def test_local_help(self):
        self.run.side_effect = ValueError("Could not get lock PRIVATE")
        self.tap("tool-tree")
        self.assertIn("Package manager busy",self.tap("where-0"))
        self.assertNotIn("PRIVATE",self.tap("setup-help"))
        self.api.assert_not_called()
        self.assertNotIn("approve-setup",self.s.actions())
        self.tap("send")
        self.assertNotIn(b"PRIVATE",self.api.call_args.args[2])
        self.assertEqual(self.s.page,"ai")
        self.assertIn("Package manager busy",self.tap("resume-setup"))

    def test_reject_model_commands(self):
        self.api.return_value = ("tree && printf 1",4)
        self.tap("find-tool")
        self.assertIn("No supported match",self.tap("send"))
        self.assertNotIn("where-0",self.s.actions())
        self.run.assert_not_called()

    def test_import_kept(self):
        candidate = self.p.lib.stage_file("test.py",b"print(1)")
        self.p.review(candidate)
        self.tap("guided-setup")
        self.tap("tool-tree")
        self.s.back()
        self.s.back()
        self.assertEqual(self.s.page,"review")
        self.assertIs(self.p.candidate,candidate)
        self.p.back()
