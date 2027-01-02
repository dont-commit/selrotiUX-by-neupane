"""Private, explicitly launched command plans. Never interpret a saved line as shell syntax."""
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import shlex
import shutil
import sqlite3
import sys

# Example lines are editable before running. The server binds only to loopback.
TEMPLATES = (
    ("Disk space", "df -h .", "Free and used space on this volume.", "chip", "mint"),
    ("Running processes", "ps -A -o pid,comm", "Show process IDs and names visible to Termux.", "pulse", "sky"),
    ("Local web server", "python -I -m http.server 8000 --bind 127.0.0.1 --directory public",
     "Serve the public subfolder to apps on this phone. Edit the folder name and port as needed. Ctrl+C stops it.", "web", "peach"),
    ("Python environment", "python -I -m venv .venv", "Create or update .venv here. Choose your project folder first.", "python", "lilac"),
    ("Convert audio", "ffmpeg -n -i input.mp4 -vn audio.m4a", "Extract audio without overwriting. Requires FFmpeg.", "versions", "butter"),
    ("Compress folder", "tar -czf archive.tar.gz folder", "Replace folder with the source name. Use a new archive name to avoid overwriting.", "layers", "peach"),
    ("Start Git repository", "git init", "Initialize Git metadata in this folder.", "branch", "mint"),
    ("Folder size", "du -sh .", "Total file space used by this folder, including hidden items.", "folder", "butter"),
    ("Runtime versions", "python --version\ngit --version\nnode --version", "Check three tools in sequence. Stops at the first failure.", "terminal", "lilac"),
)
DELAYS = (0, 10, 60, 300)
COUNTS = (1, 2, 3, 5, 10)
GAPS = (5, 30, 60, 300, 900)


def steps(text):
    if not isinstance(text, str) or len(text) > 4096:
        raise ValueError("Keep the routine within 4096 characters.")
    result = []
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if not line.isprintable():
            raise ValueError("Use printable command lines.")
        try:
            args = shlex.split(line)
        except ValueError as exc:
            raise ValueError("Check the quotes and backslashes in your command.") from exc
        if not args[0] or len(args) > 65 or len(result) >= 8:
            raise ValueError("Use 1–8 commands with up to 64 arguments each.")
        if any(x in ("&&","||","|",";",">",">>","<","&") for x in args):
            raise ValueError("Use a separate line per step. Shell operators are not expanded.")
        result.append(args)
    if not result:
        raise ValueError("Enter a command.")
    return result


@dataclass(frozen=True)
class Plan:
    name: str
    text: str
    folder: str
    delay: int = 0
    count: int = 1
    gap: int = 30

    def validate(self):
        if not isinstance(self.name, str) or not self.name.strip() or not self.name.isprintable() or len(self.name)>48:
            raise ValueError("Use a short name, up to 48 characters.")
        if not isinstance(self.folder, str) or not self.folder.isprintable() or not Path(self.folder).is_absolute():
            raise ValueError("Choose an absolute working folder.")
        for value, choices in ((self.delay,DELAYS),(self.count,COUNTS),(self.gap,GAPS)):
            if type(value) is not int or value not in choices:
                raise ValueError("Unsupported timer.")
        return steps(self.text)

    def prepare(self, access):
        commands = self.validate()
        path = Path(self.folder)
        with access.directory(path) as fd:
            info = os.fstat(fd)
            for args in commands:
                exe = args[0]
                if "/" in exe and not Path(exe).is_absolute():
                    raise ValueError("Use a full executable path or run a local script with bash or python.")
                program = shutil.which(exe)
                if not program or not Path(program).is_absolute():
                    raise ValueError(f"Cannot find {exe}. Check Packages or edit this step.")
                args[0] = program
            return (info.st_dev, info.st_ino, commands)

    def argv(self, prepared):
        return [sys.executable, "-I", str(Path(__file__).with_name("routine_exec.py").resolve()),
                json.dumps([prepared[2], self.delay, self.count, self.gap],ensure_ascii=False)]


