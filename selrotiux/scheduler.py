"""Android wakes one private dispatcher. Only explicitly approved saved routines run."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import signal
import sqlite3
import subprocess
import time

from . import shortcuts
from .automation import Plan, Store
from .file_access import Access
from .imports import clean_env

PERIODS = {15:"15 min",30:"30 min",60:"1 hr",180:"3 hr",360:"6 hr",720:"12 hr",1440:"24 hr"}
MODES = {"interval":"Interval","daily":"Daily","weekdays":"Weekdays","weekly":"Weekly","once":"Once"}
LIMIT = 600


@dataclass(frozen=True)
class Rule:
    mode: str = "interval"
    minutes: int = 60
    clock: str = "09:00"
    date: str = ""

    def next(self, now, due=None):
        if self.mode not in MODES or type(self.minutes) is not int or self.minutes not in PERIODS:
            raise ValueError("Choose an available schedule.")
        if self.mode == "interval":
            seconds = self.minutes * 60
            # Missed intervals collapse into one run. Keep the original cadence.
            if due is None:
                return int(now)+seconds
            return int(due)+max(1,(int(now)-int(due))//seconds+1)*seconds
        if self.mode == "once" and due is not None:
            return None
        local = datetime.fromtimestamp(now)
        try:
            clock = datetime.strptime(self.clock,"%H:%M").time()
            day = (datetime.strptime(self.date,"%Y-%m-%d").date() if self.mode in ("once","weekly")
                   else local.date())
        except (ValueError, TypeError):
            raise ValueError("Use a 24-hour time like 09:30 and a date like 2027-04-05.") from None
        if self.mode == "weekly" and day < local.date():
            day += timedelta(days=((local.date()-day).days//7)*7)
        for _ in range(5):
            tick = int(datetime.combine(day,clock).timestamp())
            if tick > now and (self.mode != "weekdays" or day.weekday() < 5):
                return tick
            if self.mode == "once":
                raise ValueError("Choose a future date and time.")
            day += timedelta(days=7 if self.mode == "weekly" else 1)
        raise ValueError("Invalid schedule.")

    def label(self):
        if self.mode == "interval":
            return "Every "+PERIODS[self.minutes]
        day = ""
        if self.mode == "weekly":
            day = " · "+datetime.strptime(self.date,"%Y-%m-%d").strftime("%a")
        if self.mode == "once":
            day = " · "+self.date
        return MODES[self.mode]+day+" · "+self.clock


def stamp(epoch):
    return datetime.fromtimestamp(epoch).strftime("%d %b %Y · %H:%M")


def approved(plan, prepared):
    return sha256(json.dumps([asdict(plan),prepared],sort_keys=True).encode()).hexdigest()


class AndroidJob:
    def __init__(self, root, home):
        self.path = root / "scheduled-check"
        self.home = home
        self.job = str(100000000 + int(sha256(str(self.path).encode()).hexdigest()[:7],16))

    def script(self):
        prefix = os.environ.get("PREFIX")
        if not prefix or not Path(prefix).is_absolute():
            raise ValueError("Schedule on a Termux device with Termux:API installed.")
        q = lambda path: shlex.quote(str(path))
        return f"""#!{prefix}/bin/bash
