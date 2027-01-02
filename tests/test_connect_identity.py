import shutil
import ssl
import tempfile
import unittest
from pathlib import Path
from selrotiux.connect.identity import issue, inspect


@unittest.skipUnless(Path("/dev/stdin").exists() and shutil.which("openssl"), "requires OpenSSL")
class Identity(unittest.TestCase):
    def test_issue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "identity"
            ip = "10.23.2.7"
            issue(root, ip)
            self.assertEqual(inspect(root).ip, ip)
            from selrotiux.connect.identity import LEAVES
            self.assertTrue({p.name for p in root.iterdir()} <= {*LEAVES, "server.key", "trust.cer"})
            self.assertTrue(inspect(root).name.endswith(".local"))
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(root / "server.pem", root / "server.key")
            self.assertRaises(FileExistsError, issue, root, ip)

    def test_local_tls_lifecycle(self):
        import http.client
        from types import SimpleNamespace
        from unittest.mock import patch
        from selrotiux.connect import server
        loop = SimpleNamespace(ip="127.0.0.1", allows=lambda address: address == "127.0.0.1")
        with tempfile.TemporaryDirectory() as tmp, patch.object(server.platform, "current", return_value=loop) as probe, \
                patch.object(server, "snapshot", return_value={}), patch.object(server, "PORT", 0):
            root = Path(tmp) / "identity"
            issue(root, loop.ip)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.load_verify_locations(cadata=(root / "trust.cer").read_bytes())
            srv = server.Server(loop, root, None)
            try:
                port = srv.listener.getsockname()[1]
                client = http.client.HTTPSConnection(loop.ip, port, context=ctx, timeout=2)
                client.request("GET", "/", headers={"Host": srv.host})
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn(b"Pair your phone", response.read())
                self.assertIn("no-store", response.getheader("Cache-Control"))
                self.assertEqual(response.getheader("Cross-Origin-Opener-Policy"), "same-origin")
                self.assertEqual(response.getheader("X-Frame-Options"), "DENY")
                self.assertIn("camera=()", response.getheader("Permissions-Policy"))
                self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
                client.close()
                probe.side_effect = OSError("network unavailable")
                self.assertTrue(srv.done.wait(1.5))
                self.assertEqual(srv.pair.state, "closed")
            finally:
                srv.stop()
