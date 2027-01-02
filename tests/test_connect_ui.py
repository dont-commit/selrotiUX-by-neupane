from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from selrotiux import render, storage
from selrotiux.session import Session


class ConnectUI(unittest.TestCase):
    def test_settings(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)):
            db = storage.open_store(Path(tmp))
            try:
                s = Session(db)
                s.update(mode="strict")
                s.page = "settings"
                html = render.render(s,False)
                self.assertLess(html.index("Workspace tools"),html.index("Local Connect"))
                self.assertLess(html.index("Local Connect"),html.index("System and software"))
                s.apply("connect")
                self.assertIn("Local Connect", render.render(s, False))
                self.assertIsNone(s.connect.server)
                s.back()
                self.assertEqual(s.page, "settings")
                s.tab("dashboard")
                self.assertIn('id="w-connect"',render.render(s,False))
                s.apply("view-connect")
                self.assertEqual(s.page,"connect")
                s.back()
                self.assertEqual(s.page,"dashboard")
                s.projects.lib.organizer.edit("connect","enabled")
                self.assertNotIn('id="w-connect"',render.render(s,False))
                s.projects.lib.organizer.edit("connect","enabled")
                s.browser = True
                self.assertNotIn("view-connect",render.render(s,False))
                self.assertRaises(ValueError,s.local_connect)
            finally:
                db.close()
