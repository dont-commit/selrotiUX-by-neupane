"""Bounded metadata-only storage analysis and narrowly scoped, reversible cleanup."""
from collections import Counter
from dataclasses import dataclass, field
from heapq import heappush, heapreplace
import os
from .shortcuts import ROOT as INSTALL_ROOT
from pathlib import Path
import re
import sqlite3
import stat
import time

from . import file_ops, visibility

DAY = 86400
AGES = (7, 30, 90)
MAX_BATCH = 100
MAX_SUGGESTIONS = 500
MAX_ENTRIES = 120000
APP = INSTALL_ROOT
KINDS = {
    "Code & configs": "#21604e", "Dependencies": "#8251bf", "Builds": "#b45929",
    "Caches": "#3768b9", "Temporary": "#b23b65", "Archives": "#9b730d",
    "Data & logs": "#158783", "Media": "#694ab1", "Other": "#696861",
    "Version control": "#854263", "Recycle bin": "#914857",
}
EXTENSIONS = {
    "Code & configs": ".py .sh .bash .js .mjs .cjs .ts .tsx .jsx .css .html .htm .rs .go .c .cpp .java .json .yaml .yml .toml .ini .conf",
    "Archives": ".zip .gz .xz .7z .bz2 .tar .zst .rar .tgz .deb",
    "Data & logs": ".db .sqlite .sqlite3 .sql .log .csv .out .parquet",
    "Media": ".jpg .jpeg .png .gif .webp .mp4 .mkv .mp3 .wav .webm .ogg .m4a",
}
TYPES = {ext: label for label, group in EXTENSIONS.items() for ext in group.split()}
DEPENDENCIES = visibility.DEV | {"site-packages", ".cargo", ".rustup"}
NEVER = DEPENDENCIES | visibility.BUILD | {file_ops.BIN, ".ssh", ".gnupg", ".termux", ".config"}


@dataclass(frozen=True)
class Candidate:
    path: Path
    info: os.stat_result
    reason: str


@dataclass
class Report:
    base: Path
    scanned: float = field(default_factory=time.time)
    total: int = 0
    count: int = 0
    skipped: int = 0
    duplicates: int = 0
    partial: bool = False
    kinds: Counter = field(default_factory=Counter)
    folders: Counter = field(default_factory=Counter)
    largest: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)
    eligible: int = 0


def linked(lib):
    with lib.db() as db:
        return tuple(Path(row[0]) for row in db.execute("SELECT path FROM linked_roots"))


def reason(access, path, info, protected, now, days):
    """Classifying something as cache in Files is never sufficient to recycle it."""
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size <= 0
            or info.st_mtime > now - days * DAY or not path.is_relative_to(access.home)
            or path.is_relative_to(access.workspace.parent) or path.is_relative_to(APP)
            or path.is_relative_to(access.system) or any(path.is_relative_to(p) for p in protected)):
        return ""
    parts = path.relative_to(access.home).parts
    if any(p.casefold() in NEVER or not p.isprintable() for p in parts):
        return ""
    name = path.name
    if parts[:-1] == (".npm", "_logs") and re.fullmatch(r"\d{4}-\d\d-\d\dT[\d_:.~-]+Z-debug-\d+\.log", name):
        return "npm debug log"
    if (parts[:-1] == (".cache", "pip", "selfcheck") and re.fullmatch(r"[a-f0-9]{56,64}", name)):
        return "pip version check"
    if (parts[-4:-1] == (".pytest_cache", "v", "cache") and name in ("nodeids", "stepwise", "lastfailed")
            and not any(p.startswith(".") for p in parts[:-4])):
        return "pytest test index"
    if any(p.startswith(".") for p in parts):
        return ""
    if path.parent.name == "__pycache__" and re.fullmatch(r".+\.cpython-\d{2,3}(?:\.opt-\d)?\.pyc", name):
        source = name.rsplit(".cpython-", 1)[0] + ".py"
        with access.directory(path.parent.parent) as fd:
            try:
                if stat.S_ISREG(os.stat(source, dir_fd=fd, follow_symlinks=False).st_mode):
                    return "Python bytecode with source"
            except FileNotFoundError:
                pass
    if path.parent.name.casefold() in ("tmp", "temp") and path.suffix.lower() in (".tmp", ".temp"):
        return "Temporary file in a temp folder"
    return ""


def directory_kind(name, inherited, fd=None):
    if name.casefold() == file_ops.BIN or inherited == "Recycle bin":
        return "Recycle bin"
    if inherited:
        return inherited
    if name in (".git", ".svn", ".hg"):
        return "Version control"
    if name in DEPENDENCIES:
        return "Dependencies"
    if name in visibility.CACHE:
        return "Caches"
    if name in visibility.BUILD and (fd is None or visibility.project(fd)):
        return "Builds"
    return ""


def keep(heap, row, limit):
    if len(heap) < limit:
        heappush(heap, row)
    elif row[:2] > heap[0][:2]:
        heapreplace(heap, row)


