"""Offline checks. Never start a project, import its modules or run installers."""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
import os
from pathlib import Path
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
from urllib.parse import unquote, urlsplit

from . import __version__, dependencies, engine, imports, metrics, recovery, system_tools

LEVELS = {"blocked": "Blocked", "review": "Review", "ok": "Passed", "info": "Notes"}
ERRORS = (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError)


@dataclass(frozen=True)
class Check:
    level: str
    title: str
    detail: str
    action: str = ""
    names: tuple = ()


@dataclass(frozen=True)
class Report:
    title: str
    checks: tuple
    when: str

    def summary(self):
        # No project names, arbitrary file data, process output, package names or paths.
        rows = [f"SelrotiUX {__version__} · {self.title}", self.when]
        for check in self.checks:
            rows.append(f"{LEVELS[check.level]} · {check.title}")
        return "\n".join(rows)


def report(title, checks):
    checks = list(checks)
    # A traceback can confirm a missing declaration. Count the cause once.
    missing = next((c for c in checks if c.title == "Missing dependencies"), None)
    if missing:
        for clue in checks:
            if clue.title not in ("Missing Python module", "Missing Node module") or not clue.names:
                continue
            module = clue.names[0]
            if clue.title == "Missing Python module":
                module = dependencies.normalize(module.partition(".")[0])
            if module in missing.names:
                checks.remove(clue)
                checks[checks.index(missing)] = Check("review", missing.title,
                    "The last run could not load " + module + ". " + missing.detail, "dependencies")
                break
    return Report(title, tuple(sorted(checks, key=lambda c: list(LEVELS).index(c.level))),
                  datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


def local(*args, timeout=3):
    try:
        return system_tools.run(list(args), timeout)
    except ERRORS:
        return None


def package_health():
    if not all(shutil.which(x) for x in ("apt-get", "dpkg", "apt-cache")):
        return Check("blocked", "Package manager", "APT or dpkg is missing. Review the Termux installation before installing packages.")
    audit = local("dpkg", "--audit")
    if audit is None:
        return Check("review", "Package manager", "Could not read dpkg status. Finish other package operations and check again.", "packages")
    if audit:
        return Check("review", "Incomplete packages", "dpkg reported unfinished package operations. Inspect dpkg --audit in Termux before making changes.", "packages")
    if local("apt-get", "-s", "check", timeout=6) is None:
        return Check("review", "Package dependencies", "APT could not verify dependencies. Check for an active installation or broken packages.", "packages")
    return Check("ok", "Package manager", "dpkg audit and the APT dependency simulation passed. Mirrors were not contacted.", "packages")


def standby():
    user = str(os.getuid() // 100000) if hasattr(os, "getuid") else "0"
    value = local("/system/bin/am", "get-standby-bucket", "--user", user, "com.termux")
    label = {"10":"Active", "20":"Working set", "30":"Frequent", "40":"Rare", "45":"Restricted"}.get(value)
    if label:
        detail = "Android standby bucket · " + label + ". "
    elif value and value.isdecimal() and len(value) <= 3:
        detail = "Android reported standby bucket " + value + ". "
    else:
        detail = "Android did not expose standby status. "
    return Check("review" if value in ("40", "45") else "info", "Background execution",
                 detail + "Check battery and autostart settings if services stop. Manufacturer limits need manual review.", "android")


def android_checks(access):
    out = local("pm", "list", "packages", "com.termux")
    visible = set((out or "").splitlines())
    names = [v[0] for k,v in system_tools.PLUGINS.items() if "package:com.termux." + k in visible]
    api = "API" in names and bool(shutil.which("termux-battery-status"))
    yield Check("ok" if api else "info", "Termux:API",
                "App and battery command detected. Use Add-ons to test access." if api else
                "Battery and picker support need the optional API app and termux-api package.", "integrations")
    yield Check("info", "Optional add-ons",
                "Visible to Termux · " + ", ".join(names) if names else "No optional add-ons visible. Android may limit detection.",
                "integrations")
    widget = access.home / ".shortcuts/tasks/SelrotiUX"
    ready = widget.is_file() and os.access(widget, os.X_OK) and "Widget" in names
    yield Check("ok" if ready else "info", "Home screen widget",
                "Widget and executable shortcut detected." if ready else "Optional shortcut or Widget unavailable. Start from Termux instead.")
    try:
        with os.scandir(access.shared) as entries:
            next(entries, None)
        readable = True
    except OSError:
        readable = False
    yield Check("ok" if readable else "info", "Shared storage",
                "Android shared storage can be listed. Files write permissions are separate." if readable else
                "Optional. If you need shared files, review Termux permissions in Android settings.",
                "" if readable else "android")
    yield standby()


def database_checks(profile):
    for path, table in recovery.FILES.items():
        db = profile / path
        title = "Project catalogue" if table == "projects" else "Preferences database"
        try:
            if db.is_symlink() or not db.is_file():
                raise ValueError()
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
                recovery.check(conn, table)
        except ERRORS:
            yield Check("blocked", title, "Could not verify this database. Close other sessions, check again and review recovery checkpoints.", "recovery")
        else:
            yield Check("ok", title, "SQLite integrity and required fields checked.")


def environment(lib, access):
    prefix = os.environ.get("PREFIX")
    valid = bool(prefix and Path(prefix).is_dir() and shutil.which("bash"))
    items = [Check("ok" if valid else "review", "Termux installation",
                   f"Prefix and shell found · {platform.machine()}" if valid else "Open the launcher from its configured Termux environment."),
             Check("ok", "Python", f"Launcher · {platform.python_version()}  /  SQLite · {sqlite3.sqlite_version}")]
    binding = dict(metrics.runtimes())["GUI binding"]
    items.append(Check("ok" if binding == "0.1.6" else "review", "Termux:GUI binding",
                       binding + " · This build was tested with 0.1.6."))
    versions = local("dpkg-query", "-W", "-f=" + r"${Package} ${Version}\n")
    packages = dict(re.findall(r"(?m)^(\S+) (\S+)$", versions or ""))
    for name, command, package in (("Git", "git", "git"), ("Node.js", "node", "nodejs-lts" if "nodejs-lts" in packages else "nodejs"),
                                    ("npm", "npm", "npm"), ("Browser handoff", "termux-open-url", "termux-tools")):
        found = bool(shutil.which(command))
        items.append(Check("ok" if found else "info", name,
                           command + " available · " + packages.get(package, "version unknown") if found else
                           f"Optional command {command} missing. Review {package} in Packages.",
                           "" if found else "packages"))
    from .progress import step
    step("Checking package manager health")
    items.append(package_health())
    try:
        free = shutil.disk_usage(lib.base).free
        low = free < 512 * 2**20
        items.append(Check("review" if low else "ok", "Free space", f"{free / 2**30:.2f} GiB available on the workspace volume."
                           + (" Below the 512 MiB warning threshold." if low else ""), "storage"))
    except OSError:
        items.append(Check("review", "Free space", "Could not read the workspace volume.", "storage"))
    folders = (lib.base, lib.inbox, lib.sources, lib.envs, lib.meta)
    ready = all(p.is_dir() and not p.is_symlink() and os.access(p, os.R_OK | os.W_OK | os.X_OK) for p in folders)
    items.append(Check("ok" if ready else "blocked", "Workspace access",
                       "Project, inbox, runtime and records folders are accessible." if ready else
                       "A managed folder is missing, linked or inaccessible. Check the installation before importing.", "recovery" if not ready else ""))
    step("Validating workspace and project databases")
    items.extend(database_checks(lib.base.parent))
    step("Checking Android permissions and background settings")
    items.extend(android_checks(access))
    try:
        items.append(occupied(lib))
    except ERRORS:
        items.append(Check("review", "Configured ports", "Could not inspect the project catalogue.", "recovery"))
    return report("Environment", items)


# Only the last run is relevant. Never interpolate arbitrary log text into a recommendation.
HINTS = (
    (r"ModuleNotFoundError: No module named ['\"]([a-zA-Z_][\w.]{0,90})['\"]", "Missing Python module",
     "Python could not import {0}. Check the project environment. Import and package names can differ.", "dependencies"),
    (r"cannot find (?:module|package) ['\"]([@a-z0-9_./-]{1,96})['\"]", "Missing Node module",
     "Node could not load {0}. Check local paths and declared dependencies.", "dependencies"),
    (r"address already in use|EADDRINUSE", "Port collision", "Another listener used the requested port. Stop the other service or choose an unused port.", "manage"),
    (r"no space left on device|ENOSPC", "Storage exhausted", "The last run could not allocate storage. Check free space on the target volume.", "storage"),
    (r"permission denied|EACCES|operation not permitted", "Access denied", "Check the file location and Android permissions. The Files shield does not grant permissions to running scripts.", "files"),
    (r"EOFError: EOF when reading a line|EOF when reading", "Interactive input needed", "Use Run in terminal from Manage so the script can read answers.", "manage"),
    (r"stopped by (?:your )?\d+ MiB memory rule", "Memory rule reached", "Review memory use and the limit for this project.", "rules"),
    (r"syntaxerror|indentationerror", "Source syntax error", "Open the original error for the file and line number. Check the selected runtime.", "files"),
    (r"filenotfounderror|no such file or directory|ENOENT", "Missing file", "Check the path relative to the project folder and any required configuration.", "files"),
    (r"no matching distribution found|failed building wheel|node-gyp|unsupported platform", "Package build failed",
     "Check runtime compatibility, native build requirements and the selected package version.", "dependencies"),
)


def explain(log):
    last = log.rsplit("] PORT=", 1)[-1]
    for pattern, title, detail, action in HINTS:
        match = re.search(pattern, last, re.I | re.ASCII)
        if match:
            return Check("review", title, detail.format(*match.groups()), action, match.groups())
    return None


def last_issue(state, log):
    if state.get("exit") in (None, 0) or state.get("reason") in ("Stopped", "Timer ended"):
        return None
    hint = explain(log)
    if state.get("exit") == -15 and (not hint or hint.title != "Memory rule reached"):
        return None
    return hint


def runtime_checks(lib, key, item, root):
    plan = item["plan"]
    if plan.distro:
        from .guest import missing
        need = missing(plan)
        yield Check("review" if need else "info", "Linux · "+plan.distro,
                    "Check runtime packages: "+", ".join(need) if need else "Runtime files found inside the selected distro.", "manage")
        return
    if plan.kind.startswith("Python"):
        base = root / ".venv" if item["linked"] else lib.folder(key, lib.envs)
        folder = base / ("Scripts" if os.name == "nt" else "bin")
        exe = folder / ("python.exe" if os.name == "nt" else "python")
        if item["linked"] and not base.exists() and not base.is_symlink():
            yield Check("info", "Base Python", "Linked project uses Termux Python. Global packages are not inventoried.")
            return
        if base.is_symlink() or folder.is_symlink() or not exe.is_file() or not os.access(exe, os.X_OK):
            yield Check("blocked", "Broken Python environment", "Python is missing or inaccessible. Rebuild the linked environment or reimport a managed copy.", "manage")
            return
        config = dependencies.read(base / "pyvenv.cfg") or b""
        if not config or (not item["linked"] and exe.resolve() != Path(sys._base_executable).resolve()):
            yield Check("review", "Python environment changed", "Verify pyvenv.cfg and the Python executable before running the project.", "manage")
        else:
            yield Check("ok", "Python environment", "Executable and virtual environment metadata found.")
    elif plan.kind == "Node.js":
        missing = [cmd for cmd in ("node", "npm") if not shutil.which(cmd)]
        yield Check("blocked" if missing else "ok", "Node.js runtime",
                    "Missing " + ", ".join(missing) + ". Review Node.js in Packages." if missing else "Node and npm are available.",
                    "packages" if missing else "")
    else:
        return
    deps = dependencies.inspect(lib, key)
    missing = [k for k in deps.required if deps.issue(k) == "Missing"]
    different = [k for k in deps.required if deps.issue(k) == "Different version"]
    for names, title in ((missing,"Missing dependencies"), (different,"Version mismatch")):
        if names:
            prefix = "Missing from the project environment" if names is missing else "Installed versions differ from exact pins"
            yield Check("review", title, prefix + " · " + ", ".join(names[:6])
                        + (f" and {len(names)-6} more" if len(names) > 6 else "") + ".", "dependencies", tuple(names))
    if not missing and not different and not deps.warning:
        yield Check("ok", "Declared dependencies", f"{len(deps.required)} direct declarations checked for presence and exact pins. Version ranges are not resolved.", "dependencies")
    if deps.warning:
        yield Check("info" if item["linked"] else "review", "Dependency coverage", deps.warning, "dependencies")



class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()
        self.base = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "base" and attrs.get("href"):
            self.base = True
        if len(self.paths) >= 64:
            return
        if tag in ("img", "script") or (tag == "link" and attrs.get("rel") == "stylesheet"):
            url = urlsplit(attrs.get("href" if tag == "link" else "src") or "")
            if not url.scheme and not url.netloc and url.path:
                self.paths.add(unquote(url.path).lstrip("/"))


def assets(root, content):
    parser = Assets()
    parser.feed(content.decode("utf-8-sig", errors="replace"))
    parser.close()
    if parser.base:
        return Check("info", "Local assets", "Custom base URL. Check relative links in Live preview.", "manage")
    missing = 0
    for path in parser.paths:
        target = root
        for part in path.split("/"):
            if part in ("", "."):
                continue
            if part.startswith(".") or part in ("node_modules", "__pycache__") or "\\" in part or ":" in part:
                missing += 1
                break
            target /= part
            if target.is_symlink():
                missing += 1
                break
        else:
            if not target.is_file():
                missing += 1
    count = len(parser.paths)
    if missing:
        return Check("review", "Unavailable site assets", f"{missing} of {count} checked local references are missing or blocked. Check script, stylesheet and image paths.", "files")
    return Check("ok", "Local assets", f"Checked {count} local image, script and stylesheet references (up to 64).")


SYNTAX = """import sys
try:
    compile(sys.stdin.buffer.read().decode('utf-8-sig'), '<entry>', 'exec')
except SyntaxError as error:
    print(error.lineno or 0)
except (UnicodeError, ValueError, RecursionError):
    print('unknown')
else:
    print('ok')
"""


def syntax(content):
    # Parse text with the launcher's isolated Python, never the project's interpreter.
    try:
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", SYNTAX],
                                input=content, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=3, env=imports.clean_env(), cwd=Path(sys.executable).parent)
        output = result.stdout.strip() if not result.returncode else b""
        if output == b"ok":
            return Check("ok", "Python syntax", "The entry file parses with the launcher’s Python. Imports were not run.")
        if output.isdigit():
            return Check("blocked", "Python syntax error", f"Check the entry file around line {int(output)} using Python {platform.python_version()}.", "files")
    except ERRORS:
        pass
    return Check("info", "Python syntax", "Could not check this file with the launcher’s UTF-8 parser.", "files")


def source_checks(lib, key, item, root):
    plan = item["plan"]
    if not plan.entry or not imports.ENTRY.fullmatch(plan.entry) or not (root / plan.entry).is_file() or (root / plan.entry).is_symlink():
        yield Check("blocked", "Entry file unavailable", "The saved entry is missing or is a link. Restore the original file or review a new import.", "files")
        return
    entry = root / plan.entry
    if plan.kind == "Static" and entry.stat().st_size > dependencies.LIMIT:
        yield Check("info", "Large HTML file", "Entry found. Asset inspection is limited to 256 KiB.", "files")
        return
    content = dependencies.read(entry)
    if content is None:
        raise ValueError()
    yield Check("ok", "Entry file", plan.entry + " · readable regular file.")
    fresh = lib.redetect(root,key,plan,item["linked"])
    if not fresh.command or fresh.command != plan.command or fresh.kind != plan.kind or fresh.scripts != plan.scripts:
        yield Check("blocked", "Launch settings changed", "The current entry, runtime or scripts no longer match the saved launch plan. Review a new import or link.", "manage")
    else:
        yield Check("ok", "Launch configuration", "Detected command and scripts match the saved plan.")
    if plan.kind.startswith("Python"):
        yield syntax(content)
    if plan.kind == "Static":
        yield assets(root, content)


def process_checks(lib, key, plan):
    state = lib.display_status(key)
    if state.get("error"):
        yield Check("blocked", "Unreadable process record", "Check running processes in Termux before recovery. Avoid starting a duplicate.", "logs")
        return
    if state.get("pid"):
        if state.get("orphan"):
            yield Check("review", "Supervisor lost", "The worker survived. Timers and resource limits may no longer apply.", "service")
        elif state.get("retry_at"):
            yield Check("review", "Service retry pending", "Review the last failure before the next restart.", "logs")
        else:
            yield Check("ok", "Process identity", "The saved process still matches the project.", "service")
        port = state["port"]
        if plan.kind in ("Static", "Python web") or plan.port:
            listening = engine.listening(port)
            yield Check("ok" if listening else "review", "Preview port",
                        f"Loopback port {port} accepts connections." if listening else
                        f"No listener on port {port} yet. Check startup time and the configured bind address.", "logs" if not listening else "")
        return
    if state.get("reason") == "Process lost":
        yield Check("review", "Process lost", "The recorded process is gone. Check Android background limits and the last log.", "android")
    code = state.get("exit")
    try:
        hint = last_issue(state, lib.logs(key)) if code not in (None, 0) else None
    except ERRORS:
        hint = None
    if state.get("reason") not in ("Stopped", "Timer ended") and (code not in (None, 0, -15) or hint):
        if hint:
            yield hint
        yield Check("review" if not hint else "info", "Last run failed", f"Exit code {code}. The previous failure may have been fixed since this run.", "logs")
    elif state.get("reason") != "Process lost":
        yield Check("info", "Process stopped", "No active project process. No test launch was performed.")
    try:
        engine.free_port(plan.port)
    except (ValueError, OverflowError):
        yield Check("blocked", "Port unavailable", f"Cannot reserve port {plan.port}. Check Services or change the port in Manage.", "manage")
    else:
        detail = f"Port {plan.port} was available." if plan.port else "Automatic assignment is available."
        yield Check("ok", "Loopback port", detail + " The test socket was released.")


def project(lib, key):
    item = lib.get(key)
    checks = []
    try:
        checks.extend(process_checks(lib, key, item["plan"]))
    except ERRORS:
        checks.append(Check("review", "Process check incomplete", "Inspect the last log and process state.", "logs"))
    try:
        root = lib.source_root(key)
        if not root.is_dir() or root.is_symlink() or not os.access(root, os.R_OK | os.X_OK):
            raise ValueError()
    except ERRORS:
        checks.append(Check("blocked", "Project folder unavailable",
                            "The folder is missing, replaced or inaccessible. Check permissions and review the source before linking again.", "manage"))
    else:
        checks.append(Check("ok", "Project folder", "Linked folder identity verified." if item["linked"] else "Managed source folder is accessible."))
        for fn, issue in ((source_checks, "Source inspection"), (runtime_checks, "Dependency inspection")):
            try:
                checks.extend(fn(lib, key, item, root))
            except ERRORS:
                checks.append(Check("blocked" if fn is source_checks else "review", issue,
                                    "Check for malformed, oversized or inaccessible files in the project and its manifests.", "files"))
    return report("Project diagnostics", checks)


def occupied(lib):
    conflicts = 0
    checked = 0
    for row in lib.items()[:100]:
        try:
            key = row["id"]
            port = lib.get(key)["plan"].port
            if not port or lib.status(key).get("pid"):
                continue
            checked += 1
            try:
                engine.free_port(port)
            except (ValueError, OverflowError):
                conflicts += 1
        except ERRORS + (KeyError, TypeError):
            return Check("review", "Port check incomplete", "A project record is unavailable. Run individual project diagnostics.", "picker")
    return Check("review" if conflicts else "ok" if checked else "info", "Configured ports",
                 f"{conflicts} unavailable · {checked} fixed ports checked among the first 100 projects. Running projects are skipped.", "picker" if conflicts else "")
