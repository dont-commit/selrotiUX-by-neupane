"""Private catalogue, reviewed installs and process management."""
from contextlib import contextmanager, closing
from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import signal
import socket
import sqlite3
import subprocess
from .progress import step, Output
import sys
import threading
import time
import re

from . import imports, runner, organize, transfer, guest
from .file_access import Access


@dataclass
class Candidate:
    key: str
    name: str
    source: str
    plan: imports.Plan
    icon: str = "auto"
    replaces: str = ""
    link: tuple = ()
    setup: tuple = ()


def accepts_args(plan):
    return (plan.kind.startswith("Python") or
            (plan.kind == "Node.js" and plan.command[:1] == ["node"]))


def free_port(requested):
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", requested))
            return sock.getsockname()[1]
    except OSError as exc:
        raise ValueError(f"Port {requested} unavailable. Choose another port.") from exc


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=.15):
            return True
    except OSError:
        return False


def environment(port, venv=None):
    env = dict(imports.clean_env(), PORT=str(port), HOST="127.0.0.1", HOSTNAME="127.0.0.1",
               PYTHONUNBUFFERED="1", PYTHONNOUSERSITE="1", PIP_DISABLE_PIP_VERSION_CHECK="1",
               PIP_NO_INPUT="1", PIP_CONFIG_FILE=os.devnull, npm_config_global="false",
               npm_config_ignore_scripts="true", npm_config_userconfig=os.devnull)
    if venv:
        env["VIRTUAL_ENV"] = str(venv)
        env["PATH"] = str(venv / ("Scripts" if os.name == "nt" else "bin")) + os.pathsep + env.get("PATH", "")
    return env


def reap(proc):
    threading.Thread(target=proc.wait, daemon=True).start()


