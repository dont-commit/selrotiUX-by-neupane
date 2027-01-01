"""Fetch and inspect sources without running code from them."""
from dataclasses import dataclass, asdict
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import zipfile

MAX_BYTES = 128 * 1024**2
MAX_FILES = 6000
REPO = re.compile(r"(?i:https://github\.com)/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})/?", re.ASCII)
BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,99}")
ENTRY = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}")


def clean_env():
    keep = {"PATH", "HOME", "TMPDIR", "PREFIX", "LANG", "LD_PRELOAD", "LD_LIBRARY_PATH",
            "ANDROID_ROOT", "ANDROID_DATA", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"}
    return {k: v for k, v in os.environ.items() if k in keep}


def git_plan(url, branch, dest):
    match = REPO.fullmatch(url)
    if not match or match[2].startswith(".") or ".." in match[2]:
        raise ValueError("Use https://github.com/owner/repository without credentials or a subpath.")
    name = match[2].removesuffix(".git")
    if branch and (not BRANCH.fullmatch(branch) or ".." in branch or "//" in branch
                   or "/." in branch or branch.endswith((".", "/", ".lock"))):
        raise ValueError("Invalid Git branch.")
    cmd = ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "protocol.allow=never",
           "-c", "protocol.https.allow=always", "-c", "http.followRedirects=false",
           "clone", "--depth=1", "--single-branch", "--no-tags", "--no-recurse-submodules"]
    if branch:
        cmd += ["--branch", branch]
    return name, cmd + ["--", f"https://github.com/{match[1]}/{name}.git", str(dest)]


