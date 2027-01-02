"""Versioned launcher metadata. Logical folders never move project files."""
from contextlib import contextmanager
import unicodedata

WIDGETS = {
    "running": "Running projects", "battery": "Battery", "ram": "Memory",
    "connect":"Local Connect", "terminals":"Terminals", "linux":"Linux distros", "timers":"Schedules",
    "storage": "Free storage", "cpu": "Launcher CPU", "runtime": "Runtimes",
    "activity": "Recent activity",
}
# The stable launcher validates the exact set of widget rows on rollback.
BASE_WIDGETS = tuple(k for k in WIDGETS if k != "connect")
INTERVALS = (0, 15, 30, 60, 120)
ICONS = {"auto": "By type", "summit": "Summit", "sun": "Sun", "leaf": "Leaf",
         "book": "Book", "compass": "Compass", "tea": "Tea", "moon": "Moon"}


def migrate(db):
    db.execute("ALTER TABLE projects ADD COLUMN favourite INTEGER NOT NULL DEFAULT 0")
    db.execute("ALTER TABLE projects ADD COLUMN collection INTEGER")
    db.execute("ALTER TABLE projects ADD COLUMN position INTEGER")
    # Freeze the old order, including rowid as a tie-breaker.
    ids = db.execute("SELECT id FROM projects ORDER BY opened DESC, rowid DESC").fetchall()
    db.executemany("UPDATE projects SET position=? WHERE id=?", [(i, row[0]) for i, row in enumerate(ids)])
    db.execute("CREATE TABLE folders(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, folded TEXT UNIQUE)")
    db.execute("CREATE TABLE widgets(kind TEXT PRIMARY KEY, enabled INTEGER, wide INTEGER, position INTEGER)")
    db.executemany("INSERT INTO widgets VALUES(?,1,?,?)",
                   [(kind, int(kind in ('running', 'runtime', 'activity')), i) for i, kind in enumerate(BASE_WIDGETS)])
    db.execute("CREATE TABLE refresh(seconds INTEGER)")
    db.execute("INSERT INTO refresh VALUES(30)")
    db.execute("CREATE TABLE activity(id INTEGER PRIMARY KEY, project TEXT, event TEXT, at TEXT)")
    db.execute("""CREATE TRIGGER prune AFTER INSERT ON activity BEGIN
        DELETE FROM activity WHERE id <= new.id - 80;
    END""")
    db.execute("PRAGMA user_version=2")


def playful_layout(db):
    old = [(key, 1, int(key in ("running", "runtime", "activity")), i)
           for i, key in enumerate(BASE_WIDGETS)]
    current = db.execute("SELECT kind,enabled,wide,position FROM widgets ORDER BY position")
    if list(map(tuple, current)) == old:
        db.execute("UPDATE widgets SET wide=1 WHERE kind IN ('storage','cpu','timers')")


def add_tools(db):
    """Extend existing layouts once, preserving the relative order of old widgets."""
    db.execute("CREATE TABLE IF NOT EXISTS connect_widget (id INTEGER PRIMARY KEY, enabled INTEGER, wide INTEGER, position INTEGER)")
    db.execute("INSERT OR IGNORE INTO connect_widget VALUES(1,1,1,3)")
    keys = [r[0] for r in db.execute("SELECT kind FROM widgets ORDER BY position")]
    missing = [k for k in ("terminals","linux","timers") if k not in keys]
    if missing:
        at = min(3,len(keys))
        keys[at:at] = missing
        db.executemany("INSERT INTO widgets VALUES(?,1,?,0)", [(k,int(k=="timers")) for k in missing])
        db.executemany("UPDATE widgets SET position=? WHERE kind=?",enumerate(keys))


def record(db, key, event):
    db.execute("INSERT INTO activity(project,event,at) VALUES (?,?,datetime('now','localtime'))",
               (key, event))


def clean_name(value):
    name = unicodedata.normalize("NFC", value.strip())
    if not 1 <= len(name) <= 36 or not name.isprintable():
        raise ValueError("Use 1 to 36 printable characters for a folder name.")
    return name


def shift(order, key, step):
    if step not in (-1, 1) or key not in order:
        raise ValueError("Invalid move.")
    i = order.index(key)
    j = i + step
    if 0 <= j < len(order):
        order[i], order[j] = order[j], order[i]
    return order


