"""Descriptor-relative operations with no replacement and an indexed recycle bin."""
import ctypes
import errno
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import stat
import time

BIN = ".selroti-recycle"


def check_name(name):
    if (not name.strip() or not name.isprintable() or Path(name).name != name
            or name in (".", "..") or name.casefold() == BIN):
        raise ValueError("Choose a single file or folder name.")
    return name


def rename(src, name, dst, target):
    # Android and Linux support RENAME_NOREPLACE. Never fall back to overwriting.
    fn = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if not fn:
        raise ValueError("This device lacks safe moves.")
    if fn(src, os.fsencode(name), dst, os.fsencode(target), 1):
        code = ctypes.get_errno()
        if code == errno.EXDEV:
            raise ValueError("Use Copy between storage volumes. The original stays in place.")
        raise OSError(code, os.strerror(code), target)


def inspect(fd, name, previous=None):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise ValueError("Links and special files are blocked.")
    if previous and (not os.path.samestat(info, previous) or info.st_ctime_ns != previous.st_ctime_ns):
        raise ValueError("Selection changed. Refresh and try again.")
    return info


def copy_entry(src, name, dst, target, info):
    if stat.S_ISDIR(info.st_mode):
        flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
        source = os.open(name, flags, dir_fd=src)
        try:
            os.mkdir(target, 0o700, dir_fd=dst)
            child = os.open(target, flags, dir_fd=dst)
            try:
                with os.scandir(source) as entries:
                    for item in entries:
                        copy_entry(source, item.name, child, item.name, inspect(source, item.name))
            finally:
                os.close(child)
        finally:
            os.close(source)
    else:
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src), "rb") as inp:
            if not os.path.samestat(info, os.fstat(inp.fileno())):
                raise ValueError("Source changed.")
            with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                                   0o600 | (info.st_mode & 0o100), dir_fd=dst), "wb") as out:
                shutil.copyfileobj(inp, out, 262144)


def guard(access, path):
    check_name(path.name)
    if (access.level < access.required(path) or path in access.locations.values()
            or access.workspace.is_relative_to(path) or Path(__file__).resolve().is_relative_to(path)):
        raise PermissionError("Locked or reserved location. Check file write access.")


def bin_path(access, original):
    root = access.shared if access.root(original) == access.shared else access.home
    return root / BIN


def index(access):
    db = sqlite3.connect(access.workspace.parent / "recycle.sqlite3")
    db.execute("CREATE TABLE IF NOT EXISTS bin (token TEXT PRIMARY KEY,path TEXT,at INTEGER,dev INTEGER,ino INTEGER)")
    return db


def records(access):
    db = index(access)
    try:
        return [(key, Path(path), at, dev, ino) for key, path, at, dev, ino in
                db.execute("SELECT * FROM bin ORDER BY at DESC")]
    finally:
        db.close()


def recycle(access, src, path, info):
    folder = bin_path(access, path)
    with access.directory(folder.parent) as parent:
        try:
            os.mkdir(BIN, 0o700, dir_fd=parent)
        except FileExistsError:
            pass
    with access.directory(folder) as dst:
        key = secrets.token_hex(16)
        db = index(access)
        try:
            # Record the recovery path before moving the only copy.
            with db:
                record = (key, path, int(time.time()), info.st_dev, info.st_ino)
                db.execute("INSERT INTO bin VALUES (?,?,?,?,?)",
                           (key, str(path), *record[2:]))
            try:
                rename(src, path.name, dst, key)
            except (OSError, ValueError):
                with db:
                    db.execute("DELETE FROM bin WHERE token=?", (key,))
                raise
            return record, inspect(dst, key)
        finally:
            db.close()


def recover(access, record, erase=False, expected=None):
    key, path, _, dev, ino = record
    guard(access, path)
    check_name(key)
    with access.directory(bin_path(access, path)) as src:
        info = inspect(src, key, expected)
        if expected is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                                     or info.st_size != expected.st_size):
            raise ValueError("Recycled file changed.")
        if (info.st_dev, info.st_ino) != (dev, ino):
            raise ValueError("Bin item changed. Operation blocked.")
        if erase:
            if stat.S_ISDIR(info.st_mode):
                if not shutil.rmtree.avoids_symlink_attacks:
                    raise ValueError("Secure folder removal unavailable.")
                shutil.rmtree(key, dir_fd=src)
            else:
                os.unlink(key, dir_fd=src)
        else:
            with access.directory(path.parent) as dst:
                rename(src, key, dst, path.name)
    db = index(access)
    try:
        with db:
            db.execute("DELETE FROM bin WHERE token=?", (key,))
    finally:
        db.close()


def check_tree(access, path):
    """A normal directory must not serve as a bypass for protected children."""
    pending = [path]
    while pending:
        parent = pending.pop()
        with access.directory(parent) as fd, os.scandir(fd) as entries:
            for entry in entries:
                child = parent / entry.name
                guard(access, child)
                if entry.is_dir(follow_symlinks=False):
                    pending.append(child)


def apply(access, action, items, dest):
    selected = {p for p,_ in items}
    if any(selected.intersection(p.parents) for p in selected):
        raise ValueError("Select the parent folder or its contents separately.")
    if action == "New folder":
        guard(access, dest)
        with access.directory(dest.parent) as dst:
            os.mkdir(dest.name, 0o700, dir_fd=dst)
        return
    from .progress import step
    for index,(path,previous) in enumerate(items,1):
        step(f"{action} · item {index} of {len(items)}")
        guard(access, path)
        with access.directory(path.parent) as src:
            info = inspect(src, path.name, previous)
            if stat.S_ISDIR(info.st_mode) and access.level < 2:
                check_tree(access, path)
            if action == "Recycle":
                recycle(access, src, path, info)
                continue
            target = dest if action == "Rename" else dest / path.name
            guard(access, target)
            if target.is_relative_to(path):
                raise ValueError("Choose a destination outside the source.")
            with access.directory(target.parent) as dst:
                if action == "Copy":
                    tmp = ".copy-" + secrets.token_hex(16)
                    try:
                        copy_entry(src, path.name, dst, tmp, info)
                        rename(dst, tmp, dst, target.name)
                    except Exception:
                        if stat.S_ISDIR(info.st_mode):
                            shutil.rmtree(tmp, dir_fd=dst, ignore_errors=True)
                        else:
                            try:
                                os.unlink(tmp, dir_fd=dst)
                            except FileNotFoundError:
                                pass
                        raise
                elif action in ("Rename", "Move"):
                    rename(src, path.name, dst, target.name)
                else:
                    raise ValueError("Unknown action.")
