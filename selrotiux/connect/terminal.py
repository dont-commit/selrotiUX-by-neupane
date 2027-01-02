"""Single-use, phone-approved terminal. Only the owning WebSocket receives output."""
from http.cookies import SimpleCookie
import os
from pathlib import Path
import secrets
import select
import shutil
import signal
import struct
import time

from ..imports import clean_env
from ..terminal import Pty
from .wsproto import ConnectionType, WSConnection, events
from .wsproto.utilities import ProtocolError


def open_shell():
    bash = shutil.which("bash")
    if not bash:
        raise ValueError("Install Bash in Termux first.")
    shell = Pty("Local Connect")
    home = Path.home()
    try:
        env = dict(clean_env(), TERM="xterm-256color", HISTFILE=os.devnull,
                   PS1=r"\w $ ", PWD=str(home))
        shell.spawn(home, [bash, "--noprofile", "--norc", "-i"], env)
        return shell
    except Exception:
        shell.close()
        raise


def close_shell(shell):
    # The PTY helper starts a new session. Only signal its own session groups.
    with shell.lock:
        shell.closed.set()
        shell.pending.clear()
        shell.output.clear()
        proc = shell.proc
        if proc and proc.poll() is None:
            groups = {proc.pid}
            try:
                groups.add(os.tcgetpgrp(shell.master))
            except (TypeError, OSError):
                pass
            for group in sorted(groups, reverse=True):
                try:
                    if group > 1 and os.getsid(group) == proc.pid:
                        os.killpg(group, signal.SIGHUP)
                except OSError:
                    pass
    shell.close()


class Remote:
    """Transitions run under Server.lock. A lost connection consumes the grant."""
    def __init__(self, clock):
        self.clock = clock
        self.ticket = secrets.token_urlsafe(32)
        self.phase = "ticket"
        self.deadline = clock() + 15
        self.hold = self.shell = None

    def check(self, phase):
        if self.phase != phase or self.clock() >= self.deadline:
            raise ValueError("Terminal request ended.")

    def attach(self, ticket):
        self.check("ticket")
        if not secrets.compare_digest(self.ticket, ticket):
            raise ValueError("Invalid terminal ticket.")
        self.ticket = ""
        self.phase = "waiting"
        self.deadline = self.clock() + 60

    def arm(self, frame):
        if self.phase == "waiting" and frame:
            self.hold = (frame, self.clock())

    def approve(self, frame):
        self.check("waiting")
        hold, self.hold = self.hold, None
        if not hold or hold[0] != frame or not 5 <= self.clock()-hold[1] <= 8:
            raise ValueError("Hold continuously for five seconds to open the terminal.")
        self.start(self.clock() + 900)

    def start(self, deadline):
        self.check("waiting")
        if deadline <= self.clock():
            raise ValueError("Access expired.")
        self.shell = open_shell()
        self.phase = "live"
        self.deadline = deadline

    def input(self, data):
        self.check("live")
        if not 0 < len(data) <= 16384:
            raise ValueError("Input too large.")
        self.shell.send(data)

    def close(self):
        self.phase = "closed"
        self.ticket = ""
        self.hold = None
        shell, self.shell = self.shell, None
        if shell:
            close_shell(shell)


def authorize(pair, host, peer, headers):
    from .core import allows
    jar = SimpleCookie(headers.get("cookie", ""))
    token = jar["__Host-selroti"].value if "__Host-selroti" in jar else ""
    if (headers.get("host") != host or headers.get("origin") != "https://" + host
            or headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or peer != pair.peer or not pair.valid(token) or pair.workspace
            or not allows(pair, "terminal")
            or not pair.remote or pair.remote.phase != "ticket"):
        raise ValueError("Unauthorized WebSocket.")
    pair.check_grant()
    return token


def stream(server, conn, peer, headers, request):
    with server.lock:
        server.check()
        pair = server.pair
        sid = authorize(pair, pair.host or server.host, peer, headers)
        remote = pair.remote
    ws = WSConnection(ConnectionType.SERVER)
    try:
        ws.initiate_upgrade_connection(list(request.headers), request.target)
        if not isinstance(next(ws.events(), None), events.Request):
            return
        conn.settimeout(.75)
        conn.sendall(ws.send(events.AcceptConnection()))
        exchange(server, pair, remote, sid, ws, conn)
    except (OSError, ValueError, TypeError, ProtocolError, RecursionError):
        pass


def exchange(server, pair, remote, sid, ws, conn):
    attached = started = False
    offset = acknowledged = 0
    idle = .035
    deadline = time.monotonic() + 5
    last_ping = time.monotonic()
    nonce = secrets.token_bytes(16)
    message = bytearray()

    def verify():
        server.check()
        if pair.remote is not remote or not pair.valid(sid) or remote.clock() >= remote.deadline:
            raise ValueError("Revoked")

    def send(event):
        conn.sendall(ws.send(event))

    try:
        while time.monotonic() < deadline:
            with server.lock:
                verify()
                if attached and remote.phase == "live":
                    if not started:
                        send(events.BytesMessage(data=b"!" + nonce))
                        started = True
                    if offset-acknowledged < 32768:
                        end, data = remote.shell.snapshot(offset, 8192)
                        if end != offset + len(data):
                            # Never silently drop output when the client falls behind.
                            return
                        if data:
                            idle = .035
                            send(events.BytesMessage(data=b">"+data))
                            offset = end
                        elif remote.shell.closed.is_set():
                            send(events.CloseConnection(code=1000, reason="Shell exited"))
                            return
                now = time.monotonic()
                if attached and now-last_ping >= 3:
                    send(events.Ping(payload=b"live"))
                    last_ping = now

            if not conn.pending() and not select.select([conn], [], [], idle if started else .15)[0]:
                idle = min(.25, idle * 1.6)
                continue
            chunk = conn.recv(8192)
            if not chunk:
                return
            ws.receive_data(chunk)
            for event in ws.events():
                with server.lock:
                    verify()
                    if isinstance(event, events.CloseConnection):
                        return
                    if isinstance(event, events.Pong):
                        if attached and event.payload == b"live":
                            deadline = time.monotonic()+10
                        continue
                    if not isinstance(event, events.BytesMessage):
                        return
                    message.extend(event.data)
                    if len(message) > 16401:
                        return
                    if not event.message_finished:
                        continue
                    data = bytes(message)
                    message.clear()
                    if not attached:
                        remote.attach(data.decode("ascii"))
                        attached = True
                        deadline = time.monotonic()+10
                        if pair.visit:
                            pair.check_grant()
                            pair.registry.record(pair.key, "Terminal · Always Connected")
                            remote.start(pair.visit.until)
                        else:
                            send(events.TextMessage(data="waiting"))
                        continue
                    if not started or not secrets.compare_digest(data[:16], nonce):
                        return
                    remote.check("live")
                    kind, payload = data[16:17], data[17:]
                    if kind == b"I":
                        pair.check_grant()
                        idle = .035
                        remote.input(payload)
                        pair.valid(sid, touch=True)
                    elif kind == b"R" and len(payload)==4:
                        pair.check_grant()
                        remote.shell.resize(*struct.unpack("!HH", payload))
                    elif kind == b"A" and len(payload)==4:
                        acknowledged += struct.unpack("!I",payload)[0]
                        if acknowledged > offset:
                            return
                    else:
                        return
    finally:
        with server.lock:
            if attached and pair.remote is remote:
                pair.end_terminal()
