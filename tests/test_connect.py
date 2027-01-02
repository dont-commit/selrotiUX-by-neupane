import unittest
from selrotiux.connect.platform import Network
from selrotiux.connect.auth import Pairing


class Connect(unittest.TestCase):
    def test_network(self):
        n = Network("10.23.7.8", "255.255.255.128", 112)
        self.assertTrue(n.allows("10.23.7.90"))
        self.assertFalse(n.allows("10.23.7.145"))
        self.assertNotEqual(n, Network(n.ip, n.mask, 113))
        for args in [("127.0.0.1", n.mask, 1), (n.ip, n.mask, 0),
                     (n.ip, "0.0.0.0", 1), ("203.0.113.5", n.mask, 1)]:
            with self.assertRaises(ValueError):
                Network(*args)

    def test_pair(self):
        now = [0]
        p = Pairing(lambda: now[0])
        ticket, match = p.request(p.code, "client")
        self.assertRaises(ValueError, p.claim, ticket)
        self.assertRaises(ValueError, p.request, p.code, "second")
        self.assertRaises(ValueError, p.approve, "stale")
        p.approve(match)
        self.assertRaises(ValueError, p.claim, "other")
        sid = p.claim(ticket)
        self.assertNotEqual(ticket, sid)
        self.assertRaises(ValueError, p.claim, ticket)
        self.assertTrue(p.valid(sid))
        now[0] = 899
        self.assertTrue(p.valid(sid))
        now[0] = 900
        self.assertFalse(p.valid(sid))

    def test_limits(self):
        p = Pairing()
        code = p.code
        for i in range(5):
            self.assertRaises(ValueError, p.request, "bad", str(i))
        self.assertRaises(ValueError, p.request, code, "client")
        p = Pairing()
        for i in range(3):
            self.assertRaises(ValueError, p.request, "bad", "client")
        self.assertRaises(ValueError, p.request, p.code, "client")
        ticket, match = p.request(p.code, "other")
        p.close()
        self.assertRaises(ValueError, p.approve, match)
        self.assertRaises(ValueError, p.claim, ticket)

    def test_expired_approval_and_session_cap(self):
        now = [0]
        p = Pairing(lambda: now[0])
        ticket, match = p.request(p.code, "client")
        now[0] = 120
        self.assertRaises(ValueError, p.approve, match)
        self.assertRaises(ValueError, p.claim, ticket)
        now[0] = 0
        p = Pairing(lambda: now[0])
        ticket, match = p.request(p.code, "client")
        p.approve(match)
        sid = p.claim(ticket)
        for seconds in range(800, 7200, 800):
            now[0] = seconds
            self.assertTrue(p.valid(sid, touch=True))
        now[0] = 7200
        self.assertFalse(p.valid(sid, touch=True))
