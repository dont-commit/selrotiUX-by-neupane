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
                self.assertIn("Local Connect", render.render(s, False))
                s.apply("connect")
                self.assertIn("Local Connect", render.render(s, False))
                self.assertIsNone(s.connect.server)
                s.back()
                self.assertEqual(s.page, "settings")
            finally:
                db.close()
