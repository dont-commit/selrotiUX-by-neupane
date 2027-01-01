"""Checks and explicitly reviewed transactions for the Termux host."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from . import __version__, dashboard, imports, progress

PACKAGES = ("python", "nodejs-lts", "nodejs")
PROTECTED = {"python", "python-pip", "apt", "dpkg", "bash", "coreutils", "termux-tools",
             "termux-exec", "termux-api", "openssh", "openssh-sftp-server", "ca-certificates",
             "git", "unzip", "npm", "termux-am"}
APT_NAME = re.compile(r"[a-z0-9][a-z0-9.+-]{0,127}")
PLUGINS = {
    "api": ("API", "Battery and Android file picker", "Install the termux-api package too. Grant only permissions for features you use. Refresh here to test battery access."),
    "boot": ("Boot", "Run scripts after boot", "Open Boot once and allow autostart if required. Test a harmless script in ~/.termux/boot after a reboot. Check battery restrictions if it fails."),
    "float": ("Float", "Floating terminal", "Allow display over other apps. Open Float and check that a terminal appears. Review Android overlay settings if blocked."),
    "styling": ("Styling", "Terminal fonts and colours", "Long press the Termux terminal, then choose More and Style. Check the preview. Reopen Termux if the menu is missing."),
    "tasker": ("Tasker", "Automation", "Requires Tasker or a compatible host. Grant the host Run commands in Termux permission only if trusted. Test a script in ~/.termux/tasker that prints a message."),
    "widget": ("Widget", "Home screen shortcuts", "Add a trusted executable to ~/.shortcuts and place the widget on Home. Refresh the widget and check the script permission if missing."),
}


class SimulationError(ValueError):
    """Retain the dependency evidence locally without exposing a full log in errors."""
    def __init__(self, output):
        self.output = output[:131072]
        super().__init__(output[-600:] or "Unable to simulate this installation.")


def run(argv, timeout=12):
    env = dict(imports.clean_env(), LC_ALL="C", DEBIAN_FRONTEND="noninteractive")
    if (progress.current.get() and os.name=="posix"
            and any(arg in ("apt-get","/usr/bin/apt-get") for arg in argv)):
        if "-s" in argv:
            progress.step("Simulating package changes")
            code,output = progress.stream(argv,env,timeout,full=True)
            if code:
                raise SimulationError(output)
            return output
        progress.step("Starting the reviewed package operation")
        return progress.packages(argv,env,timeout)
    if argv[0] in ("apt-cache","dpkg-query","apt"):
        progress.step({"apt-cache":"Reading local package candidates","dpkg-query":"Checking installed versions",
                       "apt":"Checking for available upgrades"}[argv[0]])
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, env=env, timeout=timeout, text=True, errors="replace")
    if result.returncode:
        if "-s" in argv and any(arg in ("apt-get","/usr/bin/apt-get") for arg in argv):
            raise SimulationError(result.stdout)
        raise ValueError(result.stdout[-600:] or "Termux could not run this check.")
    return result.stdout.strip()


def packages():
    raw = run(["apt-cache", "policy", *PACKAGES])
    info = {name: ("unknown", "unknown") for name in PACKAGES}
    for name, current, available in re.findall(r"(?m)^([\w-]+):\s+Installed: (\S+)\s+Candidate: (\S+)", raw):
        if name in PACKAGES:
            info[name] = (current, available)
    if info["python"][0] in ("unknown", "(none)"):
        raise ValueError("Python package information unavailable. Check Termux package sources.")
    return info


@dataclass(frozen=True)
class Transaction:
    command: tuple
    changes: tuple


@dataclass(frozen=True)
class Package:
    name: str
    current: str = ""
    candidate: str = ""
    summary: str = ""
    protected: bool = False
    update: bool = False


def catalogue():
    """Read the local indexes once. APT policy and simulation decide the final version."""
    installed = {}
    fmt = r"${Package}|${Version}|${db:Status-Status}|${Essential}\n"
    for line in run(["dpkg-query", "-W", "-f=" + fmt]).splitlines():
        name, version, state, essential = line.split("|")
        if state == "installed" and APT_NAME.fullmatch(name):
            installed[name] = (version, essential == "yes" or name in PROTECTED)
    newer = {}
    for line in run(["apt", "list", "--upgradable"]).splitlines():
        match = re.match(r"^([a-z0-9.+-]+)/\S+\s+(\S+)", line)
        if match and match[1] in installed:
            newer[match[1]] = match[2]
    available = {}
    for block in run(["apt-cache", "dumpavail"], timeout=25).split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines()
                      if line.startswith(("Package: ", "Version: ", "Description: ")))
        name = fields.get("Package", "")
        if APT_NAME.fullmatch(name):
            available[name] = (fields.get("Version", ""), fields.get("Description", "")[:220])
    rows = {}
    for name in sorted(installed.keys() | available.keys()):
        current, protected = installed.get(name, ("", False))
        version, description = available.get(name, ("", ""))
        rows[name] = Package(name, current, newer.get(name, version), description, protected, name in newer)
    return rows


def plan(lib, name, action):
    if not APT_NAME.fullmatch(name) or action not in ("install", "update", "remove", "refresh"):
        raise ValueError("Unknown package action.")
    if action == "refresh":
        return Transaction(("apt-get", "update"), ("Refresh package lists from configured Termux mirrors.",))
    if name in PACKAGES:
        current, available = packages()[name]
    else:
        item = catalogue().get(name)
        if not item or (action == "remove" and item.protected):
            raise ValueError("Package unavailable or protected by Termux.")
        raw = run(["apt-cache", "policy", name])
        match = re.search(r"(?m)^" + re.escape(name) + r":\s+Installed: (\S+)\s+Candidate: (\S+)", raw)
        if not match:
            raise ValueError("No package candidate. Reload package lists.")
        current, available = match.groups()
    if current == "unknown" or (action == "install") != (current == "(none)"):
        raise ValueError("Package status changed. Reload package lists.")
    for item in lib.items():
        state = lib.status(item["id"])
        if state.get("pid") or state.get("starting"):
            raise ValueError("Stop running projects before changing Termux packages.")
        if action == "remove" and name in ("nodejs", "nodejs-lts") and lib.get(item["id"])["plan"].kind == "Node.js":
            raise ValueError("A project still uses Node.js. Keep this runtime installed.")
    if action == "remove":
        if name == "python":
            raise ValueError("Python runs selrotiUX and must remain installed.")
        args = ["remove", name]
    else:
        if not re.fullmatch(r"[0-9A-Za-z.+:~-]+", available) or available == "unknown":
            raise ValueError("No matching package. Refresh package lists.")
        args = ["--no-remove", "install", name + "=" + available]
    result = run(["apt-get", "-s", *args])
    changes = tuple(line for line in result.splitlines() if line.startswith(("Inst ", "Remv ", "Conf ")))
    removals = [s.split()[1] for s in changes if s.startswith("Remv ")]
    if (removals != ([name] if action == "remove" else [])
            or any(line.startswith("Purg ") for line in result.splitlines())
            or (action == "remove" and len(changes) != 1)):
        raise ValueError("This operation affects other packages. Review it manually in Termux.")
    return Transaction(("apt-get", "-y", *args), changes)


def apply(lib, name, action, reviewed):
    if not reviewed.changes or plan(lib, name, action) != reviewed:
        raise ValueError("Package plan changed. Review it again.")
    with lib.db() as db:
        lib.audit(db, "Termux", reviewed.command)
    return run(list(reviewed.command), timeout=600)[-1400:]


def companions():
    result = {}
    for key in PLUGINS:
        try:
            query = subprocess.run(["pm", "path", "com.termux." + key], timeout=4,
                                   capture_output=True, text=True)
            status = "Installed" if "package:" in query.stdout else "Not detected"
            if query.stderr and query.returncode:
                status = "Detection restricted"
        except (OSError, subprocess.SubprocessError):
            status = "Check Android settings"
        if key == "api":
            if not shutil.which("termux-battery-status"):
                status += " · command missing"
            else:
                level = dashboard.battery()[0]
                status += " · " + ("battery check failed" if level == "Unavailable" else "battery " + level)
        result[key] = status
    return result


def version(tag):
    match = re.fullmatch(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})(?:(a|b|rc)(\d{1,5}))?", tag)
    if not match:
        raise ValueError("Unrecognized release tag. Compare it manually on GitHub.")
    return (*map(int, match.groups()[:3]), ("a", "b", "rc", None).index(match[4]), int(match[5] or 0))


def release(repository):
    imports.git_plan(repository, "", Path("unused"))
    owner, repo = imports.REPO.fullmatch(repository).groups()
    repo = repo.removesuffix(".git")
    request = Request(f"https://api.github.com/repos/{owner}/{repo}/releases?per_page=20",
                      headers={"Accept": "application/vnd.github+json", "User-Agent": "selrotiUX"})
    # An optional read-only token stays in the launcher's environment.
    token = os.environ.get("SELROTI_RELEASE_TOKEN")
    if token:
        request.add_unredirected_header("Authorization", "Bearer " + token)
    try:
        with urlopen(request, timeout=12) as response:
            entries = json.loads(response.read(512 * 1024))
    except HTTPError as exc:
        raise ValueError(f"GitHub returned {exc.code}. Check the repository, read access and rate limit.") from exc
    releases = []
    if isinstance(entries, list):
        for item in entries:
            if not isinstance(item, dict) or item.get("draft"):
                continue
            tag = str(item.get("tag_name"))
            try:
                releases.append((version(tag), tag, str(item.get("body") or "")[:2400]))
            except ValueError:
                continue
    if not releases:
        raise ValueError("No compatible releases found. Check GitHub Releases manually.")
    newest, tag, notes = max(releases)
    return ("Update available" if newest > version(__version__) else "Up to date", tag, notes)


def process_metrics(lib, key):
    """Sample the verified leader only, never aggregate unrelated Termux processes."""
    state = lib.status(key)
    if not state.get("pid"):
        return "Stopped"
    pid = state.get("worker") if state.get("service") else state["pid"]
    if not pid:
        return "Waiting for worker"
    try:
        stat = (Path("/proc") / str(pid) / "stat").read_bytes().rsplit(b") ", 1)[1].split()
        ticks = os.sysconf("SC_CLK_TCK")
        age = time.clock_gettime(time.CLOCK_BOOTTIME) - int(stat[19]) / ticks
        cpu = (int(stat[11]) + int(stat[12])) * 100 / ticks / max(.01, age)
        ram = int(stat[21]) * os.sysconf("SC_PAGE_SIZE") / 2**20
        if lib.status(key) == state:
            return f"{ram:.1f} MiB RAM · {cpu:.1f}% CPU since launch"
    except (AttributeError, IndexError, OSError, ValueError):
        pass
    return "Process metrics unavailable"