# SelrotiUX scheduled check. No saved command is inserted into this script.
set -eu
umask 077
export HOME={q(self.home)}
export PATH={q(Path(prefix)/'bin')}:$PATH
cd {q(shortcuts.ROOT)}
exec 8>>{q(self.path.parent / 'scheduler.lock')}
flock -n 8 || exit 0
exec .venv/bin/python -I -c 'import sys,os;sys.path.insert(0,os.getcwd());from selrotiux.scheduler import dispatch;dispatch()'
""".encode()

    def call(self,*args):
        cmd = shutil.which("termux-job-scheduler")
        if not cmd:
            raise ValueError("Install Termux:API and the termux-api package to schedule commands.")
        try:
            result = subprocess.run([cmd,*args],capture_output=True,timeout=12,text=True)
        except subprocess.TimeoutExpired:
            raise ValueError("Termux:API did not respond. Check it in Android and retry.") from None
        if result.returncode:
            raise ValueError("Termux:API could not update the Android job.")
        return result.stdout.strip()

    def registered(self):
        text = self.call("--pending")
        if text == "No jobs found":
            return False
        if not text:
            raise ValueError("No response from Termux:API.")
        found = False
        for line in text.splitlines():
            if not line.strip():
                continue
            if not line.startswith("Pending Job ") or ": " not in line:
                raise ValueError("Cannot verify the Android job list. Check Termux:API.")
            title, details = line.split(": ",1)
            if title == "Pending Job "+self.job:
                if details.split("    (",1)[0] != str(self.path):
                    raise ValueError("Android job ID already in use. Other jobs were left unchanged.")
                found = True
        return found

    def sync(self, active):
        registered = self.registered()
        if active:
            shortcuts.put(self.path,self.script())
            if not registered:
                self.call("--job-id",self.job,"--script",str(self.path),"--period-ms","900000",
                          "--persisted","true","--network","none","--battery-not-low","true")
                if not self.registered():
                    raise ValueError("Android did not retain the schedule. Check Termux:API.")
        elif registered:
            self.call("--cancel","--job-id",self.job)
            if self.registered():
                raise ValueError("Android still lists the idle job. Use Check scheduler to retry.")


@contextmanager
def registration(root):
    import fcntl
    path = root / "schedule-config.lock"
    if path.is_symlink():
        raise ValueError("Linked scheduler lock blocked.")
    with path.open("a") as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        yield


class Scheduler:
    def __init__(self,store,access):
        self.store, self.access = store,access
        self.root = store.path.parent
        self.job = AndroidJob(self.root,access.home)

    def rows(self):
        with self.store.db() as db:
            return {key:(Rule(**json.loads(spec)),due,state,rev)
                    for key,spec,due,state,rev in db.execute("SELECT routine,spec,due,state,revision FROM schedules")}

    def history(self):
        with self.store.db() as db:
            return db.execute("SELECT name,started,finished,result FROM schedule_runs ORDER BY id DESC LIMIT 25").fetchall()

    def last_check(self):
        with self.store.db() as db:
            row = db.execute("SELECT checked FROM scheduler_status WHERE id=1").fetchone()
            return row[0] if row else None

    def any_active(self):
        with self.store.db() as db:
            return bool(db.execute("SELECT 1 FROM schedules WHERE state='active' LIMIT 1").fetchone())

    def sync(self):
        with registration(self.root):
            enabled = self.any_active()
            self.job.sync(enabled)
            return "Android job verified · checks about every 15 min." if enabled else "No active schedules. Android job removed."

    def enable(self,key,plan,rule,signature,expected,reviewed_due=None):
        if plan.delay + (plan.count-1)*plan.gap >= LIMIT:
            raise ValueError("Reduce the delay or repeats to fit a ten-minute background run.")
        if approved(plan,plan.prepare(self.access)) != signature:
            raise ValueError("Folder or executable changed. Review the schedule again.")
        due = rule.next(time.time())
        if rule.mode != "interval" and reviewed_due is not None and due != reviewed_due:
            raise ValueError("The reviewed time has passed. Go back and review the next target.")
        with registration(self.root):
            with self.store.db() as db:
                db.execute("BEGIN IMMEDIATE")
                record = db.execute("SELECT body FROM routines WHERE id=?",(key,)).fetchone()
                current = db.execute("SELECT revision FROM schedules WHERE routine=?",(key,)).fetchone()
                if (not record or json.loads(record[0]) != asdict(plan)
                        or (current[0] if current else None) != expected):
                    raise ValueError("Routine or schedule changed. Reopen the library.")
                self.job.sync(True)
                db.execute("INSERT OR REPLACE INTO schedules VALUES(?,?,?,?,?,?)",
                           (key,json.dumps(asdict(rule)),signature,due,"active",secrets.token_hex(12)))
        return "Scheduled · next target "+stamp(due)

    def disable(self,key,revision,remove=False):
        with registration(self.root):
            with self.store.db() as db:
                action = ("DELETE FROM schedules" if remove else
                          "UPDATE schedules SET state='paused',due=NULL,revision=lower(hex(randomblob(12)))")
                if not db.execute(action+" WHERE routine=? AND revision=?",(key,revision)).rowcount:
                    raise ValueError("Schedule changed. Reopen Schedules.")
            if not self.any_active():
                try:
                    self.job.sync(False)
                except (ValueError,OSError):
                    return "Disabled locally. Check scheduler to remove the idle Android job."
        return "Schedule removed." if remove else "Paused. Review to resume."

    def claim(self,key,now):
        with self.store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT body,spec,approval,due,revision FROM routines
                JOIN schedules ON id=routine WHERE id=? AND state='active' AND due<=?""",(key,now)).fetchone()
            if not row:
                return None
            body,spec,signature,due,rev = row
            plan = Plan(**json.loads(body))
            rule = Rule(**json.loads(spec))
            target = rule.next(now,due)
            # Claim before launch. An interrupted one-off is never replayed.
            db.execute("UPDATE schedules SET due=? WHERE routine=?",(target,key))
            run = db.execute("INSERT INTO schedule_runs(routine,name,started,result) VALUES(?,?,?,'Running')",
                             (key,plan.name,now)).lastrowid
            db.execute("DELETE FROM schedule_runs WHERE id<=?",(run-50,))
            return plan,signature,rev,run

    def valid(self,key,revision):
        with self.store.db() as db:
            return bool(db.execute("SELECT 1 FROM schedules WHERE routine=? AND revision=? AND state='active'",
                                   (key,revision)).fetchone())

    def check(self):
        # Only the single worker holding scheduler.lock can enter here.
        with registration(self.root), self.store.db() as db:
            now = int(time.time())
            db.execute("INSERT OR REPLACE INTO scheduler_status VALUES(1,?)",(now,))
            db.execute("UPDATE schedule_runs SET result='Interrupted',finished=? WHERE finished IS NULL",(now,))
            db.execute("UPDATE schedules SET state='interrupted' WHERE state='active' AND due IS NULL")
            keys = [r[0] for r in db.execute("SELECT routine FROM schedules WHERE state='active' AND due<=? ORDER BY due",(now,))]
        for key in keys:
            work = self.claim(key,int(time.time()))
            if work is None:
                continue
            plan,signature,rev,run = work
            try:
                prepared = plan.prepare(self.access)
                if approved(plan,prepared) != signature:
                    raise ValueError("Review required")
                result = execute(plan,prepared[2],lambda: self.valid(key,rev))
            except (ValueError,TypeError,OSError,sqlite3.Error):
                result = "Check folder, commands and permissions"
            with self.store.db() as db:
                db.execute("UPDATE schedule_runs SET finished=?,result=? WHERE id=?",(int(time.time()),result,run))
                db.execute("""UPDATE schedules SET state=CASE WHEN due IS NULL THEN 'finished' ELSE state END
                              WHERE routine=? AND revision=?""",(key,rev))
                if result.startswith("Check folder"):
                    db.execute("UPDATE schedules SET state='paused',due=NULL WHERE routine=? AND revision=?",(key,rev))
        if not self.any_active():
            self.sync()


