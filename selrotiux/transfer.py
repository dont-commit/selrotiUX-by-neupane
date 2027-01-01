"""Portable source archives and reversible project replacements."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import secrets
import shutil
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

from . import imports, organize

MARK = ".selrotiux-export.json"
DEPS = ".selrotiux-dependencies"
EXCLUDE = {"__pycache__", ".git", ".venv", ".pytest_cache", ".mypy_cache"}


def unique(folder, prefix, extension):
    when = datetime.now().strftime("%Y%m%d-%H%M%S")
    return folder / f"{prefix}-{when}-{secrets.token_hex(4)}.{extension}"


def export(lib, key, dependencies=False):
    item = lib.get(key)
    if lib.status(key).get("pid"):
        raise ValueError("Stop this project before exporting.")
    plan = item["plan"]
    root = lib.source_root(key)
    metadata = {"format": "selrotiux/1", "name": item["name"], "port": plan.port,
                "entry": plan.entry, "icon": item["icon"], "dependencies": dependencies}
    if any((root / f).exists() for f in (MARK, DEPS)):
        raise ValueError("Reserved export filename already exists.")
    dest = unique(lib.inbox, key[:8], "zip")
    tmp = dest.with_suffix(".partial")
    seen = {MARK}
    total = 0
    try:
        with ZipFile(tmp, "x", ZIP_DEFLATED) as archive:
            archive.writestr(MARK, json.dumps(metadata))
            roots = [(root, "")]
            if dependencies:
                roots.append((lib.folder(key, lib.envs), DEPS + "/"))
            for base, prefix in roots:
                if prefix and not base.is_dir():
                    continue
                def fail(error):
                    raise error
                for directory, dirs, files in os.walk(base, onerror=fail):
                    path = Path(directory)
                    for name in list(dirs):
                        if name in EXCLUDE or (name == "node_modules" and not dependencies):
                            dirs.remove(name)
                        elif (path / name).is_symlink():
                            if prefix or "node_modules" in (path / name).relative_to(base).parts:
                                dirs.remove(name)
                            else:
                                raise ValueError("Source contains a linked directory.")
                    for name in files:
                        source = path / name
                        rel = source.relative_to(base)
                        if source.is_symlink() and (prefix or "node_modules" in rel.parts):
                            continue
                        if source.is_symlink() or not source.is_file():
                            raise ValueError("Linked or special files cannot be exported.")
                        label = prefix + rel.as_posix()
                        imports.archive_parts(ZipInfo(label))
                        total += source.stat().st_size
                        if label.casefold() in seen or len(seen) >= imports.MAX_FILES or total > imports.MAX_BYTES - 1024:
                            raise ValueError("Duplicate path or export too large. Try excluding dependencies.")
                        seen.add(label.casefold())
                        archive.write(source, label)
        if tmp.stat().st_size > imports.MAX_BYTES:
            raise ValueError("ZIP exceeds 128 MiB.")
        tmp.rename(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


def metadata(root):
    path = root / MARK
    if not path.is_file():
        return {}
    info = json.loads(imports.read_small(path))
    if (not isinstance(info, dict) or info.get("format") != "selrotiux/1"
            or not isinstance(info.get("name"), str) or type(info.get("port")) is not int
            or not isinstance(info.get("entry"), str) or not info["entry"]
            or not isinstance(info.get("icon"), str) or info["icon"] not in organize.ICONS):
        raise ValueError("Invalid export settings.")
    path.unlink()
    # Archived runtime files are for manual recovery only. Rebuild for this device.
    for folder in (root / DEPS, root / "node_modules"):
        if folder.is_dir():
            shutil.rmtree(folder)
    return info


def revision(root):
    git = root / ".git"
    head = git / "HEAD"
    if git.is_symlink() or not git.is_dir() or not head.is_file():
        raise ValueError("No local Git history. Use a ZIP replacement.")
    ref = imports.read_small(head).strip().removeprefix("ref: ")
    if not ref.startswith("refs/heads/"):
        raise ValueError("Detached HEAD. Choose the branch in a new import.")
    branch = ref.removeprefix("refs/heads/")
    imports.git_plan("https://github.com/example/repo", branch, root)
    path = git / ref
    if not path.resolve().is_relative_to(git.resolve()):
        raise ValueError("Invalid Git reference.")
    if path.is_file():
        sha = imports.read_small(path).strip()
    else:
        packed = imports.read_small(git / "packed-refs")
        sha = next((s.split()[0] for s in packed.splitlines() if s.endswith(" " + ref)), "")
    if not re.fullmatch("[a-f0-9]{40,64}", sha):
        raise ValueError("Invalid Git revision.")
    return branch, sha


def comparison(lib, key, source=None):
    item = lib.get(key)
    old = lib.source_root(key)
    plan = item["plan"]
    branch = ""
    if not source:
        branch, before = revision(old)
        source = item["source"]
        imports.git_plan(source, branch, old)
    elif source not in lib.archives():
        raise ValueError("Select a ZIP in the inbox.")
    candidate = lib.stage(source, branch, item["name"], plan.entry, plan.port)
    try:
        root = lib.folder(candidate.key, lib.sources)
        details = "ZIP replacement"
        if branch:
            _, after = revision(root)
            if before == after:
                raise ValueError("Already on the latest commit of " + branch + ".")
            details = f"{branch} · {before[:9]} → {after[:9]}"
        for name in ("CHANGELOG.md", "CHANGELOG", "CHANGES.md"):
            if (root / name).is_file():
                with (root / name).open("rb") as stream:
                    details += "\n" + stream.read(2400).decode(errors="replace")
                break
        if plan.distro:
            lib.target(candidate, plan.distro)
        candidate.replaces = key
        return candidate, details
    except Exception:
        lib.discard(candidate)
        raise


def switch(db, lib, old, new):
    if lib.status(old).get("pid") or lib.status(new).get("pid"):
        raise ValueError("Stop the project before switching versions.")
    previous = db.execute("SELECT * FROM projects WHERE id=? AND archived=0", (old,)).fetchone()
    if not previous:
        raise ValueError("Project changed. Reopen Home.")
    db.execute("UPDATE projects SET archived=1, trusted=0 WHERE id=?", (old,))
    db.execute("""UPDATE projects SET archived=0, trusted=0, previous=?, name=?, favourite=?,
               collection=?, position=?, icon=?, on_close=?, ram_limit=?, log_kib=? WHERE id=?""",
               (old, *[previous[k] for k in ("name", "favourite", "collection", "position",
                                              "icon", "on_close", "ram_limit", "log_kib")], new))
    organize.record(db, new, "Switched version")


def archived(lib):
    with lib.db() as db:
        return db.execute("SELECT id,name FROM projects WHERE archived=1 ORDER BY rowid DESC").fetchall()


def restore(lib, key, current=None):
    root = lib.source_root(key)
    with lib.db() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM projects WHERE id=? AND archived=1", (key,)).fetchone():
            raise ValueError("Version already active or missing.")
        if not root.is_dir() or not lib.folder(key).is_dir():
            raise ValueError("Missing source or records. Restore from a ZIP instead.")
        if current:
            if lib.get(current)["previous"] != key:
                raise ValueError("Previous version changed.")
            switch(db, lib, current, key)
        else:
            db.execute("UPDATE projects SET archived=0, trusted=0, previous=NULL WHERE id=?", (key,))
            db.execute("UPDATE projects SET previous=NULL WHERE previous=?", (key,))
            organize.record(db, key, "Restored")
    return key
