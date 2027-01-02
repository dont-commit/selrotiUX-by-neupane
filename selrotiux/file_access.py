"""Termux file operations. Only known roots, never follow links below them."""
from contextlib import contextmanager
import os
from .shortcuts import ROOT as INSTALL_ROOT
from pathlib import Path
import secrets
import stat


class Access:
    level = 0

    def __init__(self, workspace, home=None, prefix=None, shared=None):
        self.home = (home or Path.home()).resolve()
        self.connect_keys = self.home / ".local/state/selrotiux-connect"
        self.system = (prefix or Path(os.environ.get("PREFIX", "/data/data/com.termux/files/usr"))).resolve()
        self.workspace = workspace.absolute()
        self.shared = shared or Path("/storage/emulated/0")
        self.locations = {"Termux Home": self.home, "Workspace": self.workspace,
                          "Shared storage": self.shared, "Downloads": self.shared / "Download",
                          "Termux system": self.system}

    def root(self, path):
        if path.is_relative_to(self.connect_keys):
            raise PermissionError("Private Local Connect keys.")
        if ".." not in path.parts:
            for root in (self.system, self.home, self.shared, self.workspace):
                if path.is_relative_to(root):
                    return root
        raise PermissionError("Outside Files locations.")

    def required(self, path):
        if path.is_relative_to(self.connect_keys):
            return 3
        root = self.root(path)
        if path.is_relative_to(self.workspace.parent) or any(p.casefold() == ".selroti-recycle" for p in path.parts):
            return 3
        if (root == self.system or any(p.startswith(".") for p in path.relative_to(root).parts)
                or path.is_relative_to(INSTALL_ROOT)
                or (root == self.shared and path != root and
                    path.relative_to(root).parts[0].casefold() == "android")):
            return 2
        return 1

    @contextmanager
    def directory(self, path):
        root = self.root(path)
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(root, flags)
        try:
            for name in path.relative_to(root).parts:
                child = os.open(name, flags, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd
        finally:
            os.close(fd)

    def read(self, path, limit=262144, *, directory=None):
        with (directory or self.directory)(path.parent) as parent:
            meta = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            if not stat.S_ISREG(meta.st_mode) or meta.st_size > limit:
                raise ValueError(f"Choose a regular file up to {limit // 1024} KiB.")
            with os.fdopen(os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                   dir_fd=parent), "rb") as stream:
                if not os.path.samestat(meta, os.fstat(stream.fileno())):
                    raise ValueError("File changed. Reopen it.")
                data = stream.read(limit + 1)
                if len(data) > limit:
                    raise ValueError("File is too large.")
                return data, meta

    def save(self, path, data, old, *, directory=None):
        if self.level < self.required(path) or self.required(path) > 2:
            raise PermissionError("Write access is locked.")
        if len(data) > 131072 or b"\0" in data:
            raise ValueError("Use text up to 128 KiB.")
        with (directory or self.directory)(path.parent) as parent:
            if old is None:
                with os.fdopen(os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                       0o600, dir_fd=parent), "wb") as out:
                    out.write(data)
                return
            if old.st_nlink != 1 or not stat.S_ISREG(old.st_mode):
                raise PermissionError("Files with multiple hard links cannot be edited.")
            tmp = ".selroti-" + secrets.token_hex(12)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
            try:
                with os.fdopen(fd, "wb") as out:
                    out.write(data)
                    os.fchmod(out.fileno(), old.st_mode & 0o777)
                now = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                if not os.path.samestat(old, now) or old.st_ctime_ns != now.st_ctime_ns or old.st_size != now.st_size:
                    raise ValueError("File changed since opening. Reopen before editing.")
                os.replace(tmp, path.name, src_dir_fd=parent, dst_dir_fd=parent)
            finally:
                try:
                    os.unlink(tmp, dir_fd=parent)
                except FileNotFoundError:
                    pass
