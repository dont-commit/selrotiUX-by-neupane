"""Exercise chat with local fixtures only. No API keys or provider accounts required."""
from datetime import date
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from selrotiux import ai, ai_context, android, doctor, storage, runner
from selrotiux.render import render
from selrotiux.session import Session


class Transport(unittest.TestCase):
    def test_profiles(self):
        for name,spec in ai.PROVIDERS.items():
            url = spec.url or "https://demo.invalid/v1/chat/completions"
            c = ai.Config(name,spec.model or "demo",url)
            headers,raw = ai.payload(c,"dummy-key",[("user","नमस्ते")],False)
            self.assertNotIn(b"dummy-key",raw)
            obj = json.loads(raw)
            self.assertNotIn("tools",obj)
            self.assertEqual(obj["messages"][-1]["content"],"नमस्ते")
            if name=="anthropic":
                self.assertEqual(headers["x-api-key"],"dummy-key")
                self.assertEqual(obj["system"],ai.SYSTEM)
            else:
                self.assertEqual(headers["Authorization"],"Bearer dummy-key")
                self.assertEqual(obj["messages"][0]["role"],"system")
            if name=="openai":
                self.assertFalse(obj["store"])
                self.assertIn("max_completion_tokens",obj)

    def test_fixed_destination(self):
        for provider,url in (("local","http://localhost.invalid/v1/chat/completions"),
                             ("local","http://127.0.0.1@demo.invalid/chat/completions"),
                             ("custom","http://demo.invalid/chat/completions"),
                             ("custom","https://demo.invalid/chat/completions?key=foo"),
                             ("nvidia","https://demo.invalid/v1/chat/completions")):
            with self.assertRaises(ValueError):
                ai.Config(provider,"demo",url).checked()
        for key in ("","bad\nheader","bad key"," "*2000):
            with self.assertRaises(ValueError):
                ai.payload(ai.Config(),key,[],False)

    def test_parsing(self):
        body = {"content":[{"type":"thinking"},{"type":"text","text":"Hi"}],
                "usage":{"input_tokens":6,"output_tokens":3}}
        self.assertEqual(ai.parse("anthropic",json.dumps(body)),("Hi",9))
        body = {"choices":[{"message":{"content":"Hello"}}]}
        self.assertEqual(ai.parse("nvidia",json.dumps(body)),("Hello",None))
        for content in (b"{}",b"not JSON",b"x"*(ai.MAX_BYTES+1),b'{"choices":[{"message":{"tool_calls":[]}}]}'):
            with self.assertRaises(ValueError):
                ai.parse("local",content)

    def test_loopback(self):
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_POST(self):
                calls.append(self.path)
                data = self.rfile.read(int(self.headers["Content-Length"]))
                if len(calls)==1:
                    self.send_response(302)
                    self.send_header("Location","/other")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()
                    response={"choices":[{"message":{"content":"OK"}}],"usage":{"total_tokens":4}}
                    if json.loads(data)["messages"]==[{"role":"user","content":ai.PROBE}]:
                        self.wfile.write(json.dumps(response).encode())
        server = HTTPServer(("127.0.0.1",0),Handler)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        c = ai.Config("local","demo",f"http://127.0.0.1:{server.server_port}/v1/chat/completions")
        payload = ai.payload(c,"",[("user",ai.PROBE)],True)
        with self.assertRaisesRegex(ValueError,"302"):
            ai.request(c,*payload)
        self.assertEqual(ai.request(c,*payload),("OK",4))
        self.assertEqual(calls,["/v1/chat/completions"]*2)

    def test_filter(self):
        self.assertEqual(ai.redact("nvapi-"+"Z"*45),"[hidden]")
        self.assertNotIn("details",ai.redact("Password: details"))
        self.assertNotIn("details",ai.redact("Bearer details"))
        with self.assertRaises(ValueError):
            ai.Config("custom","nvapi-"+"Z"*45,"https://host.invalid/chat/completions").checked()


