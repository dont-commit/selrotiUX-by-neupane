"""Single-directory capability. No remote path reaches a shell or a renderer."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time

from ..visibility import classify
from ..shortcuts import ROOT

MAX_READ = 256 * 1024
MAX_WRITE = 128 * 1024
SOURCE = set("py pyw pyx sh bash zsh fish js jsx mjs cjs ts tsx html htm css scss vue svelte "
             "rs go java kt kts swift c cc cpp h hpp rb php lua pl dart r sql md rst txt "
             "toml ini json yaml yml xml gradle properties scala zig ex exs cs asm".split())
PRIVATE = re.compile(r"(^|[._ -])(credentials?|passwords?|secrets?|tokens?|keys?|private|auth|"
                     r"service[-_]?account|id_rsa|id_ed25519|env|api[-_]?key|keystore)([._ -]|$)", re.I)


class Problem(ValueError):
    pass


def safe(name, folder):
    lower = name.casefold()
    if (not name or name.strip() != name or not name.isprintable() or len(name)>180
            or "/" in name or "\\" in name or PRIVATE.search(name)
            or classify(name, folder, is_project=True) or lower in {"android", "lost+found", "proc", "storage"}):
        return False
    return folder or lower.rsplit(".", 1)[-1] in SOURCE or lower in {"makefile", "dockerfile", "license", "readme"}


def overlapping(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


def active(projects, root):
    """Fail closed for running linked projects or a scheduled working tree."""
    try:
        with closing(sqlite3.connect(projects.lib.index.as_uri()+"?mode=ro", uri=True, timeout=.2)) as db:
            for key, path in db.execute("SELECT project,path FROM linked_roots"):
                if overlapping(root, Path(path)):
                    state = projects.lib.display_status(key)
                    if any(state.get(k) for k in ("pid", "starting", "error")):
                        return True
        path = projects.automation.store.path
        if path.exists():
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=.2)) as db:
                for body, in db.execute("SELECT body FROM routines JOIN schedules ON routine=routines.id WHERE state='active'"):
                    if overlapping(root, Path(json.loads(body)["folder"])):
                        return True
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        return True
    return False


def revision(data, meta):
    return sha256(repr((meta.st_dev, meta.st_ino, meta.st_ctime_ns)).encode() + data).hexdigest()


def changes(old, new):
    # Linear common-prefix/suffix comparison. Include every changed line exactly once.
    a, b = old.splitlines(True), new.splitlines(True)
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    while min(len(a), len(b)) > start and a[-1] == b[-1]:
        a.pop()
        b.pop()
    def visible(line):
        # Escape invisible characters so the phone never hides a change.
        return json.dumps(line, ensure_ascii=True)[1:-1]
    if len(a)+len(b)-2*start > 300:
        raise Problem("Edit fewer lines at once for phone review.")
    diff = [("- ", visible(x)) for x in a[start:]] + [("+ ", visible(x)) for x in b[start:]]
    if sum(len(x) for _, x in diff) > 16000:
        raise Problem("Change a smaller section for phone review.")
    return start+1, diff


@dataclass(frozen=True)
class Request:
    key: str
    name: str
    version: str
    content: bytes
    preview: tuple
    expires: float


class Workspace:
    def __init__(self, access, root, busy):
        self.access, self.root, self.busy = access, root, busy
        if (root == access.home or not root.is_relative_to(access.home)
                or access.required(root) != 1 or overlapping(ROOT, root)
                or overlapping(root, access.workspace.parent)
                or not all(safe(n, True) for n in root.relative_to(access.home).parts)):
            raise Problem("Choose a normal project folder under Termux Home.")
        with access.directory(root) as fd:
            self.identity = os.fstat(fd)
        self.key = secrets.token_urlsafe(24)
        self.editing = False
        self.pending = self.undo = None
        self.result = {}

    def path(self, name, folder=False):
        if folder and name == "":
            return self.root
        if not isinstance(name, str) or not name or len(name)>1024:
            raise Problem("Invalid path.")
        parts = name.split("/")
        if len(parts)>24 or not all(safe(n, folder or i<len(parts)-1) for i,n in enumerate(parts)):
            raise Problem("This item is outside the shared file types.")
        path = self.root.joinpath(*parts)
        if self.access.required(path) != 1:
            raise Problem("Protected item.")
        return path

    @contextmanager
    def directory(self, path):
        # Walk below the verified root descriptor, even if ancestors are renamed.
        with self.access.directory(self.root) as root:
            if not os.path.samestat(os.fstat(root), self.identity):
                raise Problem("Shared folder changed. Share it again.")
            fd = os.dup(root)
            try:
                for part in path.relative_to(self.root).parts:
                    child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    os.close(fd)
                    fd = child
                    if os.fstat(fd).st_dev != self.identity.st_dev:
                        raise Problem("Another volume is outside this share.")
                yield fd
            finally:
                os.close(fd)

    def listing(self, name):
        path = self.path(name, True)
        rows = []
        with self.directory(path) as fd, os.scandir(fd) as entries:
            for i, entry in enumerate(entries):
                if i >= 4096:
                    raise Problem("Choose a smaller folder on the phone.")
                folder = entry.is_dir(follow_symlinks=False)
                if not safe(entry.name, folder):
                    continue
                info = entry.stat(follow_symlinks=False)
                if not folder and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_READ):
                    continue
                rows.append(dict(name=entry.name, folder=folder))
        rows.sort(key=lambda item: (not item["folder"], item["name"].casefold()))
        return {"items":rows}

    def original(self, name):
        path = self.path(name)
        data, info = self.access.read(path, directory=self.directory)
        if info.st_nlink != 1 or info.st_dev != self.identity.st_dev or len(data)>MAX_READ or b"\0" in data:
            raise Problem("Only single-link text files up to 256 KiB are available.")
        try:
            return data.decode("utf-8"), info, revision(data, info)
        except UnicodeError:
            raise Problem("This file is not UTF-8 text.") from None

    def read(self, name):
        text, info, version = self.original(name)
        other = text.replace("\r\n", "")
        editable = info.st_size <= MAX_WRITE and "\r" not in other and not ("\r\n" in text and "\n" in other)
        return dict(text=text, version=version, editable=editable)

    def check_write(self):
        if self.access.level < 1 or self.busy():
            raise Problem("Enable normal writes and stop active projects or schedules first.")

    def unlock(self):
        self.check_write()
        self.editing = True

    def propose(self, name, version, text):
        if not self.editing or self.pending or not isinstance(text, str):
            raise Problem("Check editing permission and pending requests on your phone.")
        self.check_write()
        old, info, actual = self.original(name)
        if actual != version:
            raise Problem("File changed on the phone. Reopen it before editing.")
        other = old.replace("\r\n", "")
        if (info.st_size > MAX_WRITE or "\r" in other or ("\r\n" in old and "\n" in other)
                or "\r" in text or "\0" in text):
            raise Problem("Use a text file up to 128 KiB with consistent line endings.")
        if "\r\n" in old:
            text = text.replace("\n", "\r\n")
        raw = text.encode()
        if raw == old.encode() or len(raw)>MAX_WRITE:
            raise Problem("Make a change and keep the file within 128 KiB.")
        key = secrets.token_urlsafe(20)
        self.pending = Request(key, name, actual, raw, changes(old, text), time.monotonic()+120)
        self.result = dict(id=key, status="waiting")
        return key

    def expire(self):
        if self.pending and (time.monotonic() >= self.pending.expires or self.access.level < 1):
            self.pending = None
            self.result["status"] = "expired"
        if self.access.level < 1:
            self.editing = False

    def decide(self, key, approve):
        self.expire()
        req = self.pending
        if not req or req.key != key:
            raise Problem("Review expired.")
        self.pending = None
        self.result["status"] = "declined"
        if not approve:
            return
        self.result["status"] = "conflict"
        self.check_write()
        old, info, actual = self.original(req.name)
        if actual != req.version or not self.editing:
            raise Problem("File changed. Nothing saved.")
        self.access.save(self.path(req.name), req.content, info, directory=self.directory)
        self.undo = None
        latest, _, new_version = self.original(req.name)
        if latest.encode() != req.content:
            raise Problem("The file changed again. Check it on your phone.")
        self.undo = (req.name, new_version, old.encode())
        self.result.update(status="saved", version=new_version)

    def restore(self):
        if not self.undo or self.pending:
            raise Problem("Undo unavailable.")
        self.check_write()
        name, expected, old = self.undo
        _, info, actual = self.original(name)
        if actual != expected:
            raise Problem("File changed. Undo stopped.")
        self.access.save(self.path(name), old, info, directory=self.directory)
        self.undo = None
        self.result["status"] = "undone"

    def summary(self):
        self.expire()
        return dict(name=self.root.name, key=self.key, editing=self.editing, result=self.result.copy())

    def request(self, op, data):
        if not isinstance(data, dict) or data.get("key") != self.key:
            raise Problem("Folder access ended.")
        path = data.get("path")
        if op == "/list":
            return self.listing(path)
        if op == "/read":
            return self.read(path)
        if op == "/propose":
            return {"id":self.propose(path, data.get("version"), data.get("text"))}
        if op == "/cancel" and self.pending and data.get("id") == self.pending.key:
            self.decide(self.pending.key, False)
            return {}
        raise Problem("Request unavailable.")
