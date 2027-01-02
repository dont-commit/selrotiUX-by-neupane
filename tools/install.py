"""Termux release installer. The builder appends verified payloads and calls main."""
from argparse import ArgumentParser
from base64 import b64decode
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile, BadZipFile

RECEIPT = ".selroti-install.json"
WHEEL = "termuxgui-0.1.6-py3-none-any.whl"
WHEEL_SHA = "4d99a3f6ba6c764f794dcc36394cf875067e589d2c6dc4a278fe1ae7f6c6d137"


def digest(data):
    return sha256(data).hexdigest()


def decode(text, expected):
    data = b64decode(text, validate=True)
    if digest(data) != expected:
        raise ValueError("Bundle verification failed. Get a fresh copy.")
    return data


def files(data):
    with ZipFile(BytesIO(data)) as source:
        return {key.split("/",1)[1]:source.read(key) for key in source.namelist()}


def safe(path):
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError(f"Linked path blocked · {path}")
    return path


def destination(home):
    legacy, normal = home / "selrotiux-dev", home / "selrotiux"
    for path in (normal, legacy):
        if safe(path / RECEIPT).is_file():
            return path
    return normal


def previous(root):
    receipt = safe(root / RECEIPT)
    if receipt.is_file():
        record = json.loads(receipt.read_text())
        if record.get("format") != 1 or not isinstance(record.get("hashes"),dict):
            raise ValueError("Invalid installation record.")
        return record["hashes"]
    if not root.exists() or not any(root.iterdir()):
        return {}
    raise ValueError(f"Unrecognized installation at {root}. Keep local files intact and review INSTALLATION.md.")


