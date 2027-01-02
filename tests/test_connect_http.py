import json
import unittest
from selrotiux.connect.auth import Pairing
from selrotiux.connect.server import route


class Routes(unittest.TestCase):
    def setUp(self):
        self.p = Pairing()
        self.host = "10.23.1.17:8742"
        self.headers = {"host": self.host, "origin": "https://" + self.host,
                        "content-type": "application/json", "x-connect": "1"}

    def post(self, path, **data):
        return route(self.p, self.host, "peer", "POST", path, self.headers,
                     json.dumps(data).encode(), {"battery": 54})

    def test_origin(self):
        for key in ("host", "origin", "x-connect", "content-type"):
            value = self.headers.pop(key)
            with self.assertRaises(ValueError):
                self.post("/pair", code=self.p.code)
            self.headers[key] = value
        self.assertEqual(self.p.state, "waiting")

    def test_phone_sets_one_time_permissions(self):
        from selrotiux.connect import core
        for level in ("Viewer","Workspace","Full"):
            self.setUp()
            match, cookie = self.post("/pair", code=self.p.code)
            self.headers["cookie"] = cookie.split(";")[0]
            if level == "Viewer":
                self.p.approve(match["match"])
            else:
                self.p.approve(match["match"], level=level)
            state, cookie = self.post("/claim", level="Full")
            self.headers.update({"cookie":cookie.split(";")[0],"x-csrf":state["csrf"]})
            self.assertEqual(self.post("/view")[0]["level"], level)
            self.assertEqual(core.allows(self.p,"workspace"), level!="Viewer")
            self.assertRaises(ValueError, self.post, "/request-app")
            self.assertEqual("ticket" in self.post("/request-terminal")[0], level=="Full")
            self.p.close()

    def test_access(self):
        self.assertRaises(ValueError, self.post, "/view")
        result, cookie = self.post("/pair", code=self.p.code)
        self.headers["cookie"] = cookie.split(";")[0]
        self.assertRaises(ValueError, self.post, "/view")
        self.p.approve(result["match"])
        state, cookie = self.post("/claim")
        self.assertRaises(ValueError, self.post, "/view")
        self.headers["cookie"] = cookie.split(";")[0]
        self.assertEqual(self.post("/view")[0]["data"], {"battery": 54})
        self.assertRaises(ValueError, self.post, "/terminal")
        self.assertRaises(ValueError, self.post, "/logout")
        self.headers["x-csrf"] = state["csrf"]
        self.post("/logout")
        self.assertRaises(ValueError, self.post, "/view")

    def test_origin_and_peer_binding(self):
        saved = self.headers["origin"]
        self.headers["origin"] = "https://other.invalid"
        self.assertRaises(ValueError, self.post, "/pair", code=self.p.code)
        self.headers["origin"] = saved
        result, cookie = self.post("/pair", code=self.p.code)
        self.assertIn("HttpOnly; SameSite=Strict", cookie)
        self.headers["cookie"] = cookie.split(";")[0]
        self.p.approve(result["match"])
        with self.assertRaises(ValueError):
            route(self.p, self.host, "different", "POST", "/claim", self.headers, b"{}", {})
        state, _ = self.post("/claim")
        self.assertTrue(state["csrf"])

    def test_workspace_requires_grant_and_csrf(self):
        from unittest.mock import Mock
        result, cookie = self.post("/pair", code=self.p.code)
        self.headers["cookie"] = cookie.split(";")[0]
        self.p.approve(result["match"])
        state, cookie = self.post("/claim")
        self.headers["cookie"] = cookie.split(";")[0]
        self.assertIsNone(self.post("/view")[0]["workspace"])
        self.assertRaises(ValueError, self.post, "/list")
        share = self.p.workspace = Mock()
        self.assertRaises(ValueError, self.post, "/propose", text="change")
        share.request.assert_not_called()
        self.headers["x-csrf"] = state["csrf"]
        for path in ("/save", "/approve", "/edit", "/delete", "/share"):
            self.assertRaises(ValueError, self.post, path)
        share.request.assert_not_called()
        self.p.workspace = None
        self.assertRaises(ValueError, self.post, "/read")
