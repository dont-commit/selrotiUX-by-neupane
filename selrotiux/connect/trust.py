"""Phone-owned grants. No reusable browser secret is stored on the server."""
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import time

LEVELS = ("Viewer", "Workspace", "Full")
FILES = ("devices.db", "devices.db-journal", "devices.db-wal", "devices.db-shm")


def key_id(key):
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid browser key.")
    return sha256(bytes.fromhex(key)).hexdigest()[:16]


def verify(key, challenge, signature):
    key_id(key)
    if not isinstance(signature, str) or not re.fullmatch("[0-9a-f]{128}", signature):
        raise ValueError
    with TemporaryDirectory() as tmp:
        pub, msg, sig = [Path(tmp) / name for name in ("public.der", "message", "signature")]
        # RFC 8410 SubjectPublicKeyInfo for a raw Ed25519 public key.
        pub.write_bytes(bytes.fromhex("302a300506032b6570032100" + key))
        msg.write_bytes(challenge.encode("ascii"))
        sig.write_bytes(bytes.fromhex(signature))
        try:
            subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-keyform", "DER",
                            "-inkey", pub, "-sigfile", sig, "-in", msg],
                           capture_output=True, check=True, timeout=2)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("Browser verification failed.") from exc


class Registry:
    def __init__(self, root):
        self.path = root / FILES[0]
        with self.db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS grants (key TEXT PRIMARY KEY, host TEXT, level TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS history (stamp INTEGER, device TEXT, action TEXT)")

    @contextmanager
    def db(self):
        try:
            with closing(sqlite3.connect(self.path, timeout=.3)) as db, db:
                yield db
        except sqlite3.Error as exc:
            raise ValueError("Cannot read trusted browsers. Stop sharing and check storage.") from exc

    @staticmethod
    def log(db, key, action):
        db.execute("INSERT INTO history VALUES(?,?,?)", (int(time.time()), key_id(key), action))
        db.execute("DELETE FROM history WHERE rowid NOT IN (SELECT rowid FROM history ORDER BY rowid DESC LIMIT 100)")

    def devices(self):
        with self.db() as db:
            return db.execute("SELECT key, host, level FROM grants ORDER BY rowid").fetchall()

    def history(self):
        with self.db() as db:
            return db.execute("SELECT stamp, device, action FROM history ORDER BY rowid DESC LIMIT 20").fetchall()

    def lookup(self, key, host):
        key_id(key)
        with self.db() as db:
            row = db.execute("SELECT level FROM grants WHERE key=? AND host=?", (key,host)).fetchone()
            if not row or row[0] not in LEVELS:
                raise ValueError
            return row[0]

    def enroll(self, key, host):
        with self.db() as db:
            if db.execute("SELECT count(*) FROM grants WHERE key<>?",(key,)).fetchone()[0] >= 10:
                raise ValueError("Remove a trusted browser first.")
            db.execute("INSERT OR REPLACE INTO grants VALUES(?,?,?)", (key,host,LEVELS[0]))
            self.log(db,key,"Trusted · Viewer")

    def change(self, key, level=None):
        if level is not None and level not in LEVELS:
            raise ValueError
        with self.db() as db:
            result = (db.execute("UPDATE grants SET level=? WHERE key=?", (level,key)) if level
                      else db.execute("DELETE FROM grants WHERE key=?", (key,)))
            if result.rowcount != 1:
                raise ValueError
            self.log(db,key,level or "Revoked")

    def record(self, key, action):
        with self.db() as db:
            self.log(db,key,action)


class Challenges:
    def __init__(self, clock):
        self.clock = clock
        self.pending = {}

    def issue(self, host, peer, key):
        key_id(key)
        now = self.clock()
        self.pending = {k:v for k,v in self.pending.items() if v[0] > now}
        if len(self.pending) >= 32:
            raise ValueError
        value = "selrotiUX-connect-v1 https://" + host + " " + secrets.token_hex(32)
        self.pending[value] = (now+30, host, peer, key)
        return value

    def consume(self, challenge, host, peer, key, signature):
        record = self.pending.pop(challenge, None)
        if not record or record[0] <= self.clock() or record[1:] != (host,peer,key):
            raise ValueError
        verify(key, challenge, signature)
