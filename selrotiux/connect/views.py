"""The complete read-only browser data contract."""
import sqlite3
from contextlib import closing
from .. import dashboard


def snapshot(library):
    count = None
    try:
        with closing(sqlite3.connect(library.index.as_uri() + "?mode=ro", uri=True, timeout=.2)) as db:
            keys = db.execute("SELECT id FROM projects WHERE archived=0 LIMIT 501").fetchall()
        if len(keys) <= 500:
            states = [library.display_status(key) for key, in keys]
            if not any("error" in row for row in states):
                count = sum(bool(row.get("pid")) for row in states)
    except (OSError, sqlite3.Error, ValueError):
        pass
    return dict(battery=dashboard.battery()[2], memory=dashboard.memory()[:2],
                storage=dashboard.storage()[:2], running=count)