def clone(url, branch, dest):
    from . import progress
    name, argv = git_plan(url, branch, dest)
    env = dict(clean_env(), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https", HOME=str(dest.parent))
    if progress.current.get() and os.name=="posix":
        argv.insert(argv.index("clone")+1,"--progress")
        code,detail = progress.stream(argv,env,100,cwd=dest.parent)
    else:
        result = subprocess.run(argv, cwd=dest.parent, env=env, timeout=100,
                                stdin=subprocess.DEVNULL, capture_output=True)
        code,detail = result.returncode,result.stderr.decode(errors="replace")
    if code:
        raise ValueError("Git could not clone this public repository. "+detail[-400:])
    progress.step("Checking the downloaded project files")
    inspect_tree(dest)
    return name


def inspect_tree(root):
    total = count = 0
    for path in root.rglob("*"):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("Links and special files are not supported.")
        count += 1
        total += path.stat().st_size if path.is_file() else 0
        if count > MAX_FILES or total > MAX_BYTES:
            raise ValueError("Source exceeds 6,000 entries or 128 MiB.")


def archive_parts(info):
    raw = info.orig_filename
    parts = raw.removesuffix("/").split("/")
    mode = stat.S_IFMT(info.external_attr >> 16)
    if (info.flag_bits & 1 or len(parts) > 30 or len(raw) > 500 or "\\" in raw
            or mode not in (0, stat.S_IFDIR, stat.S_IFREG)
            or any(ord(c) < 32 or c in ':*?"<>|' for c in raw)):
        raise ValueError("Encrypted, unsafe or linked ZIP entry.")
    for part in parts:
        if (part in ("", ".", "..") or part.endswith((" ", ".")) or part.casefold() == ".git"
                or re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", part.split(".")[0], re.I)):
            raise ValueError("Unsafe ZIP path.")
    return parts


def unpack(source, dest):
    if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_BYTES:
        raise ValueError("Choose a regular ZIP file up to 128 MiB.")
    with zipfile.ZipFile(source) as archive:
        items = archive.infolist()
        if not items or len(items) > MAX_FILES or sum(i.file_size for i in items) > MAX_BYTES:
            raise ValueError("Empty or oversized archive. Limit is 6,000 entries and 128 MiB.")
        parsed = [(i, archive_parts(i)) for i in items]
        files = [parts for i, parts in parsed if not i.is_dir()]
        if not files:
            raise ValueError("Archive contains no files.")
        strip = int(all(len(p) > 1 and p[0] == files[0][0] for p in files))
        seen = set()
        dest.mkdir()
        for info, parts in parsed:
            if info.is_dir():
                continue
            key = "/".join(parts[strip:]).casefold()
            if key in seen:
                raise ValueError("Duplicate ZIP filename.")
            seen.add(key)
            path = dest.joinpath(*parts[strip:])
            if not path.resolve().is_relative_to(dest.resolve()):
                raise ValueError("ZIP path leaves destination.")
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, path.open("xb") as out:
                shutil.copyfileobj(src, out, length=65536)


def read_small(path):
    if path.is_symlink() or path.stat().st_size > 256 * 1024:
        raise ValueError("Manifest is a link or too large to inspect.")
    return path.read_text(encoding="utf-8-sig", errors="replace")


@dataclass
class Plan:
    kind: str
    compatibility: str
    reason: str
    install: list
    command: list
    port: int
    manifests: list
    scripts: dict
    entry: str = ""
    distro: str = ""
    container: str = ""

    def data(self):
        return asdict(self)


def detect(root: Path, runtime: Path, entry="", port=0, *, linux=False):
    """Infer a runnable root entry. Never import modules from a candidate."""
    if not isinstance(port, int) or (port and not 1024 <= port <= 65535):
        raise ValueError("Choose a port from 1024 to 65535 or leave it blank.")
    if entry and (not ENTRY.fullmatch(entry) or not (root / entry).is_file()
                  or (root / entry).is_symlink()):
        raise ValueError("Choose an existing file in the project root.")
    files = {p.name for p in root.iterdir() if p.is_file()}
    manifests = sorted(files.intersection({"package.json", "package-lock.json", "requirements.txt",
        "pyproject.toml", "setup.py", "Dockerfile", "docker-compose.yml", "Pipfile",
        "yarn.lock", "pnpm-lock.yaml", "Cargo.toml", "binding.gyp", "go.mod", "pom.xml"}))
    plan = Plan("Unknown", "Unsupported", "No supported entry point found.", [], [], port,
                manifests, {}, entry)
    if not entry:
        if "package.json" in files:
            entry = "package.json"
        else:
            entry = next((f for f in ("manage.py", "app.py", "main.py", "server.py",
                          "server.js", "index.html", "index.js", "app.js") if f in files), "")
    plan.entry = entry
    if entry in ("index.html", "index.htm"):
        plan.kind = "Static"
        plan.compatibility = "Supported"
        plan.reason = "Local files served on this device. Hidden files and links are blocked."
        plan.command = [sys.executable, "-I", str(Path(__file__).with_name("static_site.py")), "{port}"]
    elif entry.endswith(".py"):
        text = read_small(root / entry)
        web = entry == "manage.py" or re.search(r"flask|fastapi|http\.server|uvicorn|aiohttp", text, re.I)
        plan.kind = "Python web" if web else "Python"
        plan.install = [[sys.executable, "-I", "-m", "venv", str(runtime)]]
        exe = str(runtime / ("Scripts/python.exe" if os.name == "nt" and not linux else "bin/python"))
        if "requirements.txt" in files:
            plan.install.append([exe, "-I", "-m", "pip", "install", "-r", "requirements.txt"])
        plan.command = [exe, "-u", entry]
        if entry == "manage.py":
            plan.command += ["runserver", "127.0.0.1:{port}", "--noreload"]
        elif re.search(r"\bapp\s*=\s*FastAPI\(", text):
            plan.command = [exe, "-m", "uvicorn", entry[:-3] + ":app", "--host", "127.0.0.1", "--port", "{port}"]
        plan.compatibility = "Uncertain"
        plan.reason = "Python runs in its own venv. Check imports, Android wheel support and bind address."
        if "pyproject.toml" in files and "requirements.txt" not in files:
            plan.reason += " pyproject dependencies require manual setup."
        if not port:
            found = re.search(r"\bport\s*=\s*(\d{4,5})\b", text, re.I)
            if found and 1024 <= int(found[1]) <= 65535:
                plan.port = int(found[1])
            elif "Flask(" in text and "PORT" not in text:
                plan.port = 5000
    elif entry == "package.json" or entry.endswith((".js", ".mjs", ".cjs")):
        plan.kind = "Node.js"
        package = json.loads(read_small(root / "package.json")) if "package.json" in files else {}
        if not isinstance(package, dict) or not isinstance(package.get("scripts", {}), dict):
            raise ValueError("Invalid package.json or scripts section.")
        scripts = package.get("scripts", {})
        if not all(isinstance(cmd, str) for cmd in scripts.values()):
            raise ValueError("Invalid npm script.")
        plan.scripts = {k: v for k, v in scripts.items() if k in
                        ("start", "dev", "prestart", "poststart", "preinstall", "install", "postinstall", "prepare")}
        if ".npmrc" in files:
            plan.reason = "Review and remove project .npmrc before importing."
            return plan
        if not linux and (not shutil.which("node") or not shutil.which("npm")):
            plan.reason = "Install Node.js with npm in Termux, then inspect again."
            return plan
        if package.get("dependencies") or package.get("devDependencies"):
            verb = "ci" if "package-lock.json" in files else "install"
            plan.install = [["npm", verb, "--ignore-scripts", "--no-audit", "--no-fund"]]
        if entry == "package.json":
            script = next((k for k in ("start", "dev") if scripts.get(k)), None)
            if script:
                plan.command = ["npm", "--ignore-scripts", "run", script]
                if re.match(r"^vite(?:\s|$)", scripts[script]):
                    plan.command += ["--", "--host", "127.0.0.1", "--port", "{port}", "--strictPort"]
            else:
                entry = next((f for f in ("server.js", "index.js", "app.js") if f in files), "")
        if not plan.command and entry:
            plan.command = ["node", entry]
        if not plan.command:
            plan.reason = "Missing start/dev script. Specify a root JavaScript file or index.html."
            return plan
        plan.compatibility = "Uncertain"
        plan.reason = "Check native modules and bind address. npm install hooks are disabled."
        if entry and entry.endswith((".js", ".mjs", ".cjs")) and not port:
            found = re.search(r"\.listen\(\s*(\d{4,5})\b", read_small(root / entry))
            if found and 1024 <= int(found[1]) <= 65535:
                plan.port = int(found[1])
    elif "Dockerfile" in files or "docker-compose.yml" in files:
        plan.reason = "Docker is unavailable. Choose a supported root entry if possible."
    if "binding.gyp" in files or "Dockerfile" in files:
        plan.reason += " Native or Docker tooling may be required."
    return plan
