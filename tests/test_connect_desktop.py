import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from selrotiux import storage
from selrotiux.connect import core, desktop, auth


class BrowserWindow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        home = patch.object(Path,"home",return_value=self.root)
        home.start()
        self.addCleanup(home.stop)
        db = storage.open_store(self.root)
        from selrotiux.session import Session
        Session(db).update(mode="strict")
        db.close()
        self.now = 0
        self.app = desktop.Desktop(lambda:self.now)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.app.close()
        if hasattr(self.app,"thread"):
            self.assertTrue(self.app.closed.wait(5))

    def poll(self):
        end = time.monotonic()+10
        while time.monotonic()<end:
            data = self.app.request(dict(ticket=self.app.ticket,op="poll"))
            if not data.get("working"):
                return data
            time.sleep(.02)
        self.fail("Window did not respond")

    def open(self,full_control=False):
        self.app.arm("phone")
        self.now = 5.3
        self.app.approve("phone",self.root,full_control)
        return self.poll()["frame"]

    def click(self,frame,link):
        self.assertIn('"'+frame["prefix"]+link+'"',frame["body"])
        self.app.request(dict(ticket=self.app.ticket,op="event",token=frame["token"],url=frame["prefix"]+link))
        return self.poll()

    def test_approval(self):
        self.assertRaises(ValueError,self.app.request,dict(ticket="wrong",op="poll"))
        self.assertTrue(self.poll()["waiting"])
        self.app.arm("a")
        self.now = 4.95
        self.assertRaises(ValueError,self.app.approve,"a",self.root)
        self.app.arm("a")
        self.now = 10
        self.assertRaises(ValueError,self.app.approve,"b",self.root)
        self.now = 31
        self.assertTrue(self.app.expired())
        self.assertRaises(ValueError,self.poll)

    def test_permissions(self):
        pair = auth.Pairing()
        t,m = pair.request(pair.code,"browser")
        pair.approve(m)
        pair.claim(t)
        for level in ("Full","Viewer","Workspace"):
            pair.level = level
            self.assertRaises(ValueError,core.perform,pair,"/request-app",{})
        pair.key = "aa"*32
        pair.level = "Full"
        pair.mode = "background"
        self.assertRaises(ValueError,core.perform,pair,"/request-app",{})
        pair.mode = "trusted"
        result = core.perform(pair,"/request-app",{})
        self.assertIn("ticket",result)
        self.assertIn("error",core.perform(pair,"/request-terminal",{}))
        self.assertFalse(core.allows(pair,"workspace"))
        old = pair.desktop
        pair.close()
        self.assertEqual(old.phase,"closed")
        self.assertFalse(old.ticket)

    def navigate(self, frame, key):
        url = frame["prefix"]+key
        self.assertIn('"'+url+'"',frame["tools"]+frame["body"])
        self.app.request(dict(ticket=self.app.ticket,op="event",token=frame["token"],url=url))
        return self.poll()

    def test_desktop_tools(self):
        frame = self.open()
        for tool,target in [
            ("home","home"),("files","files"),("services","services"),("analyzer","files"),
            ("bin","files"),("commands","commands"),("schedules","schedules"),
            ("git","desktop-projects"),("diagnostics","desktop-projects"),
            ("dependencies","desktop-projects"),("preview","desktop-projects"),
            ("ai","ai"),("ai-settings","ai-settings"),("ai-apps","ai-apps"),
            ("ai-memory","ai-memory"),("ai-tasks","ai-tasks"),("ai-setup","ai-setup"),
            ("settings","settings"),("dashboard","dashboard")]:
            with self.subTest(tool=tool):
                frame = self.navigate(frame,"desk-"+tool)["frame"]
                self.assertEqual(frame["page"],target)
                self.assertNotIn('role="alert"',frame["body"])
        frame = self.navigate(frame,"desk-ai-apps")["frame"]
        sample = self.navigate(frame,"sample-app")["frame"]
        self.assertEqual(sample["page"],"ai-mini")
        self.assertFalse(sample["tools"])

    def ask(self, level, full_control=False):
        from selrotiux import ai
        db = storage.open_store(self.root)
        ai.preferences(db)
        ai.save(db,ai.Config("local","test","http://127.0.0.1:11434/v1/chat/completions"))
        db.close()
        frame = self.open(full_control)
        for key in ("desk-ai","full-access"):
            frame = self.navigate(frame,key)["frame"]
        prompt = self.navigate(frame,"level-"+level)["prompt"]
        self.app.request(dict(ticket=self.app.ticket,op="input",id=prompt["id"],values={"content":"Print six"}))
        frame = self.poll()["frame"]
        self.assertEqual(frame["page"],"ai-access")
        self.assertFalse(frame["tools"])
        if full_control:
            self.assertNotIn("/ask-phone",frame["body"])
            self.assertIn("/run-ai-task",frame["body"])
            self.app.request(dict(ticket=self.app.ticket,op="event",token=frame["token"],url=frame["prefix"]+"run-ai-task"))
            return
        self.assertNotIn("/run-ai-task",frame["body"])
        self.app.request(dict(ticket=self.app.ticket,op="event",token=frame["token"],url=frame["prefix"]+"ask-phone"))
        return self.until_field("permission")

    def until_field(self,key):
        for _ in range(150):
            reply = self.app.request(dict(ticket=self.app.ticket,op="poll"))
            if reply.get(key):
                return reply
            time.sleep(.02)
        self.fail("No "+key)

    def test_full_control_limited_checks_exact_command_in_browser(self):
        from selrotiux import ai, full_access
        with patch.object(ai,"request",side_effect=[('{"command":"echo 6"}',4),('{"answer":"Done"}',2)]), patch.object(full_access,"execute",return_value=(0,"6")) as execute:
            self.ask("limited",True)
            pending = self.until_field("command")
            msg = dict(ticket=self.app.ticket,op="command",job=pending["jobId"],command=pending["command"])
            self.app.request(msg | {"job":"old"})
            self.app.request(msg | {"command":"old"})
            execute.assert_not_called()
            self.app.request(msg)
            self.assertIn("Done",self.poll()["frame"]["body"])
            execute.assert_called_once()

    def test_full_control_unrestricted_no_phone_prompt(self):
        from selrotiux import ai, full_access
        with patch.object(ai,"request",side_effect=[('{"command":"echo 6"}',4),('{"answer":"Done"}',2)]), patch.object(full_access,"execute",return_value=(0,"6")) as execute:
            self.ask("unrestricted",True)
            self.assertIn("Done",self.poll()["frame"]["body"])
            execute.assert_called_once()
            self.assertIsNone(self.app.permission)

    def test_phone_task_denial(self):
        with patch("selrotiux.full_access.run") as run:
            r = self.ask("unrestricted")
            self.assertEqual(r["seconds"],5)
            self.assertRaises(ValueError,self.app.request,dict(ticket=self.app.ticket,op="approve",request=r["permission"]))
            self.app.arm("phone")
            self.now += 4.95
            self.assertRaises(ValueError,self.app.decide_ai,r["permission"],"phone")
            self.app.request(dict(ticket=self.app.ticket,op="deny",request=r["permission"]))
            self.assertEqual(self.poll()["frame"]["page"],"ai-levels")
            run.assert_not_called()

    def test_one_phone_command(self):
        from selrotiux import ai, full_access
        with patch.object(ai,"request",side_effect=[('{"command":"echo 6"}',4),('{"answer":"Done"}',2)]), \
                patch.object(full_access,"execute",return_value=(0,"6")) as execute:
            r = self.ask("limited")
            self.assertEqual(r["seconds"],3)
            self.app.arm("phone")
            self.now += 3.1
            self.app.decide_ai(r["permission"],"phone")
            waiting = self.until_field("review")
            self.assertEqual(waiting["review"],"echo 6")
            self.assertIsNone(waiting["command"])
            self.assertRaises(ValueError,self.app.request,dict(ticket=self.app.ticket,op="command",job=waiting["jobId"],command="wrong"))
            state = self.app.phone_state()
            self.assertRaises(ValueError,self.app.phone_action,state["job"],"different")
            execute.assert_not_called()
            self.app.phone_action(state["job"],state["command"][0])
            self.assertIn("Done",self.poll()["frame"]["body"])
            execute.assert_called_once()
            self.assertFalse(self.app.phone_state())

    def test_dependencies_picker_filters_before_paging(self):
        from selrotiux.engine import Library
        import json
        lib = Library(self.root/"workspace")
        with lib.db() as db:
            for index in range(26):
                kind = "Static" if index < 24 else ("Python" if index == 24 else "Node.js")
                db.execute("INSERT INTO projects(id,name,plan) VALUES(?,?,?)",
                           (f"{index:024x}",kind+" sample",json.dumps({"kind":kind})))
        frame = self.navigate(self.open(),"desk-dependencies")["frame"]
        self.assertIn("Python sample",frame["body"])
        self.assertIn("Node.js sample",frame["body"])
        self.assertNotIn("Static sample",frame["body"])
        self.assertNotIn("more-next",frame["body"])

    def test_stop_before_command(self):
        from selrotiux import ai, full_access
        with patch.object(ai,"request",return_value=('{"command":"echo 6"}',4)), \
                patch.object(full_access,"execute") as execute:
            r = self.ask("limited")
            self.app.arm("phone")
            self.now += 3.2
            self.app.decide_ai(r["permission"],"phone")
            review = self.until_field("review")
            state = self.app.phone_state()
            self.app.request(dict(ticket=self.app.ticket,op="pause",job=review["jobId"]))
            self.assertIn("Stopped",self.poll()["frame"]["body"])
            self.assertRaises(ValueError,self.app.phone_action,state["job"],state["command"][0])
            execute.assert_not_called()

    def test_request_deadline(self):
        with patch("selrotiux.full_access.run") as run:
            self.ask("limited")
            for _ in range(5):
                self.now += 19
                self.app.request(dict(ticket=self.app.ticket,op="poll"))
            self.assertEqual(self.poll()["frame"]["page"],"ai-levels")
            self.assertIsNone(self.app.permission)
            run.assert_not_called()

    def test_phone_disconnect(self):
        with patch("selrotiux.full_access.run") as run:
            self.ask("limited")
            self.app.close()
            self.assertTrue(self.app.closed.wait(3))
            run.assert_not_called()

    def test_actual_session(self):
        frame = self.open()
        self.assertEqual(frame["page"],"dashboard")
        for action,page in [("nav-home","home"),("nav-files","files"),("nav-settings","settings")]:
            previous = frame
            frame = self.click(frame,action)["frame"]
            self.assertEqual(frame["page"],page)
            self.assertRaises(ValueError,self.app.request,dict(ticket=self.app.ticket,op="event",
                              token=previous["token"],url=previous["prefix"]+action))
        self.assertNotIn(frame["prefix"]+"connect",frame["body"])
        frame = self.click(frame,"dark")["frame"]
        self.assertTrue(frame["theme"].startswith("dark"))
        db = storage.open_store(self.root)
        self.assertEqual(storage.read(db).theme,"dark")
        db.close()
        self.now += 31
        self.assertRaises(ValueError,self.poll)

    def test_long_job_help_and_cancel(self):
        import threading
        from selrotiux import progress
        from selrotiux.launcher import Launcher
        started,finish = threading.Event(),threading.Event()
        def refresh(ui):
            progress.step("Reading local test data")
            started.set()
            finish.wait(8)
            return ui.monitor.sample(tuple(ui.dashboard_keys))
        def request(op="poll",**data):
            return self.app.request(dict(ticket=self.app.ticket,op=op,**data))
        def until(check):
            for _ in range(90):
                reply = request()
                if check(reply):
                    return reply
                time.sleep(.03)
            self.fail("Expected job state was never published")
        with patch.object(Launcher,"refresh",refresh), patch.object(progress,"REVEAL",0):
            frame = self.open()
            request("event",token=frame["token"],url=frame["prefix"]+"refresh")
            self.assertTrue(started.wait(3))
            try:
                data = request()
                self.assertIn("Reading local test data",str(data["log"]))
                request("help",job="stale",action="open")
                self.assertFalse(request()["help"])
                request("help",job=data["jobId"],action="open")
                state = until(lambda r:r.get("help"))["help"]
                self.assertIn("Reading local test data",state["snippet"])
                self.assertFalse(state["waiting"])
                finish.set()
                until(lambda r:r.get("log",{}).get("done"))
                request("help",job=data["jobId"],action="close")
                self.assertEqual(self.poll()["frame"]["page"],"dashboard")
            finally:
                finish.set()

    def test_zip_import(self):
        import io
        import zipfile
        import base64
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,"w") as archive:
            archive.writestr("index.html","<h1>Browser project</h1>")
        frame = self.click(self.open(),"nav-home")["frame"]
        frame = self.click(frame,"import")["frame"]
        current = self.click(frame,"picker")
        data = buf.getvalue()
        for value in (base64.b64encode(data[:25]).decode(),base64.b64encode(data[25:]).decode(),"done"):
            prompt = current["prompt"]
            self.app.request(dict(ticket=self.app.ticket,op="input",id=prompt["id"],values={"zip-chunk":value}))
            current = self.poll()
        self.assertEqual(current["frame"]["page"],"review",current["frame"]["body"][:300])
        self.assertEqual(list((self.root/"workspace"/"inbox").glob("*.zip"))[0].read_bytes(),data)

    def test_full_app_expiry_and_denial(self):
        self.open()
        for _ in range(90):
            self.now += 20
            if not self.app.expired():
                self.poll()
        self.assertTrue(self.app.expired())
        self.assertRaises(ValueError,self.poll)

    def test_reject_unrendered_action(self):
        frame = self.open()
        self.app.request(dict(ticket=self.app.ticket,op="event",token=frame["token"],url=frame["prefix"]+"connect"))
        data = self.poll()
        self.assertEqual(data["frame"]["page"],"dashboard")
        self.assertIn("Action unavailable",data["frame"]["body"])

    def test_interrupted_prompt(self):
        frame = self.open()
        frame = self.click(frame,"nav-home")["frame"]
        frame = self.click(frame,"import")["frame"]
        prompt = self.click(frame,"github")["prompt"]
        self.assertIn("url",dict(prompt["fields"]))
        self.assertRaises(ValueError,self.app.request,dict(ticket=self.app.ticket,op="input",id="stale"))
        self.app.close()
        self.assertTrue(self.app.closed.wait(3))