def scan(access, lib, base, limit=MAX_ENTRIES, clean_only=False):
    from .progress import step
    root = access.root(base)
    report = Report(base)
    protected = linked(lib)
    seen = set()
    choices = []
    visited = 0
    deadline = time.monotonic() + 15
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    exclude = {access.workspace.parent, APP, access.system, *protected}
    allowed_hidden = {".cache", ".npm", ".pytest_cache"}

    def walk(fd, folder, inherited, top, depth):
        nonlocal visited
        subtotal = 0
        with os.scandir(fd) as entries:
            for entry in entries:
                visited += 1
                if visited%256==0:
                    step(f"Checked {visited:,} entries · {report.skipped:,} skipped")
                if visited > limit or (visited % 128 == 0 and time.monotonic() >= deadline):
                    report.partial = True
                    break
                name = entry.name
                if not name.isprintable():
                    report.skipped += 1
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        path = folder / name
                        if clean_only:
                            if (name.casefold() in NEVER or path in exclude
                                    or (name.startswith(".") and name not in allowed_hidden)
                                    or (folder == access.home / ".cache" and name != "pip")
                                    or (folder == access.home / ".cache/pip" and name != "selfcheck")
                                    or (folder == access.home / ".npm" and name != "_logs")):
                                continue
                        if depth >= 64:
                            report.skipped += 1
                            continue
                        kind = directory_kind(name, inherited, fd)
                        child = os.open(name, flags, dir_fd=fd)
                        try:
                            walk(child, path, kind, top or path, depth + 1)
                        finally:
                            os.close(child)
                        if report.partial:
                            break
                        continue
                    if clean_only and folder.name.casefold() not in ("tmp", "temp", "__pycache__", "_logs", "selfcheck", "cache"):
                        continue
                    info = entry.stat(follow_symlinks=False)
                    if not stat.S_ISREG(info.st_mode):
                        report.skipped += 1
                        continue
                    if info.st_nlink > 1:
                        key = (info.st_dev, info.st_ino)
                        if key in seen:
                            report.duplicates += 1
                            continue
                        seen.add(key)
                    n = info.st_size
                    if not clean_only:
                        kind = inherited or {"temp":"Temporary", "cache":"Caches"}.get(
                            visibility.classify(name, False), TYPES.get(os.path.splitext(name)[1].lower(), "Other"))
                        report.count += 1
                        report.total += n
                        report.kinds[kind] += n
                        subtotal += n
                        if kind != "Recycle bin" and (len(report.largest) < 40 or n > report.largest[0][0]):
                            keep(report.largest, (n, folder / name, info), 40)
                        if kind not in ("Temporary", "Caches"):
                            continue
                    if n and info.st_mtime <= report.scanned - AGES[0] * DAY:
                        path = folder / name
                        why = reason(access, path, info, protected, report.scanned, AGES[0])
                        if why:
                            report.eligible += 1
                            keep(choices, (n, path, Candidate(path, info, why)), MAX_SUGGESTIONS)
                except OSError:
                    report.skipped += 1
        if subtotal:
            report.folders[top] += subtotal

    inherited = ""
    current = root
    for part in base.relative_to(root).parts:
        if part in visibility.BUILD:
            with access.directory(current) as parent:
                inherited = directory_kind(part, inherited, parent)
        else:
            inherited = directory_kind(part, inherited)
        current /= part
    with access.directory(base) as fd:
        walk(fd, base, inherited, None, 0)
    report.largest.sort(reverse=True)
    report.suggestions = [row[2] for row in sorted(choices, reverse=True)]
    return report


def recycle(access, lib, items, days):
    if days not in AGES or not 0 < len(items) <= MAX_BATCH or len({x.path for x in items}) != len(items):
        raise ValueError("Choose up to 100 different files.")
    protected = linked(lib)
    now = time.time()
    for item in items:
        file_ops.guard(access, item.path)
    moved, skipped = [], 0
    for item in items:
        path = item.path
        try:
            file_ops.guard(access, path)
            with access.directory(path.parent) as fd:
                info = file_ops.inspect(fd, path.name, item.info)
                if (info.st_size != item.info.st_size or info.st_mtime_ns != item.info.st_mtime_ns
                        or not item.reason or reason(access, path, info, protected, now, days) != item.reason):
                    skipped += 1
                    continue
                moved.append(file_ops.recycle(access, fd, path, info))
        except (OSError, ValueError, sqlite3.Error):
            skipped += 1
    return moved, skipped


def finish(access, moved, erase=False):
    remaining = []
    for record, info in moved:
        try:
            if erase and not stat.S_ISREG(info.st_mode):
                raise ValueError("Only reviewed files can be erased.")
            file_ops.recover(access, record, erase=erase, expected=info)
        except (ValueError, OSError, sqlite3.Error):
            remaining.append((record, info))
    return remaining
