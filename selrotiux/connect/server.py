"""Bounded, single-request TLS connections. No generic dispatch into Android."""
from http.cookies import CookieError, SimpleCookie
import json
import secrets
from pathlib import Path
import socket
import ssl
import threading
import time

from . import h11, platform, trust, discovery
from .auth import Pairing
from .views import snapshot
from . import core
from .core import WORK

ASSETS = {"/": ("connect.html", "text/html"), "/connect.js": ("connect.js", "text/javascript"),
          "/connect.css": ("connect.css", "text/css")}
ASSETS.update({"/trust.js": ("trust.js", "text/javascript"), "/remote.js": ("remote.js", "text/javascript"),
               "/remote.css": ("remote.css", "text/css")})
for asset in ("xterm.js", "xterm.css", "console.js", "console.css"):
    ASSETS["/"+asset] = (asset, "text/javascript" if asset.endswith(".js") else "text/css")
ASSETS["/selroti.png"] = ("selroti.png", "image/png")
ASSETS["/console"] = ("console.html", "text/html")
ASSETS["/app"] = ("desktop.html","text/html")
for asset in ("desktop.js","desktop.css","activity.js","activity.css","sheets.js","navigation.js","gestures.js","studio.js",
              "motion.js","shell.js","terminal.js","style.css","workspace.css","components.css",
              "sheets.css","surfaces.css","motion.css","updates.css","files.css","ai.css","git.css",
              "automation.css","doctor.css","services.css","studio.css","terminal.css"):
    ASSETS["/"+asset] = (asset,"text/javascript" if asset.endswith(".js") else "text/css")
COOKIE = "__Host-selroti"
PORT = 8742


def cookie(token):
    return f"{COOKIE}={token}; Secure; HttpOnly; SameSite=Strict; Path=/"


def unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate JSON field.")
    return data


def reject_constant(_):
    raise ValueError("Invalid JSON number.")


def route(pair, host, peer, method, path, headers, raw, data):
    if (method != "POST" or headers.get("host") != host or headers.get("origin") != "https://" + host
            or headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or headers.get("x-connect") != "1" or headers.get("content-type") != "application/json"):
        raise ValueError
    jar = SimpleCookie(headers.get("cookie", ""))
    token = jar[COOKIE].value if COOKIE in jar else ""
    if path not in ("/propose","/app-event") and len(raw)>4096:
        raise ValueError
    body = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields, parse_constant=reject_constant)
    if not isinstance(body, dict):
        raise ValueError
    if path == "/pair" and isinstance(body, dict) and isinstance(body.get("code"), str):
        ticket, match = pair.request(body["code"], peer, host, body.get("key", ""))
        return {"match": match, "proof": pair.proof}, cookie(ticket)
    if path in ("/challenge", "/resume") and isinstance(body, dict):
        if (path == "/resume") != ("challenge" in body):
            raise ValueError
        challenge = pair.authenticate(host,peer,body)
        return ({"challenge":challenge}, "") if challenge else ({"csrf":pair.csrf}, cookie(pair.sid))
    if pair.host and pair.host != host:
        raise ValueError
    if (path not in WORK and path not in ("/claim","/app-event") and body != {}) or peer != pair.peer or pair.expired():
        raise ValueError
    if path == "/claim" and isinstance(body, dict):
        if pair.state == "pending" and ticket_matches(pair, token):
            return {"waiting": True}, ""
        sid = pair.claim(token, body.get("signature", ""))
        return {"csrf": pair.csrf}, cookie(sid)
    if not pair.valid(token):
        raise ValueError
    pair.check_grant()
    if path == "/view":
        return {**core.overview(pair,data), "csrf":pair.csrf}, ""
    if not secrets.compare_digest(headers.get("x-csrf", ""), pair.csrf):
        raise ValueError
    if path in WORK or path in ("/request-terminal","/request-app","/app-event"):
        result = core.perform(pair,path,body)
        touch = path == "/app-event" and body.get("op") in ("event","input") and not str(body.get("url","")).endswith("/pulse")
        if not pair.valid(token,touch=touch):
            raise ValueError
        return result, ""
    if path == "/logout":
        pair.close()
        return {}, cookie("") + "; Max-Age=0"
    if path == "/active":
        pair.valid(token, touch=True)
        return {}, ""
    raise ValueError


