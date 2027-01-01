import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event,Timer
from unittest import TestCase,skipUnless
from unittest.mock import Mock,patch

from selrotiux import ai,full_access,progress,storage,work_help
from selrotiux.render import render
from selrotiux.session import Session


class Refinement(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)/"preferences.sqlite3"
        self.db = storage.open_store(self.path.parent)
        self.addCleanup(self.db.close)
        self.s = Session(self.db)
        self.s.update(mode="strict",sample="yes")
        self.p = self.s.projects
        self.a = self.p.ai
        self.a.init()
        self.a.choose("local")
        self.p.job = lambda message,task,done:done(task())
        self.p.window = Mock()

    def tap(self,name):
        render(self.s,False)
        self.s.apply(name)
        return render(self.s,False,frame=True).markup

    def test_model_list(self):
        with patch.object(ai.http.client,"HTTPConnection") as http:
            response = http.return_value.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = json.dumps({"data":[{"id":i} for i in
                ["abc","abc","a/b:c","<script>","nvapi-verylongprivate",None]]}).encode()
            page = self.tap("get-model")
            self.assertEqual(self.a.models,["a/b:c","abc"])
            self.assertNotIn("private",page)
            http.return_value.request.assert_called_once_with("GET","/v1/models",None,ai.auth(self.a.config,""))
        self.p.window.prompt.return_value = {"query":"ABC"}
        self.tap("search-model")
        self.tap("model-0")
        self.assertEqual(self.a.config.model,"abc")
        self.assertEqual(self.s.page,"ai-settings")
        self.p.window.prompt.return_value = {"model":"manual","server":self.a.config.url}
        self.tap("model")
        self.assertEqual(self.a.config.model,"manual")

    def test_model_auth_and_bad_catalog(self):
        with patch.object(ai.http.client,"HTTPSConnection") as http:
            response = http.return_value.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b'{"data":[]}'
            self.a.choose("anthropic")
            with self.assertRaises(ValueError):
                self.tap("get-model")
            http.assert_not_called()
            self.a.key = "sample"
            with self.assertRaisesRegex(ValueError,"manually"):
                self.tap("get-model")
            args = http.return_value.request.call_args.args
            self.assertEqual(args[1],"/v1/models")
            self.assertEqual(args[3]["x-api-key"],"sample")
            c = ai.Config("custom","","https://example.invalid/api/chat/completions")
            self.a.configure(c)
            self.assertFalse(self.a.ready())
            response.read.return_value = b'{"data":[{"id":"demo"}]}'
            self.tap("get-model")
            self.assertEqual(http.return_value.request.call_args.args[1],"/api/models")
            self.tap("model-0")
            self.assertTrue(self.a.ready())

    def test_folder_and_project_removal(self):
        self.s.tab("home")
        lib = self.p.lib
        folder = lib.organizer.folder("Demo")
        key = lib.install(lib.stage_file("demo.html",b"hello"))
        lib.organizer.assign(key,folder)
        self.assertIn("Delete Demo?",self.tap("delete-folder-"+str(folder)))
        self.tap("keep")
        self.assertEqual(self.s.page,"home")
        self.tap("delete-folder-"+str(folder))
        self.tap("remove-folder")
        self.assertFalse(lib.organizer.folders())
        self.assertIsNone(lib.get(key)["collection"])
        self.tap("actions-"+key)
        self.assertIn("Recovery",self.tap("delete-project"))
        self.tap("keep-project")
        self.tap("actions-"+key)
        self.tap("delete-project")
        with patch.object(lib,"status",return_value={"pid":123}):
            self.assertNotIn("archive",render(self.s,False,frame=True).markup)
        self.tap("archive")
        self.assertFalse(lib.items())
        self.assertTrue(lib.folder(key,lib.sources).is_dir())
        self.tap("rang-actions")
        self.tap("hide-rang")
        self.assertEqual(self.s.prefs.sample,"no")

    def test_help_context(self):
        with ThreadPoolExecutor(1) as pool,patch.object(ai,"request",return_value=("ok",1)) as request:
            h = work_help.WorkHelp(self.a,pool)
            status = progress.Status("demo")
            status.start -= 12
            def act(action):
                h.action(action,status.terminal(),"12s")
            act("open")
            act(h.nonce+"-"+base64.urlsafe_b64encode(b"Stuck?\0"+b"x"*1001).decode())
            request.assert_not_called()
            act(h.nonce+"-"+base64.urlsafe_b64encode("Stuck?\0Ubuntu\nError 25\npassword=SECRET".encode()).decode())
            h.future.result(3)
            h.poll()
            message = json.loads(request.call_args.args[2])["messages"][-1]["content"]
            self.assertIn("Ubuntu\nError 25",message)
            self.assertNotIn("SECRET",message)
            self.assertIn("Stuck?",message)

    def test_hold_required_per_task(self):
        self.s.page = "ai"
        w = self.p.window
        w.foreground = True
        w.prompt.return_value = {"content":"show the time"}
        self.tap("full-access")
        self.tap("level-limited")
        w.display.frame = frame = render(self.s,False,frame=True)
        self.assertIsNone(self.s.decode(self.s.prefix+"grant-task"))
        with patch.object(full_access,"run",return_value=("done",[("date","Exit 0")])) as run:
            self.a.arm("wrong")
            self.assertIsNone(self.a.hold)
            self.a.arm(frame.token)
            with self.assertRaises(ValueError):
                self.a.grant()
            self.a.arm(frame.token)
            w.foreground = False
            with self.assertRaises(ValueError):
                self.a.grant()
            run.assert_not_called()
            w.foreground = True
            self.a.arm(frame.token)
            with patch("time.monotonic",return_value=self.a.hold[4]+3.02):
                self.a.grant()
            with self.assertRaises(ValueError):
                self.a.grant()
            run.assert_called_once()
            self.assertIn("Full access ended",render(self.s,False,frame=True).markup)
            self.assertNotIn("show the time",str(list(self.db.iterdump())))

    def run_task(self,stop=None,level="limited",approval=None):
        return full_access.run(self.path,self.a.config,"","task",stop or Event(),level=level,approval=approval or Mock())

    def test_level_picker_and_unrestricted_hold(self):
        self.s.page = "ai"
        w = self.p.window
        w.foreground = True
        w.prompt.return_value = {"content":"check date"}
        self.tap("full-access")
        self.tap("level-normal")
        self.assertEqual(self.s.page,"ai")
        self.assertEqual(self.a.level,"normal")
        self.tap("full-access")
        page = self.tap("level-unrestricted")
        self.assertIn("Hold 5 seconds",page)
        self.assertIn("monthly request cap",page)
        w.display.frame = render(self.s,False,frame=True)
        with patch.object(full_access,"run",return_value=("done",[])) as run:
            self.a.arm(w.display.frame.token)
            with patch("time.monotonic",return_value=self.a.hold[4]+4.99):
                with self.assertRaises(ValueError):
                    self.a.grant()
            run.assert_not_called()
            self.a.arm(w.display.frame.token)
            with patch("time.monotonic",return_value=self.a.hold[4]+5.01):
                self.a.grant()
            self.assertEqual(run.call_args.kwargs,{"level":"unrestricted","approval":None})
            self.assertEqual(self.a.level,"normal")

    def test_unrestricted_rolls_context_without_command_or_budget_limit(self):
        self.db.execute("UPDATE ai_limits SET requests=0")
        self.db.commit()
        replies = [('{"command":"true"}',1)]*40+[('{"answer":"done"}',1)]
        gate = Mock()
        with patch.object(ai,"request",side_effect=replies) as request, \
                patch.object(full_access,"execute",return_value=(0,"x"*2000)) as execute:
            text,log = self.run_task(level="unrestricted",approval=gate)
            self.assertEqual(text,"done")
            self.assertEqual(log.total,40)
            self.assertEqual(len(log),32)
            self.assertEqual(execute.call_count,40)
            self.assertTrue(all(call.args[2] is None for call in execute.call_args_list))
            self.assertLessEqual(len(json.loads(request.call_args.args[2])["messages"]),18)
            gate.wait.assert_not_called()
            self.assertEqual(ai.usage(self.db,date.today().isoformat()[:7]),(0,41,41,0))
            with self.assertRaises(ValueError):
                ai.reserve(self.db)

    def test_limited_approval_fresh_each_command(self):
        gate,stop = full_access.Approval(),Event()
        def pending():
            for _ in range(200):
                pair = gate.snapshot()
                if pair:
                    return pair
                stop.wait(.01)
            self.fail("No approval to review")
        replies = [('{"command":"date"}',1),('{"command":"pwd"}',1)]
        with patch.object(ai,"request",side_effect=replies), \
                patch.object(full_access,"execute",return_value=(0,"ok")) as execute, ThreadPoolExecutor(1) as pool:
            try:
                task = pool.submit(self.run_task,stop,"limited",gate)
                first,command = pending()
                self.assertEqual(command,"date")
                execute.assert_not_called()
                self.assertFalse(gate.approve("wrong"))
                self.assertTrue(gate.approve(first))
                second,command = pending()
                self.assertEqual(command,"pwd")
                self.assertNotEqual(first,second)
                self.assertFalse(gate.approve(first))
                stop.set()
                self.assertIn("Stopped",task.result(2)[0])
                self.assertFalse(gate.approve(second))
                execute.assert_called_once_with("date",stop,300)
            finally:
                stop.set()

    def test_limited_requires_reviewable_text(self):
        with patch.object(ai,"request",return_value=('{"command":"echo password=secret"}',1)), \
                patch.object(full_access,"execute") as execute:
            self.assertIn("hidden",self.run_task()[0])
            execute.assert_not_called()
            with self.assertRaises(ValueError):
                full_access.run(self.path,self.a.config,"","test",Event(),level="limited",approval=None)

    def test_results_redacted_and_usage(self):
        with patch.object(ai,"request",side_effect=[('{"command":"date"}',1),('{"answer":"done"}',2)]) as ask, \
                patch.object(full_access,"execute",return_value=(0,"ok\npassword=SECRET")):
            reply,log = self.run_task()
            self.assertEqual(reply,"done")
            self.assertNotIn("SECRET",str(log)+str(ask.call_args))
            self.assertEqual(ai.usage(self.db,date.today().isoformat()[:7]),(100,2,3,0))

    def test_invalid_answer_and_stop(self):
        for text in ["echo test",'{"command":"true","answer":"ok"}','{"command":42}',"[]"]:
            with self.assertRaises(ValueError):
                full_access.decision(text)
        stop = Event()
        def respond(*args):
            stop.set()
            return '{"command":"true"}',0
        with patch.object(ai,"request",side_effect=respond),patch.object(full_access,"execute") as execute:
            self.assertIn("Stopped",self.run_task(stop)[0])
            execute.assert_not_called()

    def test_limit(self):
        with patch.object(ai,"request",return_value=('{"command":"true"}',0)), \
                patch.object(full_access,"execute",return_value=(0,"")) as execute:
            self.assertIn("Eight",self.run_task()[0])
            self.assertEqual(execute.call_count,8)

    def test_project_page_bound_and_shrink(self):
        self.s.tab("home")
        with self.p.lib.db() as db:
            db.executemany("INSERT INTO projects(id,name,plan,position) VALUES (?,?,?,?)",
                           [(f"{i:024x}",f"Test {i}",'{"kind":"Static"}',i) for i in range(25)])
        with patch.object(self.p.lib,"items",side_effect=AssertionError("read entire library")):
            self.assertIn("Test 24",self.tap("next-page"))
            with self.p.lib.db() as db:
                db.execute("UPDATE projects SET archived=1 WHERE position=24")
            self.assertIn("Test 0",render(self.s,False,frame=True).markup)
            self.assertEqual(self.p.launcher.offset,0)

    def test_stop_and_budget_are_enforced(self):
        self.db.execute("UPDATE ai_limits SET requests=1")
        self.db.commit()
        with patch.object(ai,"request",return_value=('{"command":"true"}',0)) as ask, \
                patch.object(full_access,"execute",return_value=(0,"")) as execute:
            self.assertIn("limit",self.run_task()[0])
            ask.assert_called_once()
            execute.assert_called_once()
        status = progress.Status("Full access")
        status.cancel = Event()
        self.assertIn("Stop AI",status.snapshot()[3])
        status.pause()
        self.assertTrue(status.cancel.is_set())

    @skipUnless(os.name=="posix","Termux shell")
    def test_shell_and_cancel(self):
        status = progress.Status("Full access")
        status.cancel = Event()
        self.assertEqual(full_access.execute("printf hello",status.cancel),(0,"hello"))
        timer = Timer(.2,status.pause)
        timer.start()
        try:
            with self.assertRaises(full_access.Stopped):
                full_access.execute("sleep 12",status.cancel)
        finally:
            timer.cancel()
