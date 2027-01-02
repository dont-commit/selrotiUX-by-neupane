import shutil
import socket
import struct
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from selrotiux.connect import core, discovery, identity, trust
from selrotiux.connect.auth import Pairing


class Access(unittest.TestCase):
    host = "selroti-test.local:8742"
    key = "12"*32

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.registry = trust.Registry(self.root)
        self.now = 0

    def new(self, mode="trusted"):
        return Pairing(lambda:self.now,self.registry,mode)

    def test_hold_and_proof(self):
        a = self.new("pair")
        ticket,match = a.request(a.code,"pc",self.host,self.key)
        self.assertRaises(ValueError,a.approve,match)
        a.arm("ui")
        self.now = 4.9
        self.assertRaises(ValueError,a.approve,match,"ui")
        a.arm("ui")
        self.now = 10
        self.assertRaises(ValueError,a.approve,match,"wrong")
        a.arm("ui")
        self.now = 15
        a.approve(match,"ui")
        self.assertRaises(ValueError,a.claim,ticket,"invalid")
        self.assertFalse(self.registry.devices())
        with patch.object(trust,"verify"):
            a.claim(ticket,"signature")
        self.assertEqual(a.level,"Viewer")
        self.assertFalse(core.allows(a,"workspace"))
        self.assertIn("error",core.perform(a,"/request-terminal",{}))
        self.assertEqual(trust.Registry(self.root).lookup(self.key,self.host),"Viewer")

    def test_always_one_browser_expiry_and_revocation(self):
        from selrotiux.connect.always import Visit
        visit = Visit(self.root,self.key,self.host,self.root)
        other = "ab"*32
        for key in (self.key,other):
            self.registry.enroll(key,self.host)
            self.registry.change(key,"Full")
        with patch("selrotiux.connect.platform.uptime",side_effect=lambda:self.now):
            visit.marker.touch()
            visit.until = 28800
            def signed_in():
                pair = Pairing(lambda:self.now,self.registry,"trusted",visit)
                self.assertRaises(ValueError,pair.request,pair.code,"pc")
                self.assertRaises(ValueError,pair.authenticate,self.host,"pc",dict(key=other))
                self.assertRaises(ValueError,pair.authenticate,"other","pc",dict(key=self.key))
                data = dict(key=self.key)
                data["challenge"] = pair.authenticate(self.host,"pc",data)
                with patch.object(trust,"verify"):
                    pair.authenticate(self.host,"pc",data)
                return pair
            pair = signed_in()
            self.now = 15000
            self.assertTrue(pair.valid(pair.sid,touch=True))
            self.assertEqual(pair.deadline,28800)
            self.assertTrue(core.allows(pair,"desktop"))
            self.registry.change(self.key,"Workspace")
            self.assertRaises(ValueError,pair.check_grant)
            self.assertFalse(pair.sid)
            self.registry.change(self.key,"Full")
            pair = signed_in()
            visit.marker.unlink()
            self.assertTrue(pair.expired())
            visit.marker.touch()
            pair = signed_in()
            self.now = visit.until
            self.assertFalse(pair.valid(pair.sid))

    def test_always_phone_hold_once(self):
        from selrotiux.connect.always import Visit
        visit = Visit(self.root,self.key,self.host,self.root)
        self.registry.enroll(self.key,self.host)
        with patch("selrotiux.connect.platform.uptime",side_effect=lambda:self.now):
            visit.arm("test")
            self.now += 5
            self.assertRaises(ValueError,visit.validate,"test")
            self.registry.change(self.key,"Full")
            visit.arm("test")
            self.now += 4.9
            self.assertRaises(ValueError,visit.validate,"test")
            visit.arm("test")
            self.now += 5.2
            visit.validate("test")
            self.assertRaises(ValueError,visit.validate,"test")

    def test_browser_permissions(self):
        self.registry.enroll(self.key,self.host)
        for mode in ("background","trusted"):
            for level in trust.LEVELS:
                self.registry.change(self.key,level)
                a = self.new(mode)
                self.assertRaises(ValueError,a.request,a.code,"pc")
                data = dict(key=self.key)
                data["challenge"] = a.authenticate(self.host,"pc",data)
                with patch.object(trust,"verify"):
                    a.authenticate(self.host,"pc",data)
                self.assertTrue(core.allows(a,"dashboard"))
                self.assertEqual(core.allows(a,"workspace"),mode=="trusted" and level!="Viewer")
                self.assertEqual(core.allows(a,"terminal"),mode=="trusted" and level=="Full")
                self.assertRaises(ValueError,a.authenticate,self.host,"pc",data)
                a.close()
                self.assertFalse(core.allows(a,"dashboard"))

    def test_challenge_binding_and_revoke(self):
        self.registry.enroll(self.key,self.host)
        a = self.new()
        body = {"key":self.key}
        self.assertRaises(ValueError,a.authenticate,"another:8742","pc",body)
        proof = dict(body,challenge=a.authenticate(self.host,"pc",body))
        with patch.object(trust,"verify") as verify:
            self.assertRaises(ValueError,a.authenticate,self.host,"other",proof)
            self.assertRaises(ValueError,a.authenticate,self.host,"pc",proof)
            proof["challenge"] = a.authenticate(self.host,"pc",body)
            self.now += 31
            self.assertRaises(ValueError,a.authenticate,self.host,"pc",proof)
            proof["challenge"] = a.authenticate(self.host,"pc",body)
            self.registry.change(self.key)
            self.assertRaises(ValueError,a.authenticate,self.host,"pc",proof)
            self.assertRaises(ValueError,self.new().authenticate,self.host,"pc",body)
            verify.assert_not_called()
        self.assertEqual(self.registry.history()[0][2],"Revoked")
        self.assertNotIn(self.key,str(self.registry.history()))

    @unittest.skipUnless(shutil.which("openssl"),"requires OpenSSL")
    def test_real_browser_signature(self):
        private = self.root/"key"
        msg = self.root/"message"
        msg.write_bytes(b"proof")
        run = subprocess.check_output
        run(["openssl","genpkey","-algorithm","Ed25519","-out",private])
        public = run(["openssl","pkey","-in",private,"-pubout","-outform","DER"])[-32:].hex()
        signature = run(["openssl","pkeyutl","-sign","-inkey",private,"-rawin","-in",msg]).hex()
        trust.verify(public,"proof",signature)
        self.assertRaises(ValueError,trust.verify,public,"different",signature)
        self.assertRaises(ValueError,trust.verify,public,"proof","00"*64)

    def test_mdns(self):
        host,ip = "selroti-test.local","10.23.11.14"
        question = bytes.fromhex("123400000001000000000000") + b"\x0cselroti-test\x05local\0" + struct.pack("!HH",1,1)
        result = discovery.answer(question,host,ip)
        self.assertEqual(result[:2],bytes(2))
        self.assertEqual(result[-4:],socket.inet_aton(ip))
        self.assertEqual(discovery.answer(question,host,ip,True)[:2],b"\x12\x34")
        self.assertIsNone(discovery.answer(question,"other.local",ip))
        self.assertIsNone(discovery.answer(question[:-2],host,ip))
        self.assertIsNone(discovery.answer(result,host,ip))

    @unittest.skipUnless(Path("/dev/stdin").exists() and shutil.which("openssl"),"requires Unix OpenSSL")
    def test_rotation(self):
        root = self.root/"cert"
        identity.issue(root,"10.23.1.9")
        first = identity.inspect(root)
        if not (root/"next1.pem").exists():
            self.skipTest("OpenSSL cannot date certificates")
        with patch.object(identity,"datetime",wraps=datetime) as clock:
            for index,leaf in enumerate(identity.LEAVES):
                clock.now.return_value = datetime.now(timezone.utc) + timedelta(days=index*89+2)
                current = identity.inspect(root)
                self.assertEqual((first.digest,first.name),(current.digest,current.name))
                self.assertEqual(current.leaf,leaf)
            clock.now.return_value = datetime.now(timezone.utc)+timedelta(days=360)
            self.assertRaises(ValueError,identity.inspect,root)