def execute(plan, commands, valid):
    """No terminal or transcripts. Bound runtime and stop the process group on revocation."""
    deadline = time.monotonic()+LIMIT
    env = dict(clean_env(),PWD=plan.folder)
    def stopped():
        if time.monotonic() >= deadline:
            return "Timed out"
        if not valid():
            return "Cancelled"
    for cycle in range(plan.count):
        ready = time.monotonic()+(plan.gap if cycle else plan.delay)
        while time.monotonic()<ready:
            reason = stopped()
            if reason:
                return reason
            time.sleep(min(1,max(0,ready-time.monotonic())))
        for i,args in enumerate(commands,1):
            reason = stopped()
            if reason:
                return reason
            with subprocess.Popen(args,cwd=plan.folder,env=env,start_new_session=True,
                                  stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as child:
                try:
                    while child.poll() is None:
                        try:
                            child.wait(timeout=1)
                        except subprocess.TimeoutExpired:
                            reason = stopped()
                            if reason:
                                return reason
                    if child.returncode:
                        return f"Run {cycle+1} · step {i} · exit {child.returncode}"
                finally:
                    if child.poll() is None:
                        try:
                            os.killpg(child.pid,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
    return "Completed"


def dispatch():
    state = shortcuts.ROOT/".updates/state.json"
    if state.is_file() and Path(__file__).resolve().parents[1]==shortcuts.ROOT:
        import runpy
        runpy.run_path(str(shortcuts.ROOT/"tools/boot.py"))["scheduled"]()
        return
    root = Path.home()/".local/share/selrotiux"
    Scheduler(Store(root),Access(root/"workspace")).check()
