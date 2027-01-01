"""SQLite checkpoints. Recovery is explicit and retains displaced files."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import re
import secrets
import sqlite3

from . import runner, storage

FILES = {"preferences.sqlite3": "preferences", "workspace/records/projects.sqlite3": "projects"}


def check(db, table):
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError("SQLite integrity check failed.")
    if table == "preferences":
        storage.read(db)
    else:
        db.execute("SELECT id, name, plan, trusted FROM projects LIMIT 1").fetchone()


def copy(source, dest, table):
    if not source.is_file() or source.is_symlink() or dest.exists() or dest.is_symlink():
        raise ValueError("Missing database or unsafe backup destination.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        check(src, table)
        with closing(sqlite3.connect(dest)) as target:
            src.backup(target)
            check(target, table)


def snapshots(profile):
    root = profile / "checkpoints"
    if not root.is_dir():
        return []
    return sorted((p.name for p in root.iterdir() if not p.is_symlink() and
                   re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{6}", p.name) and (p / "complete").is_file()), reverse=True)


def backup(profile, auto=False):
    profile = profile.absolute()
    today = datetime.now().strftime("%Y%m%d")
    previous = snapshots(profile)
    if auto and any(p.startswith(today) for p in previous):
        return
    name = datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    folder = profile / "checkpoints" / name
    folder.mkdir(mode=0o700, parents=True)
    for path, table in FILES.items():
        copy(profile / path, folder / path, table)
    (folder / "complete").touch()
    return name


def restore(profile, name):
    profile = profile.absolute()
    if name not in snapshots(profile):
        raise ValueError("Choose a complete checkpoint listed by --list-backups.")
    records = profile / "workspace/records"
    for folder in records.iterdir() if records.exists() else ():
        if folder.is_dir() and runner.state(folder).get("pid"):
            raise ValueError("Stop all projects first.")
    origin = profile / "checkpoints" / name
    saved = profile / ("before-restore-" + secrets.token_hex(6))
    stage = saved / "prepared"
    for path, table in FILES.items():
        copy(origin / path, stage / path, table)
    with closing(sqlite3.connect(stage / "workspace/records/projects.sqlite3")) as db, db:
        db.execute("UPDATE projects SET trusted=0, ram_limit=0, on_close=0")
    with closing(sqlite3.connect(stage / "preferences.sqlite3")) as db, db:
        db.execute("UPDATE preferences SET value='strict' WHERE key='mode' AND value!='unset'")
    moved, written = [], []
    try:
        for path in FILES:
            dest = profile / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            (saved / path).parent.mkdir(parents=True, exist_ok=True)
            for ext in ("", "-wal", "-shm", "-journal"):
                original = profile / (path + ext)
                if original.exists():
                    other = saved / (path + ext)
                    original.rename(other)
                    moved.append((original, other))
            (stage / path).rename(dest)
            written.append(path)
    except OSError:
        for path in reversed(written):
            (profile / path).rename(stage / path)
        for original, other in reversed(moved):
            other.rename(original)
        raise
    return saved