class Store:
    """Keep executable text separate from transferable preferences and project archives."""
    def __init__(self, root):
        self.path = root / "routines.sqlite3"
        self._validated = {}

    @contextmanager
    def db(self):
        if self.path.is_symlink():
            raise ValueError("Linked routine databases are blocked.")
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS routines (id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, pinned INTEGER DEFAULT 0)")
            db.execute("CREATE TABLE IF NOT EXISTS widgets (project TEXT PRIMARY KEY)")
            db.execute("""CREATE TABLE IF NOT EXISTS schedules (
                routine INTEGER PRIMARY KEY, spec TEXT NOT NULL, approval TEXT NOT NULL,
                due INTEGER, state TEXT NOT NULL, revision TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS schedule_runs (
                id INTEGER PRIMARY KEY, routine INTEGER NOT NULL, name TEXT NOT NULL,
                started INTEGER NOT NULL, finished INTEGER, result TEXT NOT NULL)""")
            db.execute("CREATE TABLE IF NOT EXISTS scheduler_status (id INTEGER PRIMARY KEY, checked INTEGER)")
            yield db

    @staticmethod
    def clear_schedule(db, key):
        if db.execute("SELECT 1 FROM schedules WHERE routine=? AND state='active'",(key,)).fetchone():
            raise ValueError("Pause the background schedule before editing or deleting this routine.")
        db.execute("DELETE FROM schedules WHERE routine=?",(key,))

    def all(self):
        with self.db() as db:
            rows = db.execute("SELECT id,body,pinned FROM routines ORDER BY id DESC").fetchall()
        return self._plans(rows)

    def dashboard(self):
        with self.db() as db:
            pins = [row[0] for row in db.execute("SELECT project FROM widgets ORDER BY rowid")]
            rows = db.execute("SELECT id,body,pinned FROM routines ORDER BY id DESC")
            # Keep the corruption warning even for unpinned commands. Reuse
            # immutable plans only while their exact stored text is unchanged.
            validated = {}
            plans = self._plans(rows, self._validated, validated)
            self._validated = validated
            return pins, {key: item for key, item in plans.items() if item[1]}

    @staticmethod
    def _plans(rows, previous=None, validated=None):
        result = {}
        for key, body, pin in rows:
            try:
                plan = previous.get(body) if previous else None
                if plan is None:
                    plan = Plan(**json.loads(body))
                    plan.validate()
                if validated is not None:
                    validated[body] = plan
            except (ValueError,TypeError):
                raise ValueError("Invalid saved command. Check the local routine database.") from None
            result[key] = (plan, bool(pin))
        return result

    def save(self, plan, key=None, previous=None):
        plan.validate()
        body = json.dumps(asdict(plan))
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if key is None:
                if db.execute("SELECT count(*) FROM routines").fetchone()[0] >= 48:
                    raise ValueError("Remove a saved command first. Limit is 48.")
                return db.execute("INSERT INTO routines(body) VALUES (?)",(body,)).lastrowid
            old = json.dumps(asdict(previous))
            self.clear_schedule(db,key)
            if not db.execute("UPDATE routines SET body=? WHERE id=? AND body=?",(body,key,old)).rowcount:
                raise ValueError("Saved command changed. Reopen the library.")
            return key

    def remove(self,key,plan):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            self.clear_schedule(db,key)
            if not db.execute("DELETE FROM routines WHERE id=? AND body=?",(key,json.dumps(asdict(plan)))).rowcount:
                raise ValueError("Saved command changed. Reopen the library.")

    def pin(self,key,enabled):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if enabled and db.execute("SELECT count(*) FROM routines WHERE pinned=1").fetchone()[0] >= 6:
                raise ValueError("Unpin a command first. Limit is six.")
            if not db.execute("UPDATE routines SET pinned=? WHERE id=?",(int(enabled),key)).rowcount:
                raise ValueError("Command removed. Reopen the library.")

    def projects(self):
        with self.db() as db:
            return [r[0] for r in db.execute("SELECT project FROM widgets ORDER BY rowid")]

    def widget(self,key,enabled):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if enabled:
                if db.execute("SELECT count(*) FROM widgets").fetchone()[0] >= 6:
                    raise ValueError("Unpin a project first. Limit is six.")
                db.execute("INSERT OR IGNORE INTO widgets VALUES (?)",(key,))
            else:
                db.execute("DELETE FROM widgets WHERE project=?",(key,))