class Organizer:
    def __init__(self, library):
        self.library = library

    @contextmanager
    def transaction(self):
        with self.library.db() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def folders(self):
        with self.library.db() as db:
            return [dict(r) for r in db.execute("""SELECT f.id, f.name, count(p.id) AS total
                FROM folders f LEFT JOIN projects p ON p.collection=f.id AND p.archived=0
                GROUP BY f.id ORDER BY f.folded""")]

    def folder(self, name, folder_id=None):
        name = clean_name(name)
        with self.transaction() as db:
            if db.execute("SELECT 1 FROM folders WHERE folded=? AND id IS NOT ?",
                          (name.casefold(), folder_id)).fetchone():
                raise ValueError("You already have a folder with this name.")
            if folder_id is None:
                return db.execute("INSERT INTO folders(name,folded) VALUES(?,?)",
                                  (name, name.casefold())).lastrowid
            if not db.execute("UPDATE folders SET name=?,folded=? WHERE id=?",
                              (name, name.casefold(), folder_id)).rowcount:
                raise ValueError("Folder no longer exists.")
            return folder_id

    def dissolve(self, folder_id):
        with self.transaction() as db:
            db.execute("UPDATE projects SET collection=NULL WHERE collection=?", (folder_id,))
            db.execute("DELETE FROM folders WHERE id=?", (folder_id,))

    def assign(self, key, folder_id):
        with self.transaction() as db:
            if folder_id is not None and not db.execute("SELECT 1 FROM folders WHERE id=?", (folder_id,)).fetchone():
                raise ValueError("Folder no longer exists.")
            if not db.execute("UPDATE projects SET collection=? WHERE id=? AND archived=0",
                              (folder_id, key)).rowcount:
                raise ValueError("Project no longer available.")

    def star(self, key):
        with self.transaction() as db:
            if not db.execute("UPDATE projects SET favourite=1-favourite WHERE id=? AND archived=0",
                              (key,)).rowcount:
                raise ValueError("Project no longer available.")

    def set_icon(self, key, icon):
        if icon not in ICONS:
            raise ValueError("Unknown icon.")
        with self.transaction() as db:
            if not db.execute("UPDATE projects SET icon=? WHERE id=? AND archived=0",
                              (icon, key)).rowcount:
                raise ValueError("Project no longer available.")

    def move(self, key, step):
        with self.transaction() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM projects WHERE archived=0 ORDER BY position,rowid")]
            db.executemany("UPDATE projects SET position=? WHERE id=?", enumerate(shift(ids, key, step)))

    @staticmethod
    def layout(db):
        rows = [dict(r) for r in db.execute("SELECT * FROM widgets ORDER BY position")]
        connect = dict(db.execute("SELECT 'connect' AS kind,enabled,wide,position FROM connect_widget WHERE id=1").fetchone())
        rows.insert(connect["position"],connect)
        return rows

    def dashboard(self):
        with self.library.db() as db:
            widgets = self.layout(db)
            seconds = db.execute("SELECT seconds FROM refresh").fetchone()[0]
            if seconds not in INTERVALS or {w["kind"] for w in widgets} != WIDGETS.keys():
                raise ValueError("Invalid dashboard settings.")
            return widgets, seconds

    def interval(self, seconds):
        if seconds not in INTERVALS:
            raise ValueError("Unsupported refresh interval.")
        with self.transaction() as db:
            db.execute("UPDATE refresh SET seconds=?", (seconds,))

    def edit(self, key, action):
        if key not in WIDGETS:
            raise ValueError("Unknown widget.")
        with self.transaction() as db:
            if action in ("wide", "enabled"):
                if key == "connect":
                    db.execute(f"UPDATE connect_widget SET {action}=1-{action} WHERE id=1")
                else:
                    db.execute(f"UPDATE widgets SET {action}=1-{action} WHERE kind=?", (key,))
            elif action in ("up", "down"):
                rows = self.layout(db)
                keys = [w["kind"] for w in rows if w["enabled"]]
                shift(keys, key, -1 if action == "up" else 1)
                keys += [w["kind"] for w in rows if not w["enabled"]]
                db.execute("UPDATE connect_widget SET position=? WHERE id=1",(keys.index("connect"),))
                keys.remove("connect")
                db.executemany("UPDATE widgets SET position=? WHERE kind=?", enumerate(keys))
            else:
                raise ValueError("Unknown widget operation.")

    def recent(self):
        with self.library.db() as db:
            return [dict(r) for r in db.execute("""SELECT a.at, a.event, p.name FROM activity a
                JOIN projects p ON p.id=a.project ORDER BY a.id DESC LIMIT 5""")]