class Library:
    def __init__(self, base):
        self.base = Path(base).absolute()
        self.inbox = self.base / "inbox"
        self.sources = self.base / "projects"
        self.meta = self.base / "records"
        self.envs = self.base / "runtimes"
        for path in (self.inbox, self.sources, self.meta, self.envs):
            if path.is_symlink():
                raise ValueError("Linked workspace folders are blocked.")
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.index = self.meta / "projects.sqlite3"
        with self.db() as db:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("Catalogue damaged. Check --list-backups.")
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2, 3, 4, 5):
                raise ValueError("Unknown project catalogue version.")
            if version == 0:
                db.execute("""CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY, name TEXT, source TEXT, plan TEXT, trusted INTEGER DEFAULT 0,
                    opened TEXT DEFAULT '', archived INTEGER DEFAULT 0)""")
                db.execute("PRAGMA user_version=1")
            if version < 2:
                organize.migrate(db)
            if version < 3:
                db.execute("ALTER TABLE projects ADD COLUMN icon TEXT NOT NULL DEFAULT 'auto'")
                db.execute("PRAGMA user_version=3")
            if version < 4:
                db.execute("ALTER TABLE projects ADD COLUMN previous TEXT")
                db.execute("ALTER TABLE projects ADD COLUMN on_close INTEGER DEFAULT 0")
                db.execute("ALTER TABLE projects ADD COLUMN ram_limit INTEGER DEFAULT 0")
                db.execute("ALTER TABLE projects ADD COLUMN log_kib INTEGER DEFAULT 512")
                db.execute("CREATE TABLE history(id INTEGER PRIMARY KEY, project TEXT, command TEXT, at TEXT)")
                db.execute("PRAGMA user_version=4")
            if version < 5:
                organize.playful_layout(db)
                db.execute("PRAGMA user_version=5")
            organize.add_tools(db)
            db.execute("CREATE INDEX IF NOT EXISTS project_order ON projects(archived,position)")
            db.execute("CREATE INDEX IF NOT EXISTS project_recent ON projects(archived,opened DESC,position)")
            db.execute("CREATE TABLE IF NOT EXISTS linked_roots (project TEXT PRIMARY KEY,path TEXT,dev TEXT,ino TEXT)")
        self.organizer = organize.Organizer(self)

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.index, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def folder(self, key, parent=None):
        if not re.fullmatch("[0-9a-f]{24}", key):
            raise ValueError("Invalid project ID.")
        path = (parent or self.meta) / key
        if path.is_symlink():
            raise ValueError("Linked project roots are blocked.")
        return path

    def items(self):
        with self.db() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM projects WHERE archived=0 ORDER BY position, rowid")]

    def project_names(self, keys=None):
        sql = "SELECT id,name FROM projects WHERE archived=0"
        if keys is not None:
            if not keys:
                return {}
            sql += " AND id IN (" + ",".join("?" for _ in keys) + ")"
        with self.db() as db:
            return dict(db.execute(sql + " ORDER BY position,rowid", keys or ()))

    def launcher_page(self,offset,size,mode="all",collection=None):
        """Keep the count and visible slice in the same read snapshot."""
        where = "archived=0"
        params = ()
        if collection is not None:
            where += " AND collection=?"
            params = (collection,)
        if mode == "starred":
            where += " AND favourite=1"
        if mode == "recent":
            where += " AND opened<>''"
        order = "opened DESC,position,rowid" if mode == "recent" else "position,rowid"
        with self.db() as db:
            db.execute("BEGIN")
            total = db.execute("SELECT count(*) FROM projects WHERE "+where,params).fetchone()[0]
            offset = min(offset,max(0,total-1)//size*size)
            rows = db.execute(f"""SELECT id,name,plan,collection,icon,favourite,opened
                FROM projects WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?""",(*params,size,offset))
            return total,offset,[dict(row) for row in rows]

    def get(self, key):
        self.folder(key)
        with self.db() as db:
            row = db.execute("SELECT * FROM projects WHERE id=? AND archived=0", (key,)).fetchone()
            link = db.execute("SELECT path FROM linked_roots WHERE project=?", (key,)).fetchone()
        if not row:
            raise ValueError("Project is no longer registered.")
        data = dict(row)
        data["linked"] = link[0] if link else ""
        data["plan"] = imports.Plan(**json.loads(data["plan"]))
        return data

    def link_identity(self, path):
        access = Access(self.base)
        if (path in access.locations.values() or access.required(path) != 1
                or access.root(path) not in (access.home, access.shared)):
            raise ValueError("Choose a project subfolder outside protected or managed locations.")
        with access.directory(path) as fd:
            info = os.fstat(fd)
        return (str(path), str(info.st_dev), str(info.st_ino))

    def source_root(self, key):
        with self.db() as db:
            row = db.execute("SELECT path,dev,ino FROM linked_roots WHERE project=?", (key,)).fetchone()
            if not row:
                saved = db.execute("SELECT plan FROM projects WHERE id=?", (key,)).fetchone()
                if saved:
                    plan = imports.Plan(**json.loads(saved[0]))
                    if plan.distro:
                        return guest.source(plan,key)
                return self.folder(key, self.sources)
        root = Path(row[0])
        if tuple(row) != self.link_identity(root):
            raise ValueError("Linked folder replaced. Unlink and review it again.")
        return root

    def detect_link(self, root, key, entry, port):
        plan = imports.detect(root, self.folder(key, self.envs), entry, port)
        if plan.entry and (root / plan.entry).is_symlink():
            raise ValueError("Choose a regular entry file.")
        plan.install = []
        if plan.kind.startswith("Python"):
            local = root / ".venv/bin/python"
            plan.command[0] = str(local) if local.is_file() else sys._base_executable
            plan.command.insert(1, "-B")
        if plan.command:
            plan.reason = ("Runs from the original folder. No dependencies will be installed. "
                           "Check the command and trust the folder before each run.")
        return plan

    def stage_link(self, root, entry=""):
        link = self.link_identity(root)
        key = secrets.token_hex(12)
        plan = self.detect_link(root, key, entry, 0)
        return Candidate(key, root.name[:64], "Files · " + str(root), plan, link=link)

    def archives(self):
        return sorted(p.name for p in self.inbox.iterdir()
                      if p.suffix.lower() == ".zip" and p.is_file() and not p.is_symlink())

    def stage(self, source, branch="", name="", entry="", port=0):
        key = secrets.token_hex(12)
        root = self.folder(key, self.sources)
        info = {}
        try:
            if source.lower().startswith("https://"):
                step("Downloading the selected branch from GitHub")
                default = imports.clone(source, branch, root)
            else:
                if source not in self.archives():
                    raise ValueError("Choose a ZIP from the private inbox.")
                step("Validating and extracting the ZIP archive")
                imports.unpack(self.inbox / source, root)
                info = transfer.metadata(root)
                default = info.get("name", Path(source).stem)
                entry = entry or info.get("entry", "")
                port = port or info.get("port", 0)
            title = name.strip() or default[:64]
            if not title or len(title) > 64 or not title.isprintable():
                raise ValueError("Use a project name of 1–64 printable characters.")
            step("Looking for project entry points and dependencies")
            plan = imports.detect(root, self.folder(key, self.envs), entry, port)
            return Candidate(key, title, source, plan, info.get("icon", "auto"))
        except Exception:
            if root.is_dir() and not root.is_symlink():
                shutil.rmtree(root)
            raise

    def stage_file(self, name, content):
        suffix = Path(name).suffix.lower()
        if suffix not in (".py", ".js", ".mjs", ".cjs", ".html", ".htm"):
            raise ValueError("Choose Python, JavaScript or HTML.")
        key = secrets.token_hex(12)
        root = self.folder(key, self.sources)
        title = Path(name).stem[:64]
        if not title.isprintable() or not title.strip():
            raise ValueError("Choose a file with a printable name.")
        entry = "index.html" if suffix in (".html", ".htm") else "main" + suffix
        root.mkdir(mode=0o700)
        try:
            with (root / entry).open("xb") as stream:
                stream.write(content)
            plan = imports.detect(root, self.folder(key, self.envs), entry)
            return Candidate(key, title, "Files · " + name, plan)
        except Exception:
            shutil.rmtree(root)
            raise

    def discard(self, candidate):
        if candidate.link:
            return
        with self.db() as db:
            if db.execute("SELECT 1 FROM projects WHERE id=?", (candidate.key,)).fetchone():
                raise ValueError("Cannot discard a registered project.")
        if self.folder(candidate.key).exists():
            return  # Retain evidence and environments after an attempted install.
        shutil.rmtree(self.folder(candidate.key, self.sources))

    def target(self, candidate, name):
        if candidate.link:
            raise ValueError("Linked projects keep their original folder.")
        key, plan = candidate.key, candidate.plan
        root = self.folder(key,self.sources)
        candidate.plan = (guest.detect(root,key,plan.entry,plan.port,name) if name else
                          imports.detect(root,self.folder(key,self.envs),plan.entry,plan.port))
        candidate.setup = ()
        return candidate

    def redetect(self, root, key, plan, linked):
        if linked:
            return self.detect_link(root,key,plan.entry,plan.port)
        if plan.distro:
            return guest.detect(root,key,plan.entry,plan.port,plan.distro)
        return imports.detect(root,self.folder(key,self.envs),plan.entry,plan.port)

    def install(self, candidate, approved=False):
        step("Rechecking the source and reviewed commands")
        key, plan = candidate.key, candidate.plan
        root = self.folder(key, self.sources)
        if plan.compatibility == "Unsupported" or not plan.command:
            raise ValueError(plan.reason)
        if (plan.install or plan.distro or candidate.replaces or candidate.link) and not approved:
            raise PermissionError("Review installation commands before continuing.")
        if candidate.replaces:
            step("Backing up the existing project before replacement")
            transfer.export(self, candidate.replaces)
        if candidate.link:
            root = Path(candidate.link[0])
            if self.link_identity(root) != candidate.link:
                raise ValueError("Folder changed. Review it again.")
        fresh = self.redetect(root,key,plan,candidate.link)
        if candidate.setup and (not plan.distro or candidate.setup != tuple(guest.setup(plan))):
            raise ValueError("Runtime requirements changed. Inspect again.")
        if fresh != plan:
            raise ValueError("Source plan changed. Inspect the project again.")
        folder = self.folder(key)
        folder.mkdir(mode=0o700)
        runner.append(folder, f"Import {candidate.source}")
        if plan.distro:
            step("Copying the project into the selected Linux container")
            root = guest.place(plan,key,root)
        commands = [*candidate.setup,*plan.install]
        for index,command in enumerate(commands):
            label = ("Refreshing Linux package lists" if tuple(command[:2])==("apt-get","update") else
                     "Installing Linux runtimes" if command[0]=="apt-get" else
                     "Creating the Python environment" if "venv" in command else
                     "Installing "+plan.kind+" dependencies")
            step(f"Step {index+1} of {len(commands)} · "+label)
            if plan.distro:
                command = guest.wrap(plan,key,command,plan.port,system=index<len(candidate.setup))
            with self.db() as db:
                self.audit(db, key, command)
            runner.append(folder, "$ " + shlex.join(command))
            venv = self.folder(key, self.envs) if not plan.distro and plan.kind.startswith("Python") and command[0] != sys.executable else None
            proc = subprocess.Popen(command, cwd=Path.home() if plan.distro else root, env=environment(plan.port, venv), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
            thread = threading.Thread(target=runner.drain, args=(proc.stdout, folder, Output().feed), daemon=True)
            thread.start()
            try:
                code = proc.wait(timeout=900 if plan.distro else 240)
            except subprocess.TimeoutExpired:
                runner.terminate(proc.pid)
                proc.wait()
                raise ValueError("Dependency installation timed out.")
            finally:
                thread.join(2)
            if code:
                raise ValueError("Install failed. " + self.logs(key)[-500:])
        step("Saving the project and its launch configuration")
        with self.db() as db:
            db.execute("""INSERT INTO projects(id,name,source,plan,icon,position)
                       VALUES(?,?,?,?,?,(SELECT coalesce(max(position),-1)+1 FROM projects))""",
                       (key, candidate.name, candidate.source, json.dumps(plan.data()), candidate.icon))
            if candidate.replaces:
                transfer.switch(db, self, candidate.replaces, key)
            if candidate.link:
                db.execute("INSERT INTO linked_roots VALUES (?,?,?,?)", (key, *candidate.link))
            organize.record(db, key, "Installed")
        self.config(key)
        return key

    @staticmethod
    def audit(db, key, command):
        db.execute("INSERT INTO history(project,command,at) VALUES(?,?,datetime('now','localtime'))",
                   (key, shlex.join(command)))
        db.execute("DELETE FROM history WHERE id <= (SELECT max(id) FROM history)-200")

    def history(self, key=None):
        with self.db() as db:
            return db.execute("SELECT * FROM history WHERE ? IS NULL OR project=? ORDER BY id DESC LIMIT 40",
                              (key, key)).fetchall()

    def rules(self, key, on_close, ram_limit, log_kib):
        self.get(key)
        if on_close not in (0, 1) or ram_limit not in (0, 128, 256, 512, 1024) or log_kib not in (128, 512, 2048):
            raise ValueError("Invalid project rule.")
        with self.db() as db:
            db.execute("UPDATE projects SET on_close=?, ram_limit=?, log_kib=? WHERE id=?",
                       (on_close, ram_limit, log_kib, key))

    def close_projects(self):
        errors = []
        for row in self.items():
            if row["on_close"]:
                try:
                    self.stop(row["id"])
                except (ValueError, OSError, sqlite3.Error) as exc:
                    errors.append(f'{row["name"]} · {exc}')
        if errors:
            print("Check projects that could not be stopped", *errors, sep="\n", file=sys.stderr)

    def config(self, key):
        data = self.get(key)
        path = self.folder(key) / "project.json"
        info = {"version": 1, "name": data["name"], "source": data["source"],
                "entry": data["plan"].entry, "port": data["plan"].port}
        path.write_text(json.dumps(info, indent=2), encoding="utf-8")

    def status(self, key):
        return runner.state(self.folder(key))

    def display_status(self, key):
        """A broken record may affect one tile. Mutations still require strict status()."""
        try:
            return self.status(key)
        except (OSError, ValueError) as exc:
            return {"error": str(exc)}

    def opened(self, key):
        with self.db() as db:
            if db.execute("UPDATE projects SET opened=datetime('now','localtime') WHERE id=? AND archived=0",
                          (key,)).rowcount:
                organize.record(db, key, "Opened")

    def logs(self, key):
        path = self.folder(key) / "output.log"
        if not path.exists() or path.is_symlink():
            return ""
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 12000))
            return stream.read(12000).decode(errors="replace")

    def update(self, key, *, port=None, trusted=None, archive=False):
        self.get(key)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if trusted is not None:
                db.execute("UPDATE projects SET trusted=? WHERE id=?", (int(trusted), key))
            if archive or port is not None:
                if self.status(key).get("pid"):
                    raise ValueError("Stop the project first.")
                if archive:
                    db.execute("UPDATE projects SET archived=1 WHERE id=?", (key,))
                    organize.record(db, key, "Uninstalled")
                else:
                    if type(port) is not int or (port and not 1024 <= port <= 65535):
                        raise ValueError("Port must be 1024–65535 or automatic.")
                    plan = self.get(key)["plan"]
                    plan.port = port
                    db.execute("UPDATE projects SET plan=?, trusted=0 WHERE id=?", (json.dumps(plan.data()), key))
        if port is not None:
            self.config(key)

    def needs_approval(self, key, mode):
        item = self.get(key)
        if item["linked"] or item["plan"].distro:
            return True
        return item["plan"].kind != "Static" and (mode != "standard" or not item["trusted"])

    def launch(self, key, mode, approved=False, restart=False, expected=None, args=(), terminal=None,
               service=None, previous=None):
        if os.name != "posix":
            raise RuntimeError("Process launch requires Termux.")
        import fcntl
        folder = self.folder(key)
        root = self.source_root(key)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            item = self.get(key)
            plan = item["plan"]
            options = []
            if service is not None:
                retries, seconds = service
                if (not approved or expected is None or terminal is not None or args
                        or type(retries) is not int or retries not in (0, 1, 3)
                        or type(seconds) is not int or seconds not in (0, 900, 3600, 14400)
                        or (item["linked"] and retries)):
                    raise PermissionError("Review the service command and background rules.")
                options = ["--service", str(retries), str(seconds)]
            if terminal is not None and (not approved or expected is None or plan.kind == "Static"):
                raise PermissionError("Approve the terminal command first.")
            if args and (not approved or expected is None or not accepts_args(plan)):
                raise PermissionError("Review script arguments before launch.")
            if expected is not None and plan != expected:
                raise ValueError("Settings changed. Review the current launch command.")
            prior = self.status(key)
            if previous is not None and previous != (prior.get("pid"), prior.get("start")):
                raise ValueError("Process changed. Refresh Services before continuing.")
            if service is not None and prior.get("interactive"):
                raise ValueError("End the interactive session before starting a service.")
            if prior.get("pid") and not restart:
                if terminal is not None:
                    raise ValueError("Stop this project before starting an interactive session.")
                return prior
            if self.needs_approval(key, mode) and not approved:
                raise PermissionError("Approve the launch command first.")
            fresh = self.redetect(root,key,plan,item["linked"])
            if (not fresh.command or fresh.command != plan.command or fresh.kind != plan.kind
                    or fresh.scripts != plan.scripts):
                raise ValueError("Launch configuration changed. Inspect a fresh import before running.")
            if restart:
                self.stop(key, restarting=True, expected=previous)
            with (folder / "owner.lock").open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise ValueError("Project is already starting or stopping.")
                port = free_port(plan.port)
                cmd = [arg.replace("{port}", str(port)) for arg in plan.command]
                if plan.distro:
                    cmd = guest.wrap(plan,key,cmd,port)
                self.audit(db, key, cmd)
                if options:
                    runner.append(folder, f"Service · {retries} retries · timer {seconds}s")
                runner.append(folder, f"PORT={port} $ " + shlex.join(cmd))
                runner.record(folder, starting=True)
                venv = self.folder(key, self.envs) if not plan.distro and plan.kind.startswith("Python") else None
                if item["linked"] and venv:
                    venv = root / ".venv" if (root / ".venv/bin/python").is_file() else None
                env = environment(port, venv)
                if terminal is not None:
                    env["TERM"] = "xterm-256color"
                proc = subprocess.Popen([sys.executable, "-I", str(Path(runner.__file__).resolve()),
                                         str(folder), str(port), str(item["ram_limit"]), str(item["log_kib"]), *options, *cmd, *args],
                                        pass_fds=(lock.fileno(),), env=env, cwd=Path.home() if plan.distro else root,
                                        stdin=terminal.slave if terminal is not None else subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, start_new_session=True)
            if terminal is None:
                reap(proc)
            else:
                terminal.attach(proc)
            db.execute("UPDATE projects SET opened=datetime('now','localtime') WHERE id=?", (key,))
            organize.record(db, key, "Restarted" if restart else "Launched")
            for _ in range(120):
                data = self.status(key)
                if data.get("pid") or data.get("exit") is not None:
                    break
                time.sleep(.025)
            else:
                raise ValueError("No startup response. Check Logs before retrying.")
        if data.get("pid") and terminal is None and service is None:
            for _ in range(45):
                if listening(port) or not self.status(key).get("pid"):
                    break
                time.sleep(.045)
        # A short script may exit before the supervisor finishes draining its output.
        result = self.status(key)
        for _ in range(14):
            if result.get("reason") != "Process lost":
                break
            time.sleep(.025)
            result = self.status(key)
        return result

    def stop(self, key, restarting=False, expected=None):
        folder = self.folder(key)
        current = self.status(key)
        pid = current.get("pid")
        if expected is not None and expected != (pid, current.get("start")):
            raise ValueError("Process changed. Refresh Services.")
        if not pid:
            return
        # A supervisor handles its own child group, including a paused worker.
        signals = (signal.SIGTERM,) if current.get("service") else (signal.SIGTERM, signal.SIGKILL)
        for sig in signals:
            if runner.identity(pid) == current["start"]:
                try:
                    os.killpg(pid, sig)
                except ProcessLookupError:
                    pass
            for _ in range(120 if current.get("service") else 40):
                if self.status(key).get("pid") != pid:
                    break
                time.sleep(.05)
            else:
                continue
            break
        else:
            raise ValueError("Could not confirm termination.")
        import fcntl
        with (folder / "owner.lock").open("a") as lock:
            for _ in range(40):
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if not restarting:
                        with self.db() as db:
                            organize.record(db, key, "Stopped")
                    return
                except BlockingIOError:
                    time.sleep(.05)
        raise ValueError("Process owner is still cleaning up.")

    def url(self, key):
        data = self.status(key)
        if data.get("pid") and (not data.get("service") or data.get("worker")) and listening(data["port"]):
            return f"http://127.0.0.1:{data['port']}/"
        return None
