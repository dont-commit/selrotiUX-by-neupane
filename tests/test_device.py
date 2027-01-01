"""Opt-in Termux integration tests. Only the generated fixtures execute."""
import json
import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from urllib.request import urlopen
import zipfile

from selrotiux.engine import Library, listening
from selrotiux import runner

PAGE = """<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{background:#163c38;color:#fff4d7;font:18px sans-serif;padding:12vh 8vw}
b{color:#f7b769;letter-spacing:2px}h1{font-size:32px}</style>
<b>SELROTIUX</b><h1>Namaste, Android</h1><p>This page is running on your phone.</p>"""
PY = """import os,sys,subprocess
from http.server import HTTPServer,BaseHTTPRequestHandler
child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(120)'])
print('child',child.pid)
print('python stderr',file=sys.stderr)
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'Python on Android')
HTTPServer(('127.0.0.1',int(os.environ['PORT'])),Handler).serve_forever()
"""
NODE = """const http=require('http');
console.error("Node stderr");
http.createServer((req,res)=>res.end("Node on Android")).listen(+process.env.PORT,"127.0.0.1");"""
FIXTURES = {
    "Namaste": {"index.html": PAGE, ".hidden": "blocked"},
    "Python": {"app.py": PY, "requirements.txt": "# No external packages needed"},
    "Node": {"server.js": NODE, "package.json": json.dumps({"name": "local-android",
             "version":"1.0.0","scripts":{"start":"node server.js","prestart":"exit 8"},
             "dependencies":{"colour":"file:colour"}}),
             "colour/package.json": '{"name":"colour","version":"1.0.0"}'},
    "Exit": {"main.py": "print('Done');raise SystemExit(7)"},
}


def fixtures(lib):
    for name, content in FIXTURES.items():
        with zipfile.ZipFile(lib.inbox / (name + ".zip"), "x") as z:
            for path, value in content.items():
                z.writestr("folder/" + path, value)


@unittest.skipUnless(os.environ.get("SELROTI_DEVICE_TEST") == "1" and os.name == "posix",
                     "opt in on the target with SELROTI_DEVICE_TEST=1")
class DeviceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Library(Path(tmp.name))
        fixtures(self.lib)

    def install(self, name):
        lib = self.lib
        candidate = lib.stage(name + ".zip")
        key = lib.install(candidate, approved=True)
        self.addCleanup(lib.stop, key)
        return key

    def check_server(self, name, expected):
        lib = self.lib
        key = self.install(name)
        if name != "Namaste":
            with self.assertRaises(PermissionError):
                lib.launch(key, "strict")
        data = lib.launch(key, "strict", approved=True)
        url = lib.url(key)
        self.assertTrue(url, lib.logs(key))
        with urlopen(url, timeout=3) as response:
            self.assertIn(expected, response.read())
        other = Library(lib.base)
        self.assertEqual(other.launch(key, "strict")["pid"], data["pid"])
        self.assertEqual(other.url(key), url)
        if name == "Python":
            child = int(lib.logs(key).split("\nchild ")[1].splitlines()[0])
        if name == "Namaste":
            from urllib.error import HTTPError
            with self.assertRaises(HTTPError) as denied:
                urlopen(url + ".hidden", timeout=2)
            denied.exception.close()
        new = other.launch(key, "strict", approved=True, restart=True)
        self.assertNotEqual(new.get("pid"), data["pid"])
        self.assertTrue(lib.url(key), lib.logs(key))
        other.stop(key)
        self.assertFalse(listening(new["port"]))
        self.assertFalse(lib.status(key).get("pid"))
        if name == "Python":
            stat = Path(f"/proc/{child}/stat")
            self.assertTrue(not stat.exists() or b") Z " in stat.read_bytes())
        if name != "Namaste":
            self.assertIn("stderr", lib.logs(key))
        if name == "Node":
            self.assertTrue((lib.sources/key/"node_modules/colour").exists())

    def test_static(self):
        self.check_server("Namaste", b"Namaste, Android")

    def test_python(self):
        self.check_server("Python", b"Python on Android")

    def test_node(self):
        self.check_server("Node", b"Node on Android")

    def test_exit(self):
        key = self.install("Exit")
        self.lib.launch(key, "strict", approved=True)
        for _ in range(50):
            if self.lib.status(key).get("exit") == 7:
                break
            time.sleep(.05)
        self.assertEqual(self.lib.status(key).get("exit"), 7, self.lib.logs(key))
        self.assertIn("Done", self.lib.logs(key))

    def test_port_and_stale(self):
        key = self.install("Namaste")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.lib.update(key, port=sock.getsockname()[1])
            with self.assertRaises(ValueError):
                self.lib.launch(key, "standard")
        runner.record(self.lib.folder(key), pid=os.getpid(), start="wrong", port=12345)
        self.lib.stop(key)
        self.assertFalse(self.lib.status(key).get("pid"))

    def test_github_inspect(self):
        from selrotiux import git_tools
        c = self.lib.stage("https://github.com/octocat/Hello-World", branch="master")
        repo = git_tools.inspect(self.lib.sources / c.key)
        self.assertEqual(repo.branch, "master")
        self.assertTrue(repo.history)
        self.assertTrue((self.lib.sources/c.key/"README").is_file())
        self.assertEqual(c.plan.compatibility, "Unsupported")
        self.lib.discard(c)
