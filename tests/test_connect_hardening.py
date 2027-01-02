"""Regression checks for the Local Connect permission and teardown contract."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from selrotiux.connect import auth, core, identity, platform, server, terminal, trust
from selrotiux.connect_ui import Connect


class UpgradeBoundary(unittest.TestCase):
    def test_old_worker_retires_on_switch_or_unreadable_state(self):
        from selrotiux.connect.background import active_version
        with tempfile.TemporaryDirectory() as tmp:
            update = Path(tmp)/".updates"
            update.mkdir()
            state = update/"state.json"
            slot = update/"slots/slot-test"
            self.assertFalse(active_version(slot))
            state.write_text(json.dumps({"versions":[{"slot":"slot-test"}]}))
            self.assertTrue(active_version(slot))
            state.write_text(json.dumps({"versions":[{"slot":"slot-new"},{"slot":"slot-test"}]}))
            self.assertFalse(active_version(slot))
            state.write_text("{")
            self.assertFalse(active_version(slot))

    @unittest.skipUnless(os.name=="posix", "requires installer locks")
    def test_installer_waits_for_background_sharing(self):
        import fcntl
        from tools.install import check_projects
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)/".local/share/selrotiux"
            key = Path(tmp)/".local/state/selrotiux-connect/server.key"
            key.parent.mkdir(parents=True)
            with key.open("wb") as busy:
                fcntl.flock(busy, fcntl.LOCK_EX)
                self.assertRaisesRegex(ValueError, "Stop background", check_projects, profile)
            check_projects(profile)


class SessionGuards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.registry = trust.Registry(self.root)
        self.key = "ab" * 32
        self.host = "phone.local:8742"
        self.registry.enroll(self.key, self.host)
        self.registry.change(self.key, "Full")
        self.now = 0
        self.pair = auth.Pairing(lambda: self.now, self.registry, "trusted")
        self.addCleanup(self.pair.close)
        self.sign_in()

    def sign_in(self):
        p = self.pair
        body = dict(key=self.key)
        body["challenge"] = p.authenticate(self.host, "pc", body)
        with patch.object(trust, "verify"):
            p.authenticate(self.host, "pc", body)
        self.headers = {"host": self.host, "origin": "https://" + self.host,
                        "cookie": server.COOKIE + "=" + p.sid, "x-csrf": p.csrf,
                        "content-type": "application/json", "x-connect": "1",
                        "sec-fetch-site": "same-origin"}

    def post(self, path, raw=b"{}"):
        return server.route(self.pair, self.host, "pc", "POST", path, self.headers, raw, {})

    def test_revoke_disposes_app_before_next_request(self):
        data, _ = self.post("/request-app")
        app = self.pair.desktop
        self.registry.change(self.key)
        event = json.dumps(dict(op="poll", ticket=data["ticket"])).encode()
        self.assertRaises(ValueError, self.post, "/app-event", event)
        self.assertEqual(self.pair.state, "closed")
        self.assertFalse(app.ticket)
        self.assertIsNone(self.pair.desktop)

    def test_changed_level_stops_terminal_before_open(self):
        self.post("/request-terminal")
        remote = self.pair.remote
        self.registry.change(self.key, "Workspace")
        self.assertRaises(ValueError, terminal.authorize, self.pair, self.host, "pc", self.headers)
        self.assertEqual(remote.phase, "closed")
        self.assertFalse(remote.ticket)

    def test_background_keeps_viewer_ceiling_and_revocation(self):
        self.pair.close()
        self.pair = auth.Pairing(lambda: self.now, self.registry, "background")
        self.addCleanup(self.pair.close)
        self.sign_in()
        self.assertEqual(self.post("/view")[0]["level"], "Viewer")
        self.assertRaises(ValueError, self.post, "/request-app")
        self.assertIn("error", self.post("/request-terminal")[0])
        self.registry.change(self.key)
        self.assertRaises(ValueError, self.post, "/view")

    def test_explicit_reconnect_rotates_and_preserves_cap(self):
        old = self.pair.sid
        self.post("/request-app")
        app = self.pair.desktop
        self.now = 120
        self.sign_in()
        self.assertFalse(self.pair.valid(old))
        self.assertFalse(app.ticket)
        self.assertIsNone(self.pair.desktop)
        for self.now in range(600, 7200, 600):
            self.post("/active")
        self.now = 7100
        self.sign_in()
        self.assertEqual(self.pair.deadline, 7200)
        self.now = 7200
        self.assertRaises(ValueError, self.post, "/view")

    def test_invalid_request_metadata_and_ambiguous_json(self):
        for raw in (b'[]', b'{"v":1,"v":2}', b'{"x":NaN}', b'{"v":null}'):
            self.assertRaises(ValueError, self.post, "/request-app", raw)
        self.headers["sec-fetch-site"] = "cross-site"
        self.assertRaises(ValueError, self.post, "/request-app")
        self.assertIsNone(self.pair.desktop)

    def test_registry_unavailable_fails_closed(self):
        with patch.object(self.registry, "lookup", side_effect=ValueError):
            self.assertRaises(ValueError, self.post, "/view")
        self.assertFalse(self.pair.sid)

    def test_audit_failure_stops_session(self):
        srv = Mock(pair=self.pair)
        srv.registry.record.side_effect = ValueError
        self.assertRaises(ValueError, Connect.log_approval, srv, "Terminal approved")
        srv.stop.assert_called_once()

    def test_request_timeout_and_hold_cleared(self):
        self.post("/request-app")
        app = self.pair.desktop
        app.arm("frame")
        self.now = 31
        self.assertIsNone(self.post("/view")[0]["desktop"])
        self.assertIsNone(app.hold)
        self.assertTrue(core.allows(self.pair, "terminal"))

    def test_lease_clock(self):
        with patch.object(platform.time, "CLOCK_BOOTTIME", 7, create=True), \
                patch.object(platform.time, "clock_gettime", return_value=123.5, create=True) as read:
            self.assertEqual(platform.uptime(), 123.5)
            read.assert_called_once_with(7)

    @unittest.skipUnless(os.name=="posix", "requires POSIX private file permissions")
    def test_private_identity(self):
        for name in ("trust.cer", "server.key"):
            (self.root / name).touch(mode=0o600)
        identity.check_files(self.root)
        key = self.root / "server.key"
        key.chmod(0o644)
        self.assertRaises(ValueError, identity.check_files, self.root)
        key.chmod(0o600)
        (self.root / "server.pem").symlink_to(key)
        self.assertRaises(ValueError, identity.check_files, self.root)
