"""End-to-end viewer lifecycle with a disposable identity on loopback only."""
import http.client
import json
from pathlib import Path
import shutil
import ssl
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from selrotiux.connect import identity, server


@unittest.skipUnless(Path("/dev/stdin").exists() and shutil.which("openssl"), "requires Unix OpenSSL")
class ViewerCycles(unittest.TestCase):
    def test_twenty_https_sessions(self):
        network = SimpleNamespace(ip="127.0.0.1", allows=lambda peer: peer == "127.0.0.1")
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, "PORT", 0), \
                patch.object(server.platform, "current", return_value=network), \
                patch.object(server, "snapshot", return_value={"battery": 42}):
            root = Path(tmp) / "identity"
            identity.issue(root, network.ip)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            tls.minimum_version = ssl.TLSVersion.TLSv1_3
            tls.load_verify_locations(cadata=(root / "trust.cer").read_bytes())
            for n in range(20):
                with self.subTest(cycle=n):
                    self.cycle(network, root, tls)

    def cycle(self, network, root, tls):
        srv = server.Server(network, root, None)
        port = srv.listener.getsockname()[1]
        headers = {"Host": srv.host, "Origin": "https://" + srv.host,
                   "X-Connect": "1", "Content-Type": "application/json",
                   "Sec-Fetch-Site": "same-origin"}

        def post(path, **fields):
            client = http.client.HTTPSConnection(network.ip, port, context=tls, timeout=3)
            try:
                client.request("POST", path, json.dumps(fields), headers)
                reply = client.getresponse()
                self.assertEqual(reply.status, 200)
                if reply.getheader("set-cookie"):
                    headers["Cookie"] = reply.getheader("set-cookie").split(";")[0]
                return json.loads(reply.read())
            finally:
                client.close()

        try:
            before = server.snapshot.call_count
            match = post("/pair", code=srv.pair.code)["match"]
            self.assertTrue(post("/claim")["waiting"])
            self.assertEqual(before, server.snapshot.call_count)
            with srv.lock:
                srv.pair.approve(match)
            headers["X-CSRF"] = post("/claim")["csrf"]
            for _ in range(10):
                data = post("/view")["data"]
                if data:
                    break
                time.sleep(.03)
            self.assertEqual(data, {"battery": 42})
            self.assertEqual(post("/view")["data"], data)
            self.assertEqual(server.snapshot.call_count, before+1)
            self.assertEqual(post("/logout"), {})
            self.assertTrue(srv.done.wait(2))
            until = time.monotonic() + 1
            while (srv.clients or srv.listener.fileno() >= 0) and time.monotonic() < until:
                time.sleep(.01)
            self.assertFalse(srv.clients)
            self.assertEqual(srv.listener.fileno(), -1)
            self.assertFalse(srv.pair.sid)
            self.assertFalse(srv.pair.csrf)
        finally:
            srv.stop()