def check_projects(profile):
    import fcntl
    key = safe(profile.parent.parent / "state/selrotiux-connect/server.key")
    if key.is_file():
        with key.open("rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Stop background sharing in Local Connect before installation.")
    records = safe(profile / "workspace/records")
    for path in records.glob("*/owner.lock"):
        if not safe(path).is_file():
            raise ValueError("Check the project process records before installing.")
        with path.open("rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("A project is running. Stop it from Services before installing.")


def changes(root, contents, known):
    changed = {}
    for name, content in contents.items():
        if not name or name.startswith("/") or ".." in Path(name).parts or "\\" in name:
            raise ValueError("Invalid release path.")
        path = safe(root / name)
        old = path.read_bytes() if path.exists() else None
        if old == content:
            continue
        if old is not None and digest(old) != known.get(name):
            raise ValueError("Preserve your local edits before updating · " + str(path))
        changed[path] = old
    return changed


def save(path, content, mode=0o600):
    safe(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
        tmp.flush()
        os.fchmod(tmp.fileno(), mode)
    try:
        os.replace(tmp.name,path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def checkpoint(home, folder):
    for name in ("preferences.sqlite3", "workspace/records/projects.sqlite3", "routines.sqlite3", "recycle.sqlite3"):
        source = safe(home / ".local/share/selrotiux" / name)
        if source.is_file():
            with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True, timeout=3)) as db:
                if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise ValueError("Database check failed. Review Recovery first.")
                with closing(sqlite3.connect(folder / source.name)) as out:
                    db.backup(out)
                    if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("Backup verification failed.")


def binding(python):
    if not python.is_file():
        return False
    try:
        code = ("from importlib.metadata import version;import termuxgui;"
                "assert version('termuxgui') == '0.1.6';assert termuxgui.Connection")
        return subprocess.run([str(python),"-I","-B","-c",code], timeout=15,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def setup(root, wheel, folder, repair):
    env = safe(root / ".venv")
    python = env / "bin/python"
    if not repair and binding(python):
        return
    old_env = folder / "previous-venv"
    if env.exists():
        if not repair:
            raise ValueError("Launcher environment is broken. Close the app and rerun with --repair.")
        env.rename(old_env)
    try:
        subprocess.run([sys.executable, "-I", "-m", "venv", str(env)], check=True, timeout=150)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            package = Path(tmp) / WHEEL
            package.write_bytes(wheel)
            subprocess.run([str(python), "-I", "-m", "pip", "--isolated", "--disable-pip-version-check",
                            "install", "--no-index", "--no-deps", str(package)], check=True, timeout=120)
        if not binding(python):
            raise ValueError("The GUI binding failed its import check.")
    except BaseException:
        if env.exists():
            env.rename(folder / "failed-venv")
        if old_env.exists():
            old_env.rename(env)
        raise


def install(archive, wheel, version, opts, manifest):
    import fcntl
    if sys.version_info < (3,11):
        raise ValueError("Install Python 3.11 or newer with pkg install python python-pip.")
    if not os.environ.get("PREFIX") or not Path("/system/bin").is_dir():
        raise ValueError("Run this installer inside Termux on Android.")
    home = Path.home().resolve()
    prefix = Path(os.environ["PREFIX"]).resolve()
    root = destination(home)
    contents = files(archive)
    known = previous(root)
    changed = changes(root,contents,known)
    python = root / ".venv/bin/python"
    safe(root / ".venv/bin")
    profile = safe(home / ".local/share/selrotiux")
    check_projects(profile)
    if not all(shutil.which(cmd) for cmd in ("bash", "flock", "openssl")):
        raise ValueError("Install bash, util-linux and openssl-tool in Termux first.")
    if shutil.disk_usage(home).free < 128 * 2**20:
        raise ValueError("Free at least 128 MiB before setup.")
    with tempfile.TemporaryDirectory() as tmp:
        module = Path(tmp) / "shortcuts.py"
        module.write_bytes(contents["selrotiux/shortcuts.py"])
        shortcuts = runpy.run_path(str(module))
    links = {}
    if not opts.no_command:
        links[prefix / "bin/selrotiux"] = shortcuts["launcher"](root,prefix,"command")
    if not opts.no_shortcuts:
        for path in shortcuts["paths"](home,"rescue"):
            links[path] = shortcuts["launcher"](root,prefix,"rescue")
        for path in shortcuts["paths"](home,"dashboard"):
            links[path] = shortcuts["launcher"](root,prefix)
    upgrade_command = None
    command = prefix/"bin/selrotiux"
    if command in links and known:
        old_command = shortcuts["launcher"](root,prefix,"command",legacy=True)
        if shortcuts["state"](command,old_command) in ("permissions","ready"):
            upgrade_command = old_command
    for path, body in links.items():
        if path==command and upgrade_command:
            continue
        if shortcuts["state"](path,body) == "conflict":
            raise ValueError(f"Custom file or link protected · {path}. Use --no-command or --no-shortcuts.")
    print(f"SelrotiUX {version} · {'Update' if known else 'Fresh installation'}")
    print(f"{root} · {len(changed)} files to write")
    print("Python",sys.version.split()[0],"· GUI binding", "rebuild" if opts.repair else
          ("ready" if binding(python) else "setup needed"))
    for path in links:
        print("upgrade" if path==command and upgrade_command else shortcuts["state"](path,links[path]), path)
    for addon in ("gui", "widget"):
        result = subprocess.run(["pm","path","com.termux."+addon],capture_output=True,timeout=8)
        if b"package:" not in result.stdout:
            print("Check Termux:"+addon+" in Android. GUI is required to launch. Widget is optional.")
    if opts.check:
        print("Preflight only. No installation changes.")
        return
    if not opts.yes:
        with open("/dev/tty","r") as tty:
            print("Close SelrotiUX and stop projects. Continue? [y/N] ", end="", flush=True)
            if tty.readline().strip().lower() not in ("y","yes"):
                print("Cancelled.")
                return
    profile.mkdir(parents=True,exist_ok=True)
    with safe(profile / "shortcut.lock").open("a") as lock, safe(profile / "scheduler.lock").open("a") as worker:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Close the running launcher first.")
        try:
            fcntl.flock(worker,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("A scheduled routine is running. Wait for it to finish before installing.")
        check_projects(profile)
        root.mkdir(mode=0o700, exist_ok=True)
        snapshots = safe(profile / "installation-backups")
        snapshots.mkdir(exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=snapshots))
        print("Backup",backup,flush=True)
        checkpoint(home, backup)
        receipt = root / RECEIPT
        if receipt.exists():
            shutil.copyfile(receipt, backup / RECEIPT)
        for path, old in changed.items():
            if old is not None:
                save(backup / "files" / path.relative_to(root),old)
        with tempfile.TemporaryDirectory() as tmp:
            core = Path(tmp)/"updater.py"
            core.write_bytes(contents["selrotiux/updater.py"])
            legacy = runpy.run_path(str(core))["Manager"](root,home).capture_previous(known)
        setup(root,wheel,backup,opts.repair)
        written, added, modes = [], [], {}
        try:
            if changed != changes(root,contents,known):
                raise ValueError("Installation changed during review.")
            for path in changed:
                save(path,contents[path.relative_to(root).as_posix()])
                written.append(path)
            subprocess.run([str(python),"-I","-B","-c",
                            "import sys;sys.path.insert(0,sys.argv[1]);import selrotiux.__main__,termuxgui;"
                            "assert selrotiux.__version__ == sys.argv[2]",str(root),version],
                           check=True,timeout=30)
            for path, body in links.items():
                if path==command and upgrade_command:
                    if shortcuts["state"](command,upgrade_command)=="conflict":
                        raise ValueError("Launcher changed during installation.")
                    save(command,body,0o700)
                    continue
                state = shortcuts["state"](path,body)
                if state == "permissions":
                    modes[path] = path.stat().st_mode & 0o777
                shortcuts["put"](path,body)
                if state == "missing":
                    added.append(path)
            hashes = {name:digest(value) for name,value in contents.items()}
            save(receipt,json.dumps(dict(format=1,version=version,hashes=hashes),sort_keys=True).encode())
            manager = runpy.run_path(str(root/"selrotiux/updater.py"))["Manager"](root,home)
            save(manager.base/"binding.whl",wheel)
            if not manager.state.exists() or not manager.load()["versions"]:
                manager.stage(manifest+b"\n"+archive,expected=version)
                manager.switch(version,held=True,legacy=legacy)
            elif manager.load()["versions"][0]["version"]!=version:
                manager.stage(manifest+b"\n"+archive,expected=version)
                manager.switch(version,held=True)
            elif opts.repair:
                manager.repair(held=True)
        except BaseException:
            if upgrade_command and shortcuts["state"](command,links[command])=="ready":
                save(command,upgrade_command,0o700)
            for path in reversed(added):
                if shortcuts["state"](path,links[path]) == "ready":
                    path.unlink()
            for path, mode in modes.items():
                path.chmod(mode)
            for path in reversed(written):
                old = changed[path]
                if old is None:
                    path.unlink()
                else:
                    save(path,old)
            if (backup / "previous-venv").is_dir():
                (root / ".venv").rename(backup / "new-venv")
                (backup / "previous-venv").rename(root / ".venv")
            elif not known and (root / ".venv").is_dir():
                (root / ".venv").rename(backup / "new-venv")
            raise
    print("Installed. Run",str(root / ".venv/bin/python")+" -m selrotiux from "+str(root) if opts.no_command else "selrotiux")
    if not opts.no_shortcuts:
        shortcuts["install_icon"](home, contents["selrotiux/web/selroti.png"])
        print("Refresh the Termux widget and tap tasks/SelrotiUX.")


def main(payload, checksum, wheel, version, manifest):
    os.umask(0o077)
    parser = ArgumentParser(description="Install SelrotiUX locally without network downloads.")
    parser.add_argument("--yes", action="store_true", help="Apply the displayed plan without prompting")
    parser.add_argument("--check", action="store_true", help="Show the plan without applying it")
    parser.add_argument("--repair", action="store_true", help="Rebuild the launcher venv, retaining its prior copy")
    parser.add_argument("--no-shortcuts",action="store_true",help="Skip Termux:Widget scripts")
    parser.add_argument("--no-command",action="store_true",help="Skip the selrotiux command")
    try:
        install(decode(payload,checksum), decode(wheel,WHEEL_SHA), version, parser.parse_args(), b64decode(manifest,validate=True))
    except (OSError, ValueError, BadZipFile, subprocess.SubprocessError, sqlite3.Error) as exc:
        sys.exit("Setup stopped · " + str(exc))