class Assistant(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=storage.open_store(Path(tmp.name))
        self.addCleanup(self.db.close)
        self.s=Session(self.db)
        self.s.update(mode="strict")
        self.p=self.s.projects
        self.p.job=lambda message,fn,done: done(fn())
        self.p.window=Mock()
        self.ui=self.p.ai
        self.s.tab("dashboard")
        self.month=date.today().isoformat()[:7]
        mock=patch.object(ai,"request",return_value=("Fake reply",15))
        self.request=mock.start()
        self.addCleanup(mock.stop)

    def click(self,key):
        render(self.s,False)
        self.s.apply(key)
        return render(self.s,False)

    def local(self):
        for key in ("ai","connection","providers","provider-local","return"):
            self.click(key)

    def test_consent(self):
        self.s.javascript=False
        self.click("ai")
        html=self.click("device")
        self.assertIn("Free storage",html)
        self.assertNotIn("send",self.s.actions())
        self.assertNotIn("Free storage",self.click("detach"))
        self.click("configure")
        self.click("providers")
        self.click("provider-local")
        self.click("return")
        self.assertIn("send",self.s.actions())
        self.click("cancel-ai")
        self.assertEqual(self.s.page,"ai")
        self.request.assert_not_called()

    def test_session_key(self):
        self.s.tab("settings")
        self.click("ai-settings")
        self.click("providers")
        self.click("provider-nvidia")
        self.p.window.prompt.return_value={"ai-secret":"test-secret-value"}  # pragma: allowlist secret
        self.assertNotIn("test-secret-value",self.click("key"))
        self.click("test")
        self.request.assert_not_called()
        self.assertIn("Connected",self.click("send-test"))
        config,headers,raw=self.request.call_args.args
        self.assertEqual(headers["Authorization"],"Bearer test-secret-value")
        self.assertNotIn(b"test-secret",raw)
        self.assertEqual(json.loads(raw)["messages"],[{"role":"user","content":ai.PROBE}])
        self.assertNotIn("test-secret-value","\n".join(self.db.iterdump()))
        other=Session(self.db).projects.ai
        other.init()
        self.assertEqual(other.config,config)
        self.assertFalse(other.key)
        self.click("providers")
        self.click("provider-custom")
        self.assertFalse(self.ui.key)

    def test_history(self):
        self.local()
        self.p.window.prompt.return_value={"content":"hello"}
        self.click("write")
        self.click("send")
        self.click("write")
        self.assertIn("Earlier messages",render(self.s,True))
        self.click("send")
        body=json.loads(self.request.call_args.args[2])
        self.assertEqual([m["role"] for m in body["messages"]],["system","user","assistant","user"])
        self.click("write")
        self.click("omit")
        self.click("send")
        self.assertEqual(len(json.loads(self.request.call_args.args[2])["messages"]),2)
        self.assertEqual(ai.usage(self.db,self.month),(100,3,45,0))
        self.click("new-chat")
        self.assertFalse(self.ui.history)
        self.assertNotIn("Fake reply","\n".join(self.db.iterdump()))

    def test_cap_and_failure(self):
        self.local()
        self.click("ai-settings")
        self.p.window.prompt.return_value={"port":"1"}
        self.click("limit")
        self.click("test")
        self.request.side_effect=ValueError("Offline")
        with self.assertRaisesRegex(ValueError,"Offline"):
            self.click("send-test")
        with self.assertRaisesRegex(ValueError,"limit"):
            self.click("send-test")
        self.assertEqual(ai.usage(self.db,self.month),(1,1,0,1))
        self.request.assert_called_once()

    def test_project(self):
        self.local()
        key=self.p.lib.install(self.p.lib.stage_file("SECRET.html",b'<img src="SECRET.png">'))
        runner.append(self.p.lib.folder(key),"SECRET No space left on device")
        runner.record(self.p.lib.folder(key),exit=2)
        self.click("project")
        html=self.click("ai-pick-0")
        self.assertIn("Storage exhausted",html)
        self.assertNotIn("SECRET",html)
        self.request.assert_not_called()
        self.click("send")
        self.assertNotIn(b"SECRET",self.request.call_args.args[2])
        self.s.back()
        self.assertEqual(self.s.page,"dashboard")

    def test_non_executable(self):
        self.local()
        self.p.window.prompt.return_value={"content":"<b>question</b>"}
        self.request.return_value=('<a href="'+self.s.prefix+'send">Run</a><script>alert(1)</script>',None)
        self.click("write")
        html=self.click("send")
        self.assertIn("&lt;script&gt;",html)
        self.assertIn("&lt;b&gt;",html)
        self.assertNotIn("send",self.s.actions())
        self.assertFalse(self.p.terminals.items)

    def test_report_privacy(self):
        note=doctor.report("result",[doctor.Check("review","Linux · PRIVATE","PRIVATE")])
        self.assertNotIn("PRIVATE",ai_context.diagnostic(note))
        fake=Mock()
        fake.snapshot.return_value=(0,b"PRIVATE Permission denied")
        self.assertIn("Access denied",ai_context.terminal(fake))
        self.assertNotIn("PRIVATE",ai_context.terminal(fake))
        self.assertNotIn("PRIVATE",ai_context.file(Path("PRIVATE.py"),SimpleNamespace(st_size=10)))

    def test_linux_context(self):
        name="PRIVATE"
        fs=Path(self.p.lib.base)/name/"rootfs/usr/bin"
        fs.mkdir(parents=True)
        (fs/"cargo").touch()
        self.p.distros.select(name)
        with patch("selrotiux.distros.root",return_value=self.p.lib.base):
            html = self.click("ai-help")
        self.assertIn("cargo · Detected",html)
        self.assertNotIn(name,html)
        self.s.back()
        self.assertEqual(self.s.page,"distro")
        self.request.assert_not_called()

    def test_import_return(self):
        candidate=self.p.lib.stage_file("PRIVATE.py",b"print(42)")
        self.p.review(candidate)
        self.assertIn("Import details",self.click("ai-help"))
        self.s.back()
        self.assertEqual(self.s.page,"review")
        self.assertIs(self.p.candidate,candidate)
        self.p.back()
        self.assertFalse((self.p.lib.sources/candidate.key).exists())

    def test_key_dialog(self):
        tg=Mock()
        tg.Activity.return_value.aid="1"
        conn=Mock()
        conn.events.return_value=[SimpleNamespace(type=tg.Event.destroy,value={"aid":"1","finishing":True})]
        win=android.Window(tg,conn,self.s)
        self.addCleanup(win.pool.shutdown)
        win.prompt("Secret",[("ai-secret","Key")])
        tg.Activity.return_value.setsecure.assert_called_once_with(True)
        self.assertEqual(tg.EditText.call_args.kwargs["inputtype"],"textPassword")
        tg.EditText.return_value.settextcolor.assert_called_once_with(0)
