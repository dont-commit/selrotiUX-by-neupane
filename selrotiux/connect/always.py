"""One phone-authorized, time-bounded grant for a single saved Full profile."""
from pathlib import Path
import secrets
import shlex
import subprocess
import threading

from . import background, platform, trust


class Visit:
    def __init__(self, root, key, host, directory):
        self.key, self.host, self.directory = key, host, directory
        self.root = root
        self.hold = self.lock = None
        self.until = 0
        nonce = secrets.token_hex(8)
        self.marker = root / ("lease-" + nonce)
        self.notification = "selroti-full-" + nonce

    def arm(self, frame):
        self.hold = frame, platform.uptime()

    def validate(self, frame):
        hold, self.hold = self.hold, None
        if (self.until or not hold or not frame or frame != hold[0]
                or not 5 <= platform.uptime()-hold[1] <= 8):
            raise ValueError("Hold continuously for five seconds on the phone.")
        self.check_level()

    def check_level(self):
        if trust.Registry(self.root).lookup(self.key, self.host) != "Full":
            raise ValueError("Choose a trusted browser with Full access.")

    def start(self, frame):
        self.validate(frame)
        import fcntl
        self.lock = (self.root / "server.key").open("rb")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.marker.touch(mode=0o600, exist_ok=False)
            stop = "rm -f -- " + shlex.quote(str(self.marker))
            subprocess.run(["termux-notification","--id",self.notification,"--ongoing",
                            "--title","selrotiUX · Always Connected",
                            "--content","Full Termux access while locked · up to 8 hours",
                            "--button1","Stop sharing","--button1-action",stop,"--on-delete",stop],
                           check=True, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.check_level()
            trust.Registry(self.root).record(self.key, "Always Connected · 8 hours")
            self.until = platform.uptime() + 8*3600
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            self.close()
            raise ValueError("Check Full access and Termux:API notifications. Stop other sharing first.") from exc

    def __call__(self):
        return (platform.uptime() < self.until and self.marker.is_file()
                and background.active_version(Path(__file__).resolve().parents[2]))

    def close(self):
        self.until = 0
        if not self.lock:
            return
        try:
            self.marker.unlink(missing_ok=True)
        except OSError:
            pass
        finally:
            self.lock.close()
            self.lock = None

        def remove():
            try:
                subprocess.run(["termux-notification-remove", self.notification],timeout=4,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                pass
        threading.Thread(target=remove, daemon=True).start()
