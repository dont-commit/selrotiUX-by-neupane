"""Transactional preferences in the Termux user's private home."""
from dataclasses import dataclass, asdict
from pathlib import Path
import sqlite3

CHOICES = {
    "mode": ("unset", "strict", "standard"),
    "theme": ("system", "light", "dark"),
    "layout": ("grid", "list"),
    "sample": ("yes", "no"),
    "palette": ("valley", "himal", "terai"),
    "text_size": ("regular", "large"),
    "motion": ("automatic", "reduced"),
}


@dataclass(frozen=True)
class Preferences:
    mode: str = "unset"
    theme: str = "system"
    layout: str = "grid"
    sample: str = "no"
    palette: str = "valley"
    text_size: str = "regular"
    motion: str = "automatic"

    def __post_init__(self):
        for key, value in asdict(self).items():
            if value not in CHOICES[key]:
                raise ValueError(f"Invalid {key} preference")


def open_store(directory: Path) -> sqlite3.Connection:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(directory / "preferences.sqlite3", timeout=2)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.execute("CREATE TABLE preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                db.executemany("INSERT INTO preferences VALUES (?, ?)", asdict(Preferences()).items())
            elif version == 1:
                db.executemany("INSERT INTO preferences VALUES (?, ?)",
                               (("text_size", "regular"), ("motion", "automatic")))
            elif version != 2:
                raise ValueError("Unknown database version. Check your selrotiUX version.")
            if version < 2:
                db.execute("PRAGMA user_version = 2")
            db.execute("CREATE TABLE IF NOT EXISTS favourite_files(path TEXT PRIMARY KEY)")
        return db
    except Exception:
        db.close()
        raise


def read(db):
    data = dict(db.execute("SELECT key, value FROM preferences"))
    if db.execute("PRAGMA user_version").fetchone()[0] == 1:
        # Offline checkpoint validation must also accept the previous format.
        data.update(text_size="regular", motion="automatic")
    if data.keys() != CHOICES.keys():
        raise ValueError("Incomplete preferences database")
    return Preferences(**data)


def save(db, previous, updated):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if read(db) != previous:
            raise ValueError("Preferences changed in another session. Reopen the app.")
        db.executemany("UPDATE preferences SET value=? WHERE key=?",
                       [(v, k) for k, v in asdict(updated).items() if v != getattr(previous, k)])