def ticket_matches(pair, token):
    return secrets.compare_digest(token, pair.ticket)


def receive(conn, wire, deadline):
    request, body = None, bytearray()
    while True:
        event = wire.next_event()
        if event is h11.NEED_DATA:
            conn.settimeout(max(.01, deadline - time.monotonic()))
            chunk = conn.recv(4096)
            if not chunk or time.monotonic() >= deadline:
                raise ValueError
            wire.receive_data(chunk)
        elif isinstance(event, h11.Request):
            if request or event.http_version != b"1.1":
                raise ValueError
            request = event
        elif isinstance(event, h11.Data):
            body.extend(event.data)
            limit = {b"/app-event": 512000, b"/propose": 786432, b"/list":4096, b"/read":4096}.get(request.target, 512)
            if len(body) > limit:
                raise ValueError
        elif isinstance(event, h11.EndOfMessage) and request and not event.headers:
            if wire.trailing_data[0]:
                raise ValueError
            return request, bytes(body)
        else:
            raise ValueError


def respond(conn, wire, status, body, mime="application/json", setting="", terminal_host=None, desktop=False):
    # The bundled xterm renderer creates its own dimension and palette styles.
    styles = "'self' 'unsafe-inline'" if terminal_host or desktop else "'self'"
    sources = "'self' wss://" + terminal_host if terminal_host else "'self'"
    extra = "img-src 'self' data:; frame-src 'self'; " if desktop else "img-src 'self'; "
    headers = [("content-type", mime if mime == "image/png" else mime + "; charset=utf-8"), ("content-length", str(len(body))),
               ("connection", "close"), ("cache-control", "no-store"), ("referrer-policy", "no-referrer"),
               ("x-content-type-options", "nosniff"), ("cross-origin-resource-policy", "same-origin"),
               ("cross-origin-opener-policy", "same-origin"), ("x-frame-options", "DENY"),
               ("permissions-policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=(), display-capture=()"),
               ("content-security-policy", f"default-src 'none'; script-src 'self'; style-src {styles}; "
                f"{extra}connect-src {sources}; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")]
    if setting:
        headers.append(("set-cookie", setting))
    conn.settimeout(.5)
    conn.sendall(wire.send(h11.Response(status_code=status, headers=headers)) +
                 wire.send(h11.Data(data=body)) + wire.send(h11.EndOfMessage()))


