"""Local, reviewed Git operations for ordinary project-root repositories."""
from dataclasses import dataclass
from hashlib import sha256
import os
import re
import stat
import subprocess
from threading import Timer

from .imports import clean_env, git_plan

MAX_FILE = 8 * 1024 * 1024
EXCLUDES = ("node_modules/", ".venv/", "__pycache__/", ".pytest_cache/", ".mypy_cache/", ".env")
CHANGED = "Repository changed. Refresh Git and review again."
CONFIG = re.compile(
    r"core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|symlinks|autocrlf|precomposeunicode)"
    r"|user\.(name|email)|remote\..+\.(url|fetch|pushurl|tagopt)|branch\..+\.(remote|merge|description|rebase)"
    r"|pull\.(rebase|ff)|push\.default|init\.defaultbranch|gui\.(wmstate|geometry)", re.I)


def run(root, *args, data=None, limit=2**20):
    """Fix the work tree explicitly, never discover a parent, prompt or contact a remote."""
    from .progress import step
    if args and args[0] in ("status","log","diff","show","commit","add","branch","switch","init","restore","rev-parse"):
        step("Running local Git · "+args[0])
    env = dict(clean_env(), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_LITERAL_PATHSPECS="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", LC_ALL="C")
    cmd = ["git", "--no-pager", "--git-dir=" + str(root / ".git"), "--work-tree=" + str(root),
           "-c", "core.hooksPath=" + os.devnull, "-c", "protocol.allow=never",
           "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
           "-c", "maintenance.auto=false", "-c", "gc.auto=0", "-c", "submodule.recurse=false",
           "-c", "core.attributesFile=" + os.devnull, *args]
    try:
        proc = subprocess.Popen(cmd, cwd=root, env=env, stdout=subprocess.PIPE,
                                stdin=subprocess.PIPE if data else subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise ValueError("Install git in Packages first.") from exc
    timer = Timer(15, proc.kill)
    timer.start()
    try:
        with proc:
            if data:
                proc.stdin.write(data)
                proc.stdin.close()
            result = proc.stdout.read(limit + 1)
            if len(result) > limit:
                proc.kill()
                raise ValueError("Git output too large. Inspect this repository in Terminal.")
    finally:
        timer.cancel()
    if proc.returncode:
        raise ValueError("Git could not complete this step. Check project permissions, locks and Git status in Terminal.")
    return result


def validate(root):
    meta = root / ".git"
    if root.is_symlink() or not root.is_dir():
        raise ValueError(CHANGED)
    if not meta.is_symlink() and not meta.exists():
        return False
    if meta.is_symlink() or not meta.is_dir():
        raise ValueError("Linked Git metadata and external worktrees are unsupported.")
    for path in ("commondir", "config.worktree", "objects/info/alternates", "modules", "worktrees",
                 "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge", "sequencer"):
        if (meta / path).exists():
            raise ValueError("This repository has advanced features or unfinished operations. Use Terminal.")
    # Reject redirected metadata before invoking Git, including ref and object directories.
    stack, count = [meta], 0
    while stack:
        with os.scandir(stack.pop()) as entries:
            for entry in entries:
                count += 1
                if count > 50000:
                    raise ValueError("Large Git database. Use Terminal.")
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                elif not entry.is_file(follow_symlinks=False):
                    raise ValueError("Git metadata must contain only regular files and directories.")
    config = meta / "config"
    if not config.is_file() or config.stat().st_size > 65536 or not (meta / "HEAD").is_file():
        raise ValueError("Incomplete or unsupported Git metadata.")
    keys = run(root, "config", "--no-includes", "--file", str(config), "--null", "--name-only", "--list")
    if any(not CONFIG.fullmatch(k.decode(errors="replace")) for k in keys.split(b"\0") if k):
        raise ValueError("Custom Git settings detected. Use Terminal for this repository.")
    return True


@dataclass(frozen=True)
class Change:
    path: str
    state: str
    staged: bool


@dataclass(frozen=True)
class Repo:
    identity: tuple
    branch: str = ""
    head: str = ""
    changes: tuple = ()
    branches: tuple = ()
    history: tuple = ()
    index: bytes = b""


def inspect(root):
    info = root.stat()
    identity = (str(root), info.st_dev, info.st_ino)
    if not validate(root):
        return Repo(identity)
    meta = root / ".git"
    identity += (meta.stat().st_ino, sha256((meta / "config").read_bytes()).digest())
    status = run(root, "status", "--porcelain=v1", "--no-renames", "-z", "-uall", "--ignore-submodules=all")
    changes = []
    for row in status.split(b"\0"):
        if not row:
            continue
        path = row[3:].decode()
        if not path.isprintable() or row[:2] in (b"AA", b"DD") or b"U" in row[:2]:
            raise ValueError("Resolve conflicts or unusual filenames in Terminal first.")
        for i, code in enumerate(row[:2].decode()):
            if code != " " and (code != "?" or i == 1):
                changes.append(Change(path, code, i == 0))
    raw = (meta / "HEAD").read_text().strip()
    branch = raw.removeprefix("ref: refs/heads/") if raw.startswith("ref: refs/heads/") else ""
    refs = run(root, "for-each-ref", "--format=%(refname:strip=2)%00%(objectname)", "refs/heads/")
    branches = tuple(tuple(row.split("\0")) for row in refs.decode().splitlines())
    head = dict(branches).get(branch, "") if branch else raw
    history = ()
    if head:
        if not re.fullmatch("[a-f0-9]{40,64}", head):
            raise ValueError("Unsupported Git reference.")
        lines = run(root, "log", "-25", "--format=%h %as %s", head, "--").decode(errors="replace")
        history = tuple(row[:240] for row in lines.splitlines())
    index = sha256(run(root, "ls-files", "-s", "-z", limit=4*2**20)).digest()
    return Repo(identity, branch, head, tuple(changes), branches, history, index)


def read_change(root, repo, change):
    if change not in repo.changes:
        raise ValueError(CHANGED)
    parts = change.path.split("/")
    target = root
    for part in parts:
        if part in ("", ".", "..") or part.casefold() == ".git" or "\\" in part or ":" in part:
            raise ValueError("Unsupported path.")
        target /= part
        if target.is_symlink():
            raise ValueError("Link changes require Terminal.")
    if target.is_dir() or (not change.staged and change.state == "D" and target.exists()):
        raise ValueError("This path was replaced or contains a directory. Review it in Terminal.")
    content = None
    if not change.staged and change.state != "D":
        info = target.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
            raise ValueError("Only regular files up to 8 MiB can be staged here.")
        with target.open("rb") as stream:
            content = stream.read(MAX_FILE + 1)
        if len(content) != info.st_size:
            raise ValueError(CHANGED)
    if change.state == "?":
        patch = content
    else:
        cached = ["--cached"] if change.staged else []
        patch = run(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", *cached,
                    "--", change.path, limit=MAX_FILE)
    text = ("Binary file" if b"\0" in patch else patch[:32768].decode(errors="replace")
            + ("\n… Preview limited to 32 KiB" if len(patch) > 32768 else ""))
    return text or "No text changes", sha256(patch).digest(), sha256(content or b"").digest()


def commit_details(root, repo, position):
    if not repo.head or not 0 <= position < len(repo.history) or inspect(root) != repo:
        raise ValueError(CHANGED)
    short = repo.history[position].split(" ", 1)[0]
    if not re.fullmatch("[a-f0-9]{4,64}", short):
        raise ValueError(CHANGED)
    result = run(root, "show", "--no-ext-diff", "--no-textconv", "--no-renames",
                 "--format=%h · %as%n%an%n%n%B", "--stat", "--patch", short, "--", limit=MAX_FILE)
    return result[:32768].decode(errors="replace")


def apply(root, repo, action, args=(), *, level=0):
    if level != 2:
        raise PermissionError("Git metadata requires both session write permissions.")
    if inspect(root) != repo:
        raise ValueError(CHANGED)
    if action == "init" and len(repo.identity) == 3:
        run(root, "init", "--quiet", "--template=", "-b", "main")
        info = root / ".git/info"
        info.mkdir(exist_ok=True)
        with (info / "exclude").open("x", encoding="utf-8") as file:
            file.write("\n".join(EXCLUDES) + "\n")
        return
    if not repo.branch:
        raise ValueError("A local branch is required.")
    if action == "file":
        change, reviewed = args
        if read_change(root, repo, change) != reviewed:
            raise ValueError(CHANGED)
        if not change.staged:
            run(root, "update-index", "--add", "--remove", "--", change.path)
        elif repo.head:
            run(root, "restore", "--staged", "--", change.path)
        else:
            run(root, "rm", "--cached", "--", change.path)
    elif action == "commit":
        name, email, message = args
        if (not name.strip() or not message.strip() or not re.fullmatch(r"[^@\s]+@[^@\s]+", email)
                or any(not s.isprintable() or len(s) > 200 for s in args)
                or any(c in name + email for c in "<>")):
            raise ValueError("Enter a name, email and one-line summary up to 200 characters each.")
        if not any(c.staged for c in repo.changes):
            raise ValueError("Stage a change first.")
        tree = run(root, "write-tree").decode().strip()
        if inspect(root) != repo:
            raise ValueError(CHANGED)
        parent = ["-p", repo.head] if repo.head else []
        oid = run(root, "-c", "user.name=" + name, "-c", "user.email=" + email,
                  "commit-tree", tree, *parent, data=(message + "\n").encode()).decode().strip()
        run(root, "update-ref", "-m", "commit: " + message, "refs/heads/" + repo.branch,
            oid, repo.head or "0" * len(oid))
    elif action in ("create", "switch") and repo.head and not repo.changes:
        branch, = args
        git_plan("https://github.com/example/project", branch, root)
        if not branch or branch == "HEAD" or branch == repo.branch:
            raise ValueError("Choose a different branch name.")
        if action == "create":
            run(root, "switch", "--no-overwrite-ignore", "-c", branch)
        else:
            target = dict(repo.branches).get(branch)
            if not target:
                raise ValueError(CHANGED)
            entries = run(root, "ls-tree", "-rz", target)
            if any(not row.startswith((b"100644 ", b"100755 ")) for row in entries.split(b"\0") if row):
                raise ValueError("This branch contains links or submodules. Switch in Terminal.")
            run(root, "switch", "--no-guess", "--no-overwrite-ignore", branch)
    else:
        raise ValueError("Commit changes and use a clean working tree before switching branches.")
