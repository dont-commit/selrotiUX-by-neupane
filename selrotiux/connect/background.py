"""Explicit, single-network dashboard lease. Never starts at boot."""
from functools import lru_cache
from pathlib import Path
import os
import secrets
import shlex
import subprocess
import sys
import threading
import time

from . import identity, platform, trust

HOURS = 8


def running(root):
    if not (root / "server.key").is_file():
        return False
    import fcntl
    with (root / "server.key").open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def stop(root):
    for marker in root.glob("lease-????????????????"):
        marker.unlink(missing_ok=True)
    until = time.monotonic()+5
    while running(root):
        if time.monotonic() >= until:
            raise ValueError("Still stopping. Try again shortly.")
        time.sleep(.05)


def start(root, base):
    if running(root) or not trust.Registry(root).devices():
        raise ValueError("Check trusted browsers and stop any active connection.")
    network = platform.current()
    marker = root / ("lease-" + secrets.token_hex(8))
    marker.touch(mode=0o600, exist_ok=False)
    try:
        worker = subprocess.Popen([sys.executable, "-m", "selrotiux.connect.background",
                                   str(marker), str(base), network.ip, network.mask, str(network.net_id)],
                                  cwd=Path(__file__).resolve().parents[2], start_new_session=True,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until = time.monotonic() + 9
        while time.monotonic() < until and worker.poll() is None:
            if marker.stat().st_size and running(root):
                threading.Thread(target=worker.wait,daemon=True).start()
                return "Trusted viewers can reconnect on this Wi-Fi for up to eight hours."
            time.sleep(.1)
        raise ValueError("Check Termux:API notifications, Wi-Fi and port 8742.")
    except Exception:
        marker.unlink(missing_ok=True)
        raise


@lru_cache(maxsize=1)
def selected(path, revision):
    # Updates replace the state file atomically. Reparse only when it changes.
    import json
    return json.loads(path.read_bytes())["versions"][0]["slot"]


def active_version(slot):
    # Older supervisors cannot signal newer background workers on rollback.
    # Require the signed slot that started this worker to remain selected.
    if slot.parent.name != "slots" or slot.parent.parent.name != ".updates":
        return True
    try:
        path = slot.parent.parent / "state.json"
        info = path.stat()
        return selected(path, (info.st_ino, info.st_mtime_ns, info.st_size)) == slot.name
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return False


def serve(marker, base, network):
    import fcntl
    from .server import Server
    from ..engine import Library
    root = marker.parent
    notification = "selroti-connect-" + marker.name[6:]
    with (root / "server.key").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        server = None
        try:
            info = identity.inspect(root)
            if (platform.current()!=network or not marker.exists() or not trust.Registry(root).devices()):
                return
            subprocess.run(["termux-notification", "--id", notification, "--ongoing",
                            "--title", "selrotiUX · Local Connect",
                            "--content", "Trusted browsers can view phone statistics · up to 8 hours",
                            "--button1", "Stop sharing", "--button1-action", "rm -f -- " + shlex.quote(str(marker))],
                           check=True, timeout=4)
            clock = lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
            deadline = clock()+HOURS*3600
            slot = Path(__file__).resolve().parents[2]
            def lease():
                return marker.exists() and clock() < deadline and active_version(slot)
            if not lease():
                return
            server = Server(network,root,Library(base),info,"background",lease)
            with marker.open("r+") as state:
                state.write(str(int(time.time()+HOURS*3600)))
            while not server.done.wait(.4):
                server.pulse = platform.uptime()
        finally:
            if server:
                server.stop()
            marker.unlink(missing_ok=True)
            subprocess.run(["termux-notification-remove",notification],timeout=3)


if __name__ == "__main__":
    os.umask(0o077)
    serve(Path(sys.argv[1]),Path(sys.argv[2]),platform.Network(sys.argv[3],sys.argv[4],int(sys.argv[5])))
