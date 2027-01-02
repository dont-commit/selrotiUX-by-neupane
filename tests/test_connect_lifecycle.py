import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from selrotiux.connect import platform
from selrotiux.connect.server import Server, receive, h11
from selrotiux.connect.views import snapshot
from selrotiux.file_access import Access


class Lifecycle(unittest.TestCase):
    def test_always_requires_current_network_and_live_lease(self):
        import threading
        srv = Server.__new__(Server)
        srv.network = platform.Network("10.23.8.17", "255.255.255.0", 73)
        srv.done = threading.Event()
        srv.pulse = platform.uptime()-100
        with patch.object(platform, "current", return_value=srv.network) as probe:
            self.assertRaises(OSError,srv.check)
            srv.visit = lambda: True
            srv.check()
            probe.return_value = platform.Network(srv.network.ip,srv.network.mask,83)
            self.assertRaises(OSError,srv.check)
            probe.return_value = srv.network
            srv.visit = lambda: False
            self.assertRaises(OSError,srv.check)

    def test_network_loss(self):
        import threading
        import time
        srv = Server.__new__(Server)
        srv.network = platform.Network("10.23.8.17", "255.255.255.0", 73)
        srv.pulse = platform.uptime()
        srv.done = threading.Event()
        with patch.object(platform, "current", return_value=srv.network) as probe:
            srv.check()
            probe.return_value = platform.Network(srv.network.ip, srv.network.mask, 74)
            self.assertRaises(OSError, srv.check)
            probe.return_value = srv.network
            srv.pulse -= 3
            self.assertRaises(OSError, srv.check)

    def test_oversize(self):
        import time
        a, b = socket.socketpair()
        with a, b:
            a.sendall(b"POST /pair HTTP/1.1\r\nHost: test\r\nContent-Length: 513\r\n\r\n" + b"0"*513)
            with self.assertRaises(ValueError):
                receive(b, h11.Connection(h11.SERVER), time.monotonic()+1)

    def test_file_boundary(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            access = Access(home / "work", home=home)
            path = home / ".local/state/selrotiux-connect/server.key"
            self.assertRaises(PermissionError, access.root, path)
            self.assertEqual(access.required(path.parent), 3)

    def test_read_only(self):
        from selrotiux.engine import Library
        with TemporaryDirectory() as tmp, patch("selrotiux.dashboard.battery", return_value=("100%", "secret", 100)):
            result = snapshot(Library(Path(tmp)))
            self.assertEqual(set(result), {"running", "storage", "memory", "battery"})
            self.assertEqual(result["running"], 0)
            self.assertNotIn("secret", str(result))
