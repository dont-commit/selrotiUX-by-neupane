"""Read dependency metadata without starting project interpreters. Execute only reviewed jobs."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import tomllib

from . import engine, runner

PY_NAME = r"[a-zA-Z0-9](?:[a-zA-Z0-9_.-]{0,126}[a-zA-Z0-9])?"
NODE_NAME = r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*"
VERSION = r"[0-9][a-zA-Z0-9.+!_-]{0,90}"
SIMPLE = re.compile(rf"({PY_NAME})\s*((?:(?:~=|==|!=|<=|>=|<|>)\s*[a-zA-Z0-9.*+!_-]+,?\s*)*)")
TOOLS = {"pip", "setuptools", "wheel"}
LIMIT = 256 * 1024


def normalize(name):
    return re.sub("[-_.]+", "-", name.lower())


def valid(name, python):
    return (len(name) <= 214 and ".." not in name
            and bool(re.fullmatch(PY_NAME if python else NODE_NAME, name)))


def read(path, limit=LIMIT):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular file for {path.name}.")
    if not path.exists():
        return None
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"{path.name} is too large to inspect.")
    return raw


def folder(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"Cannot inspect linked or invalid {path.name}.")
    return path


def inventory(base, python):
    """Top-level packages only. No .pth evaluation, npm scripts or symlink traversal."""
    found = {}
    if python:
        parent = folder(base / ("Lib" if os.name == "nt" else "lib"))
        paths = [parent] if os.name == "nt" else parent.glob("python3.*")
        for path in paths:
            site = folder(folder(path) / "site-packages")
            for dist in site.glob("*.dist-info"):
                if not dist.is_symlink() and dist.is_dir() and "-" in dist.stem:
                    name, version = dist.stem.rsplit("-", 1)
                    if valid(name, True):
                        found[normalize(name)] = version
    elif base.exists():
        for parent in base.iterdir():
            if parent.is_symlink() or not parent.is_dir() or parent.name.startswith("."):
                continue
            paths = parent.iterdir() if parent.name.startswith("@") else [parent]
            for path in paths:
                name = path.relative_to(base).as_posix()
                if not valid(name, False) or path.is_symlink() or not path.is_dir():
                    continue
                raw = read(path / "package.json")
                if raw:
                    value = json.loads(raw)
                    version = value.get("version") if isinstance(value, dict) else None
                    if isinstance(version, str):
                        found[name] = version[:96]
    return found


@dataclass(frozen=True)
class Report:
    key: str
    title: str
    root: Path
    base: Path
    python: bool
    installed: dict
    required: dict
    manifests: tuple
    warning: str
    stamp: tuple

    def issue(self, name):
        if name not in self.required:
            return ""
        if name not in self.installed:
            return "Missing"
        spec = self.required[name]
        exact = spec.removeprefix("==").strip() if self.python and spec.startswith("==") else spec
        pattern = VERSION if self.python else r"\d+\.\d+\.\d+(?:[-+][0-9a-zA-Z.-]+)?"
        if re.fullmatch(pattern, exact) and self.installed[name] != exact:
            return "Different version"
        return ""


def inspect(lib, key):
    item = lib.get(key)
    python = item["plan"].kind.startswith("Python")
    if not python and item["plan"].kind != "Node.js":
        raise ValueError("Select a Python or Node.js project.")
    root = lib.source_root(key)
    base = folder((root.parent/"venv" if item["plan"].distro else root / ".venv" if item["linked"] else lib.folder(key, lib.envs))
                  if python else root / "node_modules")
    names = (("requirements.txt", "pyproject.toml", "Pipfile") if python else
             ("package.json", "package-lock.json", "npm-shrinkwrap.json", ".npmrc", "yarn.lock", "pnpm-lock.yaml"))
    files = {}
    warning = ""
    for name in names:
        data = read(root / name, LIMIT if name in ("package.json", "requirements.txt", "pyproject.toml") else 8*1024*1024)
        if data is not None:
            files[name] = data
    required = {}
    if python:
        lines = files.get("requirements.txt", b"").decode("utf-8-sig").splitlines()
        if "pyproject.toml" in files and "requirements.txt" not in files:
            project = tomllib.loads(files["pyproject.toml"].decode("utf-8-sig")).get("project", {})
            lines = project.get("dependencies", []) if isinstance(project, dict) else None
            if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
                raise ValueError("Invalid project dependencies in pyproject.toml.")
            warning = "Manage pyproject.toml with the project’s own tools."
        if "Pipfile" in files and "requirements.txt" not in files:
            warning = "Use the project’s Pipfile workflow."
        for line in lines:
            spec = line.split("#", 1)[0].strip()
            if not spec:
                continue
            m = SIMPLE.fullmatch(spec)
            if not m or normalize(m[1]) in required:
                warning = "Complex or repeated requirements. Use the terminal to preserve these declarations."
                continue
            required[normalize(m[1])] = m[2].strip()
        config = read(base / "pyvenv.cfg")
        if not config or re.findall(rb"(?mi)^include-system-site-packages\s*=\s*(\S+)", config.lower()) != [b"false"]:
            warning = "No isolated Python environment detected."
    else:
        package = json.loads(files.get("package.json", b"{}"))
        if not isinstance(package, dict):
            raise ValueError("Invalid package.json.")
        for field in ("devDependencies", "dependencies"):
            deps = package.get(field, {})
            if not isinstance(deps, dict):
                raise ValueError("Invalid dependency list in package.json.")
            for name, spec in deps.items():
                if not valid(name, False) or not isinstance(spec, str):
                    warning = "Unsupported package declaration. Review package.json."
                    continue
                required[name] = spec if re.fullmatch(r"[~^<>=* 0-9a-zA-Z.+|-]{1,96}", spec) else "Custom source"
        if package.get("workspaces") or set(files) & {".npmrc", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json"}:
            warning = "Custom npm configuration, workspace or alternative lockfile. Use the original package manager."
    if item["plan"].distro:
        warning = "Read only · manage dependencies inside " + item["plan"].distro + "."
    elif item["linked"]:
        warning = "Linked folder · read only. Manage changes in the original environment."
    stamp = tuple((k, sha256(v).hexdigest()) for k, v in files.items())
    if python and config:
        stamp += (("pyvenv.cfg", sha256(config).hexdigest()),)
    return Report(key, item["name"], root, base, python, inventory(base, python),
                  required, tuple(files), warning, stamp)


@dataclass(frozen=True)
class Review:
    report: Report
    action: str
    name: str
    version: str
    command: tuple


def plan(lib, key, action, name="", version=""):
    info = inspect(lib, key)
    if info.warning:
        raise ValueError(info.warning)
    state = lib.status(key)
    if state.get("pid") or state.get("starting"):
        raise ValueError("Stop this project before managing dependencies.")
    py = info.python
    manifest = "requirements.txt" if py else "package.json"
    if action in ("add", "update", "remove"):
        if not valid(name, py):
            raise ValueError("Enter one package name without flags, paths or URLs.")
        if py:
            name = normalize(name)
            if name in TOOLS:
                raise ValueError("Keep the Python packaging tools installed.")
        if version and (action != "add" or not re.fullmatch(VERSION, version)):
            raise ValueError("Enter an exact version such as 1.2.3, or leave it blank.")
        if action != "add" and name not in info.installed:
            raise ValueError("Package no longer installed. Reload dependencies.")
    elif action not in ("sync", "check") or name or version:
        raise ValueError("Unknown dependency operation.")
    if action == "sync" and manifest not in info.manifests:
        raise ValueError(f"Missing {manifest}. Add a package first.")
    if py:
        exe = folder(info.base / ("Scripts" if os.name == "nt" else "bin")) / ("python.exe" if os.name == "nt" else "python")
        if not exe.is_file() or exe.resolve() != Path(sys._base_executable).resolve():
            raise ValueError("Python environment changed. Reimport the project to rebuild it.")
        cmd = [str(exe), "-I", "-m", "pip", "--require-virtualenv"]
        if action == "check":
            cmd += ["check"]
        elif action == "sync":
            cmd += ["install", "-r", manifest]
        elif action == "remove":
            cmd += ["uninstall", "-y", name]
        else:
            cmd += ["install", "--upgrade", name + ("==" + version if version else "")]
    else:
        cmd = ["npm", "--prefix", str(info.root), "--ignore-scripts", "--no-audit", "--no-fund", "--no-global"]
        if action == "check":
            cmd += ["ls", "--depth=0"]
        elif action == "sync":
            cmd += ["install"]
        elif action == "remove":
            cmd += ["uninstall", name]
        else:
            cmd += ["install", "--save-exact", name + "@" + (version or "latest")]
    return Review(info, action, name, version, tuple(cmd))


def save_pin(review):
    """Change only the matching simple requirement. Preserve comments and line endings."""
    info = review.report
    path = info.root / "requirements.txt"
    before = read(path)
    expected = dict(info.stamp).get(path.name)
    if (sha256(before).hexdigest() if before is not None else None) != expected:
        raise ValueError("Environment changed, but requirements.txt was edited. Review it manually.")
    raw = before or b""
    text = raw.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in text else "\n"
    pin = ""
    if review.action != "remove":
        version = inventory(info.base, True).get(review.name, "")
        if not re.fullmatch(VERSION, version):
            raise ValueError("Could not verify the installed version. Check requirements.txt manually.")
        pin = review.name + "==" + version
    updated = []
    matched = False
    for line in text.splitlines(keepends=True):
        body, _, comment = line.partition("#")
        m = SIMPLE.fullmatch(body.strip())
        if m and normalize(m[1]) == review.name:
            matched = True
            if pin or comment:
                updated.append(pin + ("  #" + comment if comment else newline))
        else:
            updated.append(line)
    if not matched and pin:
        if text and not text.endswith(("\r", "\n")):
            updated.append(newline)
        updated.append(pin + newline)
    if not matched and not pin:
        return
    data = "".join(updated).encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")
    if len(data) > LIMIT:
        raise ValueError("requirements.txt is full. Record this change manually.")
    with tempfile.NamedTemporaryFile(dir=info.root, delete=False) as tmp:
        tmp.write(data)
    try:
        if read(path) != before:
            raise ValueError("requirements.txt changed during installation. Review the environment.")
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def apply(lib, reviewed):
    import fcntl
    from .progress import step, Output
    step("Checking the project lock and dependency versions")
    info = reviewed.report
    key = info.key
    records = lib.folder(key)
    with (records / "owner.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("This project is busy.")
        if plan(lib, key, reviewed.action, reviewed.name, reviewed.version) != reviewed:
            raise ValueError("Dependencies changed. Reload and review the command again.")
        with lib.db() as db:
            if reviewed.action != "check":
                db.execute("UPDATE projects SET trusted=0 WHERE id=?", (key,))
            lib.audit(db, key, reviewed.command)
        runner.append(records, "$ " + shlex.join(reviewed.command))
        env = engine.environment(0, info.base if info.python else None)
        step(("Python · " if info.python else "Node.js · ")+reviewed.action+" dependencies")
        proc = subprocess.Popen(reviewed.command, cwd=info.root, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        thread = threading.Thread(target=runner.drain, args=(proc.stdout, records, Output().feed), daemon=True)
        thread.start()
        try:
            code = proc.wait(timeout=300)
        except subprocess.TimeoutExpired:
            runner.terminate(proc.pid)
            proc.wait()
            raise ValueError("Timed out. Changes may be partial. Check project logs.")
        finally:
            thread.join(2)
        if code:
            raise ValueError("Command failed. See project logs for details.\n" + lib.logs(key)[-560:])
        if info.python and reviewed.action in ("add", "remove", "update"):
            save_pin(reviewed)
        step("Verifying installed dependencies")
        return inspect(lib, key)
