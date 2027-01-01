"""Automation, job visibility, opt-in memory and declarative mini-app coverage."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock,MagicMock
import json
import os
import sys
import unittest

from selrotiux import ai, ai_library, assisted, mini, progress, storage
from selrotiux.session import Session
from selrotiux.render import render

TREE = "tree:\n Installed: (none)\n Candidate: 1"
JQ = "jq:\n Installed: (none)\n Candidate: 2"
BOTH = ("0 upgraded, 2 newly installed, 0 to remove and 0 not upgraded.\n"
        "Inst tree (1 main [arm64])\nInst jq (2 main [arm64])\nConf tree (1 main)\nConf jq (2 main)")


class TaskTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = storage.open_store(Path(folder.name))
        self.addCleanup(self.db.close)
        self.request = self.enterContext(patch.object(ai,"request",return_value=("tree,jq",10)))
        self.run = self.enterContext(patch.object(assisted.host,"run"))
        self.enterContext(patch.object(assisted.guest,"choices",return_value=[]))
        self.reopen()
        for k in ("connection","providers","provider-local","return"):
            self.tap(k)

    def reopen(self):
        self.s = Session(self.db)
        self.s.update(mode="strict")
        self.s.javascript = False
        self.s.tab("dashboard")
        self.p = self.s.projects
        self.ui = self.p.ai
        self.store = self.ui.library.store
        self.p.window = Mock(foreground=True)
        self.p.job = lambda msg,fn,done: done(fn())
        self.tap("ai")

    def tap(self,key):
        render(self.s,False)
        self.s.apply(key)
        return render(self.s,True)

    def ask(self,question):
        self.p.window.prompt.return_value = {"content":question}

    def plan(self):
        self.tap("tasks")
        self.ask("Set up folder and JSON tools")
        self.tap("plan")
        self.tap("send")

    def test_combined_plan(self):
        self.plan()
        self.assertEqual(self.ui.library.keys,("tree","jq"))
        self.run.assert_not_called()
        self.tap("destination")
        self.run.side_effect = [TREE,JQ,BOTH,TREE,JQ,BOTH,"ok","install ok installed 1","install ok installed 2"]
        html = self.tap("where-0")
        self.assertIn("tree=1 jq=2",html)
        self.assertEqual(self.run.call_count,3)
        self.assertIn("Installation verified",self.tap("approve-setup"))
        self.assertEqual(self.run.call_count,9)
        self.assertEqual(self.store.get("task",1)[1]["state"],"complete")
        self.request.assert_called_once()

    def test_invalid_plan(self):
        self.request.return_value = ("python,git; x",10)
        self.plan()
        self.assertFalse(self.ui.library.keys)
        self.assertNotIn("destination",self.s.actions())
        self.run.assert_not_called()
        for seq in (["git","git"],[],list(assisted.TOOLS),["python3 -c 0"]):
            with self.assertRaises(ValueError):
                ai_library.validate(seq)

    def test_interruption_and_partial_completion(self):
        t = assisted.target("tree",extra=("jq",))
        self.ui.library.checkpoint(t,"applying")
        self.reopen()
        self.assertIn("Interrupted",self.tap("tasks"))
        self.tap("task-1")
        self.run.assert_not_called()
        self.assertNotIn("approve-setup",self.s.actions())
        self.run.side_effect = [TREE.replace("(none)","1"),"install ok installed 1",JQ,
                                "0 upgraded, 1 newly installed, 0 to remove\nInst jq (2 main)"]
        html = self.tap("resume")
        self.assertIn("jq=2",html)
        self.assertNotIn("tree=1",html)
        self.assertIn("approve-setup",self.s.actions())
        self.assertIn("-s",self.run.call_args.args[0])
        self.assertEqual(len(self.store.rows("task")),1)

    def test_container_replaced(self):
        self.ui.library.checkpoint(assisted.Target("tree","ubuntu","first"),"checking")
        self.reopen()
        self.tap("tasks")
        self.tap("task-1")
        with patch.object(assisted.guest,"identity",return_value="second"),self.assertRaises(ValueError):
            self.tap("resume")
        self.run.assert_not_called()

    def test_pause(self):
        state = progress.Status("Checking tools")
        def stop(*args,**kwargs):
            state.pause()
            return TREE
        self.run.side_effect = stop
        result = state.run(lambda: assisted.perform(self.p.lib,assisted.target("tree",extra=("jq",))))
        self.assertEqual(result.problem,"paused")
        self.run.assert_called_once()
        self.assertIsNone(progress.current.get())

    def test_recipes(self):
        self.plan()
        self.p.window.prompt.return_value = {"name":"My toolkit"}
        self.tap("save-recipe")
        self.reopen()
        self.tap("tasks")
        self.tap("recipe-1")
        self.tap("reuse")
        self.assertEqual(self.ui.library.keys,("tree","jq"))
        self.assertIn('data-focus="pick-jq"',self.tap("pick-jq"))
        self.assertEqual(self.ui.library.keys,("tree",))
        self.assertEqual(self.store.get("recipe",1)[1],["tree","jq"])
        self.run.assert_not_called()

    def test_memory_explicit(self):
        self.tap("memories")
        self.ask("Prefer concise responses")
        self.tap("add-note")
        self.reopen()
        self.ask("Hello")
        self.tap("write")
        self.assertNotIn("concise",str(self.ui.messages()))
        self.tap("attach-memory")
        self.assertIn("concise",self.tap("note-1"))
        self.tap("detach-memory")
        self.assertNotIn("concise",str(self.ui.messages()))
        self.tap("attach-memory")
        self.tap("note-1")
        self.tap("send")
        self.assertIn(b"concise",self.request.call_args.args[2])
        self.assertNotIn("concise",str(self.ui.history))
        self.tap("memories")
        self.tap("note-1")
        self.tap("delete-item")
        self.assertEqual(self.store.rows("note"),[])

    def test_secret_rejected(self):
        self.ui.key = "SECRET-PLACEHOLDER"
        self.tap("memories")
        for text in ("My key SECRET-PLACEHOLDER","password=hello","nvapi-"+"X"*30):
            self.ask(text)
            with self.assertRaises(ValueError):
                self.tap("add-note")
        self.assertFalse(self.store.rows("note"))

    def test_memory_returns_to_settings(self):
        self.tap("connection")
        self.tap("memories")
        self.tap("return")
        self.assertEqual(self.s.page,"ai-settings")

    def test_corrupt_mini_app(self):
        self.store.save("app","Bad",{"spec":mini.EXAMPLE,"values":["<html>",[],[]]})
        self.tap("apps")
        with self.assertRaises(ValueError):
            self.tap("app-1")
        self.assertEqual(self.s.page,"ai-record")
        self.tap("delete-item")
        self.assertFalse(self.store.rows("app"))

    def test_saved_capacity_reclaims_only_complete_tasks(self):
        t = assisted.target("tree")
        for i in range(30):
            self.ui.installer.task_id = None
            self.ui.library.checkpoint(t,"review" if i!=1 else "complete")
        self.ui.installer.task_id = None
        self.ui.library.checkpoint(t,"checking")
        self.assertEqual(len(self.store.rows("task")),30)
        self.assertEqual(self.store.get("task",1)[1]["state"],"review")
        with self.assertRaises(ValueError):
            self.store.get("task",2)
        self.ui.installer.task_id = None
        with self.assertRaises(ValueError):
            self.ui.library.checkpoint(t,"checking")

    def test_generated_app_offline(self):
        self.request.return_value = (json.dumps(mini.EXAMPLE),18)
        self.tap("apps")
        self.ask("Build a study tool")
        self.tap("generate")
        self.assertIn("Study break",self.tap("send"))
        self.assertFalse(self.store.rows("app"))
        self.assertIn('data-focus="mini-0-1"',self.tap("mini-0-1"))
        self.assertIn('data-focus="mini-1-0"',self.tap("mini-1-0"))
        self.tap("keep")
        self.p.window.prompt.return_value = {"value":"40"}
        self.assertIn('data-focus="mini-2-1"',self.tap("mini-2-1"))
        self.reopen()
        self.tap("apps")
        self.tap("app-1")
        self.assertEqual(self.ui.apps.values,[1,[True,False,False],[0,40,0]])
        self.tap("reset-app")
        self.assertEqual(self.ui.apps.values,mini.initial(mini.EXAMPLE))
        self.tap("remove-app")
        self.tap("delete-item")
        self.assertFalse(self.store.rows("app"))
        self.request.assert_called_once()
        self.run.assert_not_called()

    def test_conversion_and_cards(self):
        self.ui.apps.preview({"title":"Travel","blocks":[{"type":"convert","label":"C to F","factor":1.8,"offset":32},
                              {"type":"cards","label":"Quiz","items":["One","Two"],"answers":["1","2"]}]})
        self.p.window.prompt.return_value = {"value":"20"}
        self.assertIn("<strong>68</strong>",self.tap("mini-0-0"))
        self.assertIn("Answer",self.tap("mini-1-0"))
        self.assertIn("Two",self.tap("mini-1-1"))
        self.p.window.prompt.return_value = {"value":"NaN"}
        with self.assertRaises(ValueError):
            self.tap("mini-0-0")

    def test_reject_unsafe_data(self):
        for item in ({"type":"html","label":"x"},{"type":"counter","label":"<svg>","goal":8,"step":1},
                     {"type":"counter","label":"x","goal":8,"step":1,"command":"run"},
                     {"type":"chart","label":"a","items":["one"],"values":[float("inf")]},
                     {"type":"checklist","label":"x","items":["hello"]*100}):
            with self.assertRaises(ValueError):
                mini.parse(json.dumps({"title":"Test","blocks":[item]}))
        self.assertFalse(self.store.rows("app"))

    def test_progress(self):
        self.p.message = "Checking files"
        self.p.progress = state = progress.Status(self.p.message)
        self.s.page = "busy"
        state.run(lambda:progress.step("Checking <input>"))
        html = render(self.s,True)
        self.assertIn("Checking &lt;input&gt;",html)
        self.assertIn("elapsed",html)
        self.assertNotIn("<script",html)
        self.assertTrue("file access" in html)

    @unittest.skipUnless(os.name=="posix","POSIX pipes")
    def test_apt_status_keeps_private_output_off_screen(self):
        status = progress.Status("Packages")
        code = "print('Get:1 SECRET');print('Setting up SECRET')"
        result = status.run(lambda:progress.packages([sys.executable,"-c",code],dict(os.environ),10))
        self.assertIn("SECRET",result)
        self.assertIn("Configuring packages",status.snapshot()[0])
        self.assertNotIn("SECRET",str(status.snapshot()))