class Server:
    def __init__(self, network, root, library, info=None, mode="pair", lease=None, visit=None):
        self.network = network
        self.host = f"{network.ip}:{PORT}"
        self.lock = threading.RLock()
        self.done = threading.Event()
        self.slots = threading.BoundedSemaphore(8)
        self.clients = set()
        self.registry = trust.Registry(root)
        self.mode, self.lease = mode, lease
        self.visit = visit
        self.pair = Pairing(registry=self.registry, mode=mode, visit=visit)
        self.hosts = {self.host} if not info or network.ip == info.ip else set()
        self.alias = getattr(info, "name", "")
        if self.alias:
            self.hosts.add(f"{self.alias}:{PORT}")
        self.expires = getattr(info,"until",float("inf"))
        if not self.hosts or mode not in ("pair","trusted","background") or (mode=="background" and not lease):
            raise ValueError("No valid connection address.")
        self.data = None
        self.sampled = 0
        self.demand = threading.Event()
        self.reason = "Sharing stopped."
        self.pulse = platform.uptime()
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_3
        self.context.num_tickets = 0
        self.context.load_cert_chain(root / getattr(info, "leaf", "server.pem"), root / "server.key")
        self.listener = socket.socket()
        try:
            self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.listener.bind((network.ip, PORT))
            self.listener.listen(8)
            self.listener.settimeout(.3)
        except Exception:
            self.listener.close()
            raise
        if self.alias:
            discovery.start(self)
        threading.Thread(target=self.listen, daemon=True).start()
        threading.Thread(target=self.monitor, args=(library,), daemon=True).start()

    def monitor(self, library):
        # Sample only for authenticated, visible viewers. Coalesce concurrent
        # requests and discard late results when a session ends or rotates.
        while True:
            self.demand.wait()
            with self.lock:
                self.demand.clear()
                if self.done.is_set():
                    return
                sid = self.pair.sid
                if not sid or (self.data and platform.uptime()-self.sampled < 4):
                    continue
            try:
                data = snapshot(library)
            except Exception:
                self.stop("Unable to read phone statistics.")
                return
            with self.lock:
                if not self.done.is_set() and sid == self.pair.sid:
                    self.data, self.sampled = data, platform.uptime()

    def dashboard_data(self):
        if platform.uptime()-self.sampled > 15:
            self.data = None
        return self.data

    def check(self):
        visit = getattr(self, "visit", None)
        if (self.done.is_set() or (not visit and platform.uptime() - self.pulse > 2)
                or (visit and not visit())
                or time.time() >= getattr(self, "expires", float("inf"))
                or (getattr(self, "lease", None) and not self.lease())
                or platform.current() != self.network):
            raise OSError("Network or foreground changed")

    def listen(self):
        try:
            while not self.done.is_set():
                self.check()
                with self.lock:
                    if self.pair.expired():
                        if self.mode == "background":
                            self.data = None
                            self.pair = Pairing(registry=self.registry, mode=self.mode)
                        else:
                            self.stop("Pairing or session ended.")
                            break
                    elif self.visit and self.pair.state == "waiting":
                        if self.registry.lookup(self.visit.key,self.visit.host) != "Full":
                            self.stop("Browser access changed.")
                            break
                    elif self.pair.state == "viewer" and self.pair.key:
                        try:
                            self.pair.check_grant()
                        except ValueError:
                            self.stop("Browser access changed.")
                            break
                try:
                    raw, (peer, _) = self.listener.accept()
                except TimeoutError:
                    continue
                if not self.network.allows(peer) or not self.slots.acquire(False):
                    raw.close()
                    continue
                threading.Thread(target=self.handle, args=(raw, peer), daemon=True).start()
        except (OSError, ValueError):
            self.stop("Connection changed. Check Wi-Fi and start again.")
        finally:
            self.stop()

    def stop(self, reason="Sharing stopped."):
        with self.lock:
            if self.done.is_set():
                return
            self.reason = reason
            self.done.set()
            self.demand.set()
            self.data = None
            self.pair.close()
            self.listener.close()
            if getattr(self,"visit",None):
                self.visit.close()
            for conn in self.clients:
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def handle(self, raw, peer):
        conn = raw
        try:
            raw.settimeout(3)
            conn = self.context.wrap_socket(raw, server_side=True, do_handshake_on_connect=False)
            with self.lock:
                self.check()
                self.clients.add(conn)
            conn.do_handshake()
            wire = h11.Connection(h11.SERVER, max_incomplete_event_size=8192)
            req, body = receive(conn, wire, time.monotonic() + 3)
            try:
                headers = {k.decode("ascii"): v.decode("ascii") for k, v in req.headers}
                path, method = req.target.decode("ascii"), req.method.decode("ascii")
                host = headers.get("host")
                if len(headers) != len(req.headers) or host not in self.hosts:
                    raise ValueError
                if method == "GET" and path == "/terminal" and not body and not wire.trailing_data[0]:
                    from .terminal import stream
                    stream(self, conn, peer, headers, req)
                    return
                if method == "GET" and path in ASSETS and not body:
                    name, mime = ASSETS[path]
                    asset = (Path(__file__).parents[1] / "web" / name).read_bytes()
                    if path == "/" and self.pair.mode != "pair":
                        asset = asset.replace(b'<main>', b'<main data-trusted="true">', 1)
                    self.check()
                    respond(conn, wire, 200, asset, mime, terminal_host=host if path=="/console" else None, desktop=path=="/app")
                    return
                with self.lock:
                    self.check()
                    result, setting = route(self.pair, host, peer, method, path, headers, body, self.dashboard_data())
                    self.check()
                    if path in ("/claim", "/resume", "/logout"):
                        self.data = None
                    if path in ("/claim", "/resume", "/view") and self.pair.sid:
                        self.demand.set()
                    respond(conn, wire, 200, json.dumps(result).encode(), setting=setting)
            except (ValueError, TypeError, CookieError, RecursionError):
                respond(conn, wire, 403, b"{}")
        except (OSError, ValueError, h11.ProtocolError):
            pass
        finally:
            with self.lock:
                self.clients.discard(conn)
            conn.close()
            self.slots.release()
