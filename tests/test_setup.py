"""Phase 15 checks with a private HOME and a disposable command prefix."""
from base64 import b64encode
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from selrotiux import shortcuts, storage
from selrotiux.__main__ import destination
from selrotiux.file_access import Access
from selrotiux.render import render
from selrotiux.session import Session
from tools import install


class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.root = self.home / "install in space"
        (self.root / ".venv/bin").mkdir(parents=True)
        (self.root / ".venv/bin/python").touch()
        self.prefix = self.base / "prefix"
        self.db = storage.open_store(self.base / "profile")
        self.addCleanup(self.db.close)
        self.s = Session(self.db)
        self.p = self.s.projects
        self.addCleanup(self.p.terminals.shutdown)
        self.p.files.access = Access(self.p.lib.base, self.home, self.prefix)
        self.p.job = lambda label, task, done: done(task())

    def test_launcher_artwork(self):
        from selrotiux.connect.server import ASSETS
        from selrotiux.render import WEB, brand
        img = (WEB / ASSETS["/selroti.png"][0]).read_bytes()
        self.assertEqual(ASSETS["/selroti.png"][1], "image/png")
        self.assertEqual(img[:8], b"\x89PNG\r\n\x1a\n")
        self.assertIn(b64encode(img).decode(), brand())
        for page in ("/", "/console", "/app"):
            self.assertIn('href="/selroti.png"', (WEB / ASSETS[page][0]).read_text("utf8"))
        path = self.home / ".shortcuts/icons/SelrotiUX.png"
        shortcuts.install_icon(self.home)
        self.assertEqual(path.read_bytes(), img)
        path.write_bytes(b"custom")
        shortcuts.install_icon(self.home)
        self.assertEqual(path.read_bytes(), b"custom")

    def press(self, name):
        render(self.s, False)
        self.s.apply(name)
        return render(self.s, True)

    def test_onboarding_and_routes(self):
        destination(self.s,"terminal")
        self.assertEqual("welcome",self.s.page)
        self.s.update(mode="strict")
        for key in ("files","dashboard","home"):
            destination(self.s,key)
            self.assertEqual(self.s.page,key)
        destination(self.s,"terminal")
        self.assertEqual(self.s.page,"sessions")
        self.assertEqual(self.p.terminals.items,[])

    def test_shortcut_plan(self):
        self.s.update(mode="strict")
        self.s.tab("settings")
        with patch.object(shortcuts,"ROOT",self.root), patch.object(Path,"home",return_value=self.home), patch.dict(os.environ,PREFIX=str(self.prefix)):
            self.assertIn("Launch shortcuts",self.press("shortcuts"))
            self.assertIn("Add Files",self.press("shortcut-files"))
            self.assertFalse(any(p.exists() for p in shortcuts.paths(self.home,"files")))
            self.press("cancel-shortcut")
            self.press("shortcut-files")
            self.press("confirm-shortcut")
            for path in shortcuts.paths(self.home,"files"):
                self.assertIn("--open files",path.read_text())
                self.assertIn("'"+str(self.root)+"'",path.read_text())
            if os.name == "posix":
                self.assertIn("Remove Files",self.press("shortcut-files"))
                self.press("confirm-shortcut")
                self.assertFalse(any(p.exists() for p in shortcuts.paths(self.home,"files")))

    def test_custom_file_preserved(self):
        a,b = shortcuts.paths(self.home,"basic")
        b.parent.mkdir(parents=True)
        b.write_text("my script")
        with self.assertRaises(ValueError):
            shortcuts.apply(self.home,self.root,self.prefix,"basic","missing")
        self.assertEqual("my script",b.read_text())
        self.assertFalse(a.exists())

    def test_integrity(self):
        blob = b"versioned bytes"
        self.assertEqual(install.decode(b64encode(blob),install.digest(blob)),blob)
        with self.assertRaises(ValueError):
            install.decode(b64encode(blob+b"!"),install.digest(blob))

    def test_local_changes(self):
        known = {"file":install.digest(b"v1")}
        data = {"file":b"v2"}
        path = self.root / "file"
        path.write_bytes(b"v1")
        self.assertEqual(install.changes(self.root,data,known),{path:b"v1"})
        path.write_bytes(b"user edits")
        with self.assertRaises(ValueError):
            install.changes(self.root,data,known)
        self.assertEqual(path.read_bytes(),b"user edits")
        with self.assertRaises(ValueError):
            install.changes(self.root,{"../escape":b""},known)

    def test_receipt(self):
        with self.assertRaises(ValueError):
            install.previous(self.root)
        (self.root / install.RECEIPT).write_text(json.dumps({"format":1,"hashes":{"file":"abc"}}))
        self.assertEqual(install.previous(self.root),{"file":"abc"})

    @unittest.skipUnless(os.name=="posix","Project locks")
    def test_project_lock(self):
        import fcntl
        owner = self.home / "workspace/records/example/owner.lock"
        owner.parent.mkdir(parents=True)
        with owner.open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(ValueError,"project is running"):
                install.check_projects(self.home)
        install.check_projects(self.home)

    def test_backups(self):
        dest = self.base / "backup"
        dest.mkdir()
        install.checkpoint(self.base / "profile-parent", dest)
        self.assertFalse(list(dest.iterdir()))
        db = storage.open_store(self.home / ".local/share/selrotiux")
        self.addCleanup(db.close)
        install.checkpoint(self.home,dest)
        self.assertTrue((dest/"preferences.sqlite3").is_file())

    @unittest.skipUnless(os.name=="posix","Termux")
    def test_no_link(self):
        (self.home / ".shortcuts").symlink_to(self.base)
        with self.assertRaises(ValueError):
            shortcuts.apply(self.home,self.root,self.prefix,"home","missing")
        with self.assertRaises(ValueError):
            install.changes(self.home,{".shortcuts/other":b"x"},{})

    def script(self, text):
        path = self.home / "-launch & demo.sh"
        path.write_bytes(text)
        path.chmod(0o600)
        self.s.update(mode="strict")
        self.s.tab("files")
        self.p.files.select(path)
        self.assertIn("Run in terminal",render(self.s,False))
        self.press("run-script")
        return path

    @unittest.skipUnless(os.name=="posix","Termux")
    def test_review_cancel_and_change(self):
        path = self.script(b"echo '<script>demo()</script>'")
        self.assertNotIn("<script>demo()",render(self.s,True))
        self.assertFalse(self.p.terminals.items)
        self.press("cancel-script")
        self.assertEqual("files",self.s.page)
        self.press("run-script")
        path.write_bytes(b"exit 9")
        with self.assertRaisesRegex(ValueError,"changed"):
            self.press("script-start")
        self.assertEqual(self.p.terminals.items,[])

    @unittest.skipUnless(os.name=="posix","Termux")
    def test_direct_interactive(self):
        path = self.script(b'#!/bin/bash\nprintf "%s|%s|%s\\n" "$0" "$1" "$2"\ncat sibling\nread answer\necho "got $answer"\n')
        (self.home/"sibling").write_text("SIBLING\n")
        self.p.window = Mock()
        self.p.window.prompt.return_value = {"args":'"two words" "$(touch nope)"'}
        self.press("script-args")
        self.press("script-start")
        item = self.p.terminals.active
        for _ in range(100):
            if b"SIBLING" in item.snapshot()[1]:
                break
            time.sleep(.04)
        item.send(b"Android\r")
        self.assertTrue(item.closed.wait(5))
        output = item.snapshot()[1]
        self.assertIn(b"got Android",output)
        self.assertIn(b"SIBLING",output)
        self.assertIn(str(path).encode()+b"|two words|$(touch nope)",output)
        self.assertEqual(self.p.files.access.level,0)
        self.assertFalse((self.home/"nope").exists())
        self.assertFalse(self.p.lib.items())
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
