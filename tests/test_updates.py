"""Safety checks for the stable launcher and independently staged versions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless
import io
import os
import zipfile
from selrotiux import updater as u


class StableTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.m = u.Manager(root/"app",root,lambda _:None)
        self.m.slots.mkdir(parents=True)
        self.m.profile.mkdir(parents=True)
        self.m.key.parent.mkdir()
        self.m.key.write_bytes(b"fixture")
        self.a = {"version":"1.0.0","slot":"slot-first","time":1,"size":42}
        self.b = dict(self.a,version="1.1.0",slot="slot-second")
        self.m.save(dict(versions=[self.a],events=[],blocked=[],pending=self.b),"initial")

    def test_stable_only(self):
        for bad in ["1.0.0a1","1.2.3rc4","../1.0.0","1.02.0","latest",None]:
            with self.assertRaises(ValueError):
                u.version(bad)
        self.assertGreater(u.version("1.10.0"),u.version("1.9.9"))

    def test_signature_and_download(self):
        with self.assertRaises(ValueError):
            u.unpack(b'{}\nabc',self.m.key)
        with mock.patch.object(u,"verified",return_value=dict(size=3,sha256="0"*64)):
            with self.assertRaisesRegex(ValueError,"damaged"):
                u.unpack(b'{}\nabc',self.m.key)
        with self.assertRaises(ValueError):
            u.fetch("https://example.invalid",100,print)

    def test_paths(self):
        with self.assertRaises(ValueError):
            self.m.slot(dict(slot="../other"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("selrotiux-1.0.0/../escape","unsafe")
        blob = buf.getvalue()
        with mock.patch.object(u,"verified",return_value=dict(version="1.0.0",size=len(blob),sha256=u.sha256(blob).hexdigest())):
            with self.assertRaisesRegex(ValueError,"path"):
                u.unpack(b'{}\n'+blob,self.m.key)

    def test_low_space(self):
        with mock.patch.object(u.shutil,"disk_usage",return_value=mock.Mock(free=1)):
            with self.assertRaisesRegex(ValueError,"Free"):
                self.m.space()
        self.assertEqual(self.m.load()["versions"],[self.a])

    def test_no_automatic_retry(self):
        self.m.set("auto",True)
        for reason in ("skip","blocked","trial"):
            state = self.m.load()
            u.write(self.m.base/"settings.json",dict(auto=True,skip="1.1.0" if reason=="skip" else ""))
            state["blocked"] = ["1.1.0"] if reason=="blocked" else []
            state["trial"] = reason=="trial"
            u.write(self.m.state,state)
            with mock.patch.object(self.m,"switch") as change:
                self.assertEqual(self.m.startup(),self.a)
                change.assert_not_called()

    @skipUnless(os.name=="posix","Termux locks")
    def test_transaction_and_recovery(self):
        with mock.patch.object(self.m,"validate"),mock.patch.object(self.m,"idle"),mock.patch.object(self.m,"checkpoint") as backup:
            backup.side_effect = ValueError("migration")
            with self.assertRaisesRegex(ValueError,"migration"):
                self.m.switch("1.1.0")
            self.assertEqual(self.m.load()["versions"],[self.a])
            backup.side_effect = None
            backup.return_value = "validated"
            self.m.queue("1.1.0")
            self.assertEqual(self.m.startup(),self.b)
            self.assertTrue(self.m.recover())
            self.assertEqual(self.m.startup(),self.a)
            self.assertIn("1.1.0",self.m.load()["blocked"])
            self.assertFalse(self.m.recover())

    @skipUnless(os.name=="posix","Termux locks")
    def test_daily_check_and_offline(self):
        u.write(self.m.base/"check.json",{"checked":int(u.time.time())})
        with mock.patch.object(u,"fetch",side_effect=OSError("offline")) as fetch:
            self.m.check(True)
            fetch.assert_not_called()
            with self.assertRaises(OSError):
                self.m.check()
            self.assertEqual(self.m.load()["versions"],[self.a])

    def test_exit_conditions(self):
        from tools import boot
        toast = mock.patch.object(boot,"notify")
        toast.start()
        self.addCleanup(toast.stop)
        manager = mock.Mock()
        manager.load.return_value = dict(versions=[self.a])
        with mock.patch.object(boot,"child",side_effect=[-9,0,75,0,1,0]) as child:
            self.assertEqual(boot.launch(manager,[]),-9)
            self.assertEqual(boot.launch(manager,[]),0)
            self.assertEqual(boot.launch(manager,["--no-js"]),0)
            self.assertEqual(child.call_args.args[-1],["--no-js"])
            manager.recover.assert_not_called()
            self.assertEqual(boot.launch(manager,[]),0)
            manager.recover.assert_called_once()

    @skipUnless(os.name=="posix","Termux locks")
    def test_preference_and_retention(self):
        self.m.queue("1.1.0")
        self.m.set("skip","1.1.0")
        self.assertNotIn("pending",self.m.load())
        self.m.set("keep",1)
        state = self.m.load()
        state["versions"] = [self.a,self.b,dict(self.b,slot="slot-old")]
        for e in state["versions"]:
            self.m.slot(e).mkdir()
        u.write(self.m.state,state)
        self.m.clean()
        self.assertEqual(self.m.load()["versions"],[self.a,self.b])
        self.assertTrue(self.m.slot(self.a).is_dir())
        self.assertFalse((self.m.slots/"slot-old").exists())

    @skipUnless(os.name=="posix","Termux locks")
    def test_signature_failure_never_switches(self):
        with mock.patch.object(self.m,"idle"),mock.patch.object(self.m,"validate",side_effect=ValueError("bad signature")):
            with self.assertRaisesRegex(ValueError,"signature"):
                self.m.switch("1.1.0")
        self.assertEqual(self.m.load()["versions"],[self.a])

    def test_recovery_after_first_success(self):
        before = self.m.load()
        self.assertFalse(self.m.recover())
        self.assertEqual(before,self.m.load())

    def test_real_download_envelope_and_limits(self):
        payload = b"x"*130000
        wire = b'{"release":{}}\n'+payload
        self.m.report = mock.Mock()
        def response(body):
            stream = io.BytesIO(body)
            stream.geturl = lambda:u.RELEASES+"/download/v1.1.0/selrotiux-1.1.0.sux"
            return mock.patch.object(u,"urlopen",return_value=stream)
        info = dict(version="1.1.0",size=len(payload))
        with response(wire),mock.patch.object(self.m,"space"),mock.patch.object(self.m,"stage") as stage:
            self.m.download(info)
            stage.assert_called_once_with(wire,expected="1.1.0",automatic=False)
            self.m.report.assert_called_with("Downloading · 130,000 of 130,000 bytes")
        for bad in (wire+b"!", b"x"*(u.MANIFEST+1)+b"\n"+payload):
            with response(bad),mock.patch.object(self.m,"space"),self.assertRaises(ValueError):
                self.m.download(info)
