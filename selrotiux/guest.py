"""Reviewed projects stored inside PRoot-Distro 5 containers."""
from pathlib import Path, PurePosixPath
import os
import re
import shutil
import stat

from . import distros, imports


def choices():
    if not shutil.which("proot-distro"):
        return []
    try:
        names = []
        for item in distros.root().iterdir():
            try:
                if distros.identity(item.name):
                    names.append(item.name)
            except (ValueError, OSError):
                continue
        return sorted(names)
    except OSError:
        return []


def identity(name):
    target = distros.identity(name)
    if not target:
        raise ValueError(f"Linux distro {name} is missing. Check Linux distros.")
    fs = (distros.root()/name/"rootfs").lstat()
    return f"{target[0]}:{target[1]}:{fs.st_dev}:{fs.st_ino}"


def filesystem(plan):
    if not plan.container or identity(plan.distro) != plan.container:
        raise ValueError("The Linux container changed. Inspect a fresh import.")
    return distros.root()/plan.distro/"rootfs"


def base(key):
    if not re.fullmatch("[0-9a-f]{24}", key):
        raise ValueError("Invalid Linux project ID.")
    return PurePosixPath("/opt/selrotiux")/key


def location(plan, key, create=False):
    path = filesystem(plan)
    for part in base(key).parts[1:]:
        path /= part
        if create:
            path.mkdir(mode=0o700, exist_ok=part != key)
        if not stat.S_ISDIR(path.lstat().st_mode):
            raise ValueError("Linux workspace must be a real directory.")
    return path


def source(plan, key):
    path = location(plan,key)/"app"
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError("Linux source folder missing or replaced.")
    return path


def detect(root, key, entry, port, name):
    target = base(key)
    plan = imports.detect(root, target/"venv", entry, port, linux=True)
    plan.distro, plan.container = name, identity(name)
    if plan.kind == "Static":
        plan.command = ["python3","-I",str(target/"static_site.py"),"{port}"]
    elif plan.kind.startswith("Python"):
        plan.reason = "Runs in a private Linux virtual environment. Check imports and bind address."
        plan.install[0][0] = "python3"
    return plan


def place(plan, key, staged):
    imports.inspect_tree(staged)
    dest = location(plan,key,create=True)
    if plan.kind == "Static":
        here = Path(__file__).parent
        (dest/"web").mkdir(mode=0o700)
        for name in ("static_site.py","web/live.js"):
            with (dest/name).open("xb") as out:
                out.write((here/name).read_bytes())
    staged.rename(dest/"app")
    return source(plan,key)


def missing(plan):
    """Advisory inspection only. Never execute a distro during import review."""
    fs = filesystem(plan)
    node = plan.kind == "Node.js"
    needs = ["node","npm"] if node else ["python3"]
    missing = [exe for exe in needs if not any(os.path.lexists(fs/d/exe)
               for d in ("usr/bin","bin","usr/local/bin"))]
    if plan.kind.startswith("Python") and not any((fs/"usr/lib").glob("python3.*/ensurepip/__init__.py")):
        if (fs/"usr/bin/apt-get").is_file():
            missing.append("python3-venv")
    return missing


def setup(plan):
    fs = filesystem(plan)
    if not (fs/"usr/bin/apt-get").is_file() or not missing(plan):
        return []
    packages = ["nodejs","npm"] if plan.kind == "Node.js" else ["python3"]
    if plan.kind.startswith("Python"):
        packages.append("python3-venv")
    return [["apt-get","update"],["apt-get","install","-y","--no-install-recommends",*packages,"ca-certificates"]]


def wrap(plan, key, args, port, system=False):
    filesystem(plan)
    target = base(key)
    args = list(args)
    cwd = "/" if system else str(target/"app")
    cmd = [distros.cli(),"login","--isolated","--work-dir",cwd]
    env = {"PORT":str(port),"HOST":"127.0.0.1","PYTHONUNBUFFERED":"1",
           "PIP_DISABLE_PIP_VERSION_CHECK":"1","PIP_NO_INPUT":"1","PIP_CONFIG_FILE":"/dev/null",
           "npm_config_ignore_scripts":"true","npm_config_userconfig":"/dev/null"}
    if system:
        env = {"DEBIAN_FRONTEND":"noninteractive"}
    elif plan.kind.startswith("Python") and args[0] != "python3":
        env.update(VIRTUAL_ENV=str(target/"venv"),
                   PATH=str(target/"venv/bin")+":/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
    for name,value in env.items():
        cmd.extend(["--env",name+"="+value])
    return [*cmd,plan.distro,"--",*args]
