import base64
import json
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from selrotiux import ai, android, assisted, conflicts, storage
from selrotiux.render import render
from selrotiux.session import Session

RAW = """1 upgraded, 1 newly installed, 0 to remove and 22 not upgraded.
Inst libstdc++6 [16-1] (16-2 Ubuntu:26.04 [arm64])
Inst git (1:2.5 Ubuntu:26.04 [arm64])
Conf git (1:2.5 Ubuntu:26.04 [arm64])
Conf libstdc++6 (16-2 Ubuntu:26.04 [arm64])"""
POLICY = "git:\n  Installed: (none)\n  Candidate: 1:2.5"


class PassFour(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = storage.open_store(Path(tmp.name))
        self.addCleanup(db.close)
        self.s = Session(db)
        self.s.update(mode="standard")
        self.s.tab("dashboard")
        self.p = self.s.projects
        self.p.window = Mock(foreground=True)
        self.p.job = lambda text,task,done:done(task())
        self.model = self.p.ai
        self.model.init()
        self.model.choose("local")
        self.inst = self.model.installer
        self.enterContext(patch.object(assisted,"_available"))
        self.enterContext(patch.object(assisted.guest,"identity",return_value="verified"))
        self.enterContext(patch.object(assisted.distros,"cli",return_value="proot-distro"))
        self.t = assisted.target("git","private-name")
        self.run = self.enterContext(patch.object(assisted.host,"run"))
        self.provider = self.enterContext(patch.object(ai,"request",return_value=("upgrade",4)))
        self.execute = self.enterContext(patch.object(assisted,"_execute"))

    def inspect(self,raw=RAW):
        self.run.side_effect = [POLICY,raw]
        self.inst.open(key="git")
        self.inst.inspect(self.t)
        return render(self.s,False,frame=True).markup

    def test_consent_and_revalidation(self):
        html = self.inspect()
        for label in ("libstdc++6","16-1","16-2","Solve by AI","1 new package"):
            self.assertIn(label,html)
        self.assertNotIn("approve-setup",self.s.actions())
        self.provider.assert_not_called()
        self.run.side_effect = [POLICY,RAW,POLICY,RAW,"install ok installed 1:2.5","install ok installed 16-2"]
        old = self.p.actions["solve-ai"]
        self.s.apply("solve-ai")
        self.assertNotIn(b"private-name",self.provider.call_args.args[2])
        self.assertEqual(self.inst.report.state,"complete")
        self.execute.assert_called_once()
        with self.assertRaises(ValueError):
            old()

    def test_strict_requires_install_review(self):
        self.s.update(mode="strict")
        self.inspect()
        self.run.side_effect = [POLICY,RAW]
        self.s.apply("solve-ai")
        self.assertEqual(self.inst.report.state,"review")
        self.execute.assert_not_called()

    def test_reject_untrusted_replies(self):
        self.inspect()
        self.provider.return_value=("upgrade; run something",1)
        self.s.apply("solve-ai")
        self.assertEqual(self.inst.report.state,"issue")
        self.execute.assert_not_called()

    def test_requires_connected_provider(self):
        self.model.choose("nvidia")
        self.inspect()
        self.s.apply("solve-ai")
        self.assertEqual(self.s.page,"ai-settings")
        self.provider.assert_not_called()
        self.s.back()
        self.assertEqual(self.s.page,"ai-install")
        self.assertIn("Solve by AI",render(self.s,False,frame=True).markup)

    def test_no_host_upgrades_or_background_approval(self):
        self.run.side_effect = [POLICY,RAW]
        report = assisted.perform(self.p.lib,assisted.target("git"))
        self.assertEqual(report.problem,"conflict")
        self.assertIsNone(report.repair)
        self.inspect()
        self.p.window.foreground = False
        with self.assertRaises(ValueError):
            self.s.apply("solve-ai")
        self.provider.assert_not_called()
        self.execute.assert_not_called()

    def test_batch_and_partial_solution(self):
        self.t = assisted.target("git","private-name",("tree",))
        tree = "tree:\n  Installed: (none)\n  Candidate: 2.0"
        self.inspect(POLICY)
        self.assertIn("tree",self.run.call_args_list[0].args[0])
        simple = "0 upgraded, 1 newly installed, 0 to remove and 1 not upgraded.\nInst tree (2.0 Ubuntu)"
        error = ValueError("Unmet dependencies: Git")
        self.run.side_effect = [POLICY+"\n"+tree,error,POLICY,error,tree,simple,tree,simple]
        result = assisted.resolve(self.p.lib,assisted.Report(self.t,"issue",problem="conflict"),"isolate")
        self.assertEqual(result.target.keys,("tree",))
        self.assertEqual(result.state,"review")
        self.assertIn("Git",result.explanation)
        self.execute.assert_not_called()

    def test_reject_changed_plan(self):
        self.inspect()
        self.run.side_effect = [POLICY,RAW,POLICY,RAW.replace("16-2","16-3")]
        self.s.apply("solve-ai")
        self.assertEqual(self.inst.report.problem,"changed")
        self.execute.assert_not_called()

    def test_removals_and_malformed_plans(self):
        for line in ["Remv apt [1.0]","Purg perl","WARNING: downgrades","Inst other (0.2)","Conf git (0.3)"]:
            self.inspect(RAW+"\n"+line)
            self.assertIsNone(self.inst.report.repair)
        self.assertFalse(conflicts.reviewable(RAW,(),[("git","1:2.5")]))
        self.execute.assert_not_called()

    def test_unmet_dependency_evidence(self):
        msg = "Unmet dependencies:\n git : Depends: libcurl4 (>= 8.9) but 8.7 is installed\n" + "private\n"*200
        html = self.inspect(assisted.host.SimulationError(msg))
        self.assertIn("git requires libcurl4 &gt;= 8.9",html)
        self.assertIn("installed 8.7",html)
        self.assertNotIn("private\n",self.inst.report.summary())
        self.assertIsNone(self.inst.report.repair)

    def test_dismiss_and_drag(self):
        self.s.tab("files")
        self.assertIn('draggable="false"',render(self.s,False,frame=True).markup)
        self.s.apply("more")
        self.assertIn('role="dialog"',render(self.s,False,frame=True).markup)
        self.s.apply("f-back")
        self.assertEqual(self.p.files.state[0],"home")
        self.inst.open(key="git")
        self.assertIn('class="panel"',render(self.s,False,frame=True).markup)
        self.s.back()
        self.assertEqual(self.s.page,"ai-setup")

    def test_input_scope(self):
        win = object.__new__(android.Window)
        win.session,win.activity,win.view,win.conn,win.foreground=self.s,Mock(),Mock(),Mock(),True
        win.display = Mock(frame=Mock(token="current"))
        win.tg = Mock()
        def events():
            route = json.loads(win.view.evaluatejs.call_args.args[0].split("...",1)[1][:-1])[1]
            for url in ("invalid",route+"0-1-"+base64.urlsafe_b64encode(json.dumps(data).encode()).decode()):
                yield SimpleNamespace(type=win.tg.Event.webviewNavigation,value={"url":url})
        win.conn.events.side_effect = events
        data = {"name":"  नमस्ते ","distro":"ubuntu"}
        self.assertEqual(win.prompt("Name",[("name","File")],targets=("ubuntu",))["name"],"नमस्ते")
        data["distro"]="unknown"
        with self.assertRaises(ValueError):
            win.prompt("Name",[("name","File")],targets=("ubuntu",))
