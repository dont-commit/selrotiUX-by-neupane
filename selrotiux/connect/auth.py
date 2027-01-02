"""One pairing window. Caller serializes transitions under the server lock."""
import secrets
from . import platform, trust


class Pairing:
    def __init__(self, clock=platform.uptime, registry=None, mode="pair", visit=None):
        self.registry, self.mode = registry, mode
        if visit and (mode != "trusted" or not registry or not visit()):
            raise ValueError("Invalid Always Connected session.")
        self.visit = visit
        self.challenges = trust.Challenges(clock)
        self.key = self.host = self.proof = ""
        self.level = "Viewer"
        self.hold = None
        self.clock = clock
        self.deadline = clock() + (120 if mode == "pair" else 900)
        if visit:
            self.end = self.deadline = visit.until
        self.code = f"{secrets.randbelow(10**8):08}"
        self.state = "waiting"
        self.peer = self.match = self.ticket = self.sid = self.csrf = ""
        self.failures = {}
        self.workspace = self.remote = self.desktop = None

    def end_desktop(self):
        old, self.desktop = self.desktop, None
        if old:
            old.close()

    def end_terminal(self):
        old, self.remote = self.remote, None
        if old:
            old.close()

    def close(self):
        self.end_desktop()
        self.end_terminal()
        self.code = self.ticket = self.sid = self.csrf = self.match = ""
        self.workspace = None
        self.hold = None
        self.proof = ""
        self.challenges.pending.clear()
        self.state = "closed"

    def check_grant(self):
        """Check the current phone grant again at an authorization boundary."""
        if self.state != "viewer" or self.expired():
            raise ValueError("Browser session ended.")
        if not self.key and self.mode == "pair":
            return
        try:
            if not self.key or not self.registry:
                raise ValueError
            level = self.registry.lookup(self.key, self.host)
            if self.mode == "background":
                level = "Viewer"
            if self.visit and (level != "Full" or self.key != self.visit.key or self.host != self.visit.host):
                raise ValueError
            if level != self.level:
                raise ValueError
        except ValueError:
            self.close()
            raise ValueError("Browser access changed.") from None

    def expired(self):
        if self.desktop and self.desktop.expired():
            self.end_desktop()
        if self.remote and self.clock() >= self.remote.deadline:
            self.end_terminal()
        if self.clock() >= self.deadline or (self.visit and not self.visit()):
            self.close()
        return self.state == "closed"

    def request(self, code, peer, host="", key=""):
        if self.mode != "pair":
            raise ValueError
        if key != "":
            trust.key_id(key)
            if not self.registry:
                raise ValueError
        if self.expired() or self.state != "waiting" or self.failures.get(peer, 0) >= 3:
            raise ValueError
        if not secrets.compare_digest(code, self.code):
            self.failures[peer] = self.failures.get(peer, 0) + 1
            if sum(self.failures.values()) >= 5:
                self.close()
            raise ValueError
        self.peer, self.host, self.key = peer, host, key
        if key:
            self.proof = "selrotiUX-enroll-v1 https://" + host + " " + secrets.token_hex(32)
        self.code = ""
        self.ticket = secrets.token_urlsafe(32)
        self.match = f"{secrets.randbelow(10**6):06}"
        self.state = "pending"
        return self.ticket, self.match

    def arm(self, frame):
        if self.key and self.state == "pending" and frame:
            self.hold = (frame,self.clock())

    def approve(self, match, frame=None, *, level="Viewer"):
        # Only the local approval screen chooses a one-time capability ceiling.
        if level not in trust.LEVELS or (self.key and level != "Viewer"):
            raise ValueError("Choose a valid browser permission.")
        if self.key:
            hold, self.hold = self.hold, None
            if not hold or not frame or hold[0] != frame or not 5 <= self.clock()-hold[1] <= 8:
                raise ValueError("Hold for five seconds to trust this browser.")
        if self.expired() or self.state != "pending" or self.match != match:
            raise ValueError
        self.level = level
        self.state = "approved"

    def claim(self, ticket, signature=""):
        if self.expired() or self.state != "approved" or not secrets.compare_digest(ticket, self.ticket):
            raise ValueError
        if self.key:
            trust.verify(self.key, self.proof, signature)
            if self.expired():
                raise ValueError
            self.registry.enroll(self.key,self.host)
            self.level = "Viewer"
            self.mode = "trusted"
        return self.activate()

    def authenticate(self, host, peer, body):
        key = body.get("key")
        if self.expired() or not self.registry or self.mode == "pair":
            raise ValueError
        if self.visit and (key != self.visit.key or host != self.visit.host):
            raise ValueError
        if self.state != "waiting":
            if self.state != "viewer" or self.key != key or self.host != host:
                raise ValueError
            self.check_grant()
        level = self.registry.lookup(key,host)
        if self.visit and level != "Full":
            self.close()
            raise ValueError
        if "challenge" not in body:
            return self.challenges.issue(host,peer,key)
        self.challenges.consume(body["challenge"],host,peer,key,body.get("signature"))
        if self.expired() or self.registry.lookup(key,host) != level:
            raise ValueError
        self.registry.record(key, "Background view" if self.mode == "background" else "Connected")
        self.end_desktop()
        self.end_terminal()
        self.workspace = None
        self.peer, self.host, self.key = peer,host,key
        self.level = "Viewer" if self.mode == "background" else level
        self.activate()
        return None

    def activate(self):
        self.state = "viewer"
        self.code = self.proof = ""
        self.challenges.pending.clear()
        self.ticket = ""
        self.sid = secrets.token_urlsafe(32)
        self.csrf = secrets.token_urlsafe(32)
        # Reauthentication rotates credentials, never the absolute sharing limit.
        now = self.clock()
        if not hasattr(self, "end"):
            self.end = now + 7200
        self.deadline = self.end if self.visit else min(self.end, now + 900)
        return self.sid

    def valid(self, sid, touch=False):
        if self.expired() or self.state != "viewer" or not secrets.compare_digest(sid, self.sid):
            return False
        if touch and not self.visit:
            self.deadline = min(self.end, self.clock() + 900)
        return True
