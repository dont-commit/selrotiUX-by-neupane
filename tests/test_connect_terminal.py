import os
import unittest
from unittest.mock import patch
from selrotiux.connect.auth import Pairing
from selrotiux.connect.terminal import Remote, authorize, stream


class Grant(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.p = Pairing(lambda:self.now)
        ticket, match = self.p.request(self.p.code, "peer")
        self.p.approve(match, level="Full")
        self.sid = self.p.claim(ticket)
        self.headers = {"host":"test", "origin":"https://test",
                        "cookie":"__Host-selroti="+self.sid}
        self.r = self.p.remote = Remote(self.p.clock)

    def test_origin_before_upgrade(self):
        self.assertEqual(authorize(self.p,"test","peer",self.headers),self.sid)
        for k in self.headers:
            bad = dict(self.headers)
            bad[k] = "other"
            self.assertRaises(ValueError,authorize,self.p,"test","peer",bad)
        self.assertRaises(ValueError,authorize,self.p,"test","other",self.headers)

    def test_ticket(self):
        ticket = self.r.ticket
        self.assertRaises(ValueError,self.r.attach,"wrong")
        self.r.attach(ticket)
        self.assertRaises(ValueError,self.r.attach,ticket)
        self.assertRaises(ValueError,self.r.input,b"test")
        self.assertRaises(ValueError,self.r.approve,"frame")
        self.r.arm("frame")
        self.now = 4.9
        self.assertRaises(ValueError,self.r.approve,"frame")
        self.r.arm("frame")
        self.now += 5.2
        self.assertRaises(ValueError,self.r.approve,"new frame")

    def test_expiry(self):
        self.now = 16
        self.assertRaises(ValueError,self.r.attach,self.r.ticket)
        self.p.close()
        self.assertIsNone(self.p.remote)

    def test_revocation(self):
        with patch("selrotiux.connect.terminal.open_shell") as launch:
            self.r.attach(self.r.ticket)
            self.r.arm("frame")
            self.now = 5.2
            self.r.approve("frame")
            self.r.input("héllo".encode())
            launch.return_value.send.assert_called_once()
            self.p.close()
            self.assertRaises(ValueError,self.r.input,b"again")
            self.assertIsNone(self.p.remote)

    def test_request_needs_session_and_no_workspace(self):
        from selrotiux.connect.server import route
        self.p.end_terminal()
        self.headers.update({"x-connect":"1","content-type":"application/json"})
        def request():
            return route(self.p,"test","peer","POST","/request-terminal",self.headers,b"{}",{})[0]
        self.assertRaises(ValueError, request)
        self.headers["x-csrf"] = self.p.csrf
        self.p.workspace = object()
        self.assertIn("error", request())
        self.assertIsNone(self.p.remote)
        self.p.workspace = None
        with patch("selrotiux.connect.terminal.open_shell") as launch:
            self.assertIn("ticket", request())
            self.assertIn("error", request())
            self.now = 16
            self.p.expired()
            self.assertIsNone(self.p.remote)
            launch.assert_not_called()

    def test_timeout_clears_shell(self):
        with patch("selrotiux.connect.terminal.open_shell") as launch:
            self.r.attach(self.r.ticket)
            self.r.arm("foreground")
            self.now = 5.5
            self.r.approve("foreground")
            self.assertRaises(ValueError,self.r.input,b"x"*16385)
            self.now = 600
            self.assertTrue(self.p.valid(self.sid,touch=True))
            self.now = 906
            self.assertTrue(self.p.valid(self.sid))
            self.assertIsNone(self.p.remote)
            launch.return_value.close.assert_called_once()
            self.assertRaises(ValueError,self.r.input,b"late")

    def test_release_and_waiting_timeout(self):
        self.r.attach(self.r.ticket)
        self.r.arm("phone")
        self.r.hold = None
        self.now = 5.5
        self.assertRaises(ValueError, self.r.approve,"phone")
        self.now = 60
        self.p.expired()
        self.assertIsNone(self.p.remote)
