"""Small foreground-only dashboard samples. No permanent monitoring thread."""
from datetime import datetime
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time

from . import metrics


def memory(rows=None):
    try:
        fields = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            name, rest = line.split(":", 1)
            if name in ("MemAvailable", "MemTotal"):
                fields[name] = int(rest.split()[0])
        total, free = fields["MemTotal"], fields["MemAvailable"]
        if not 0 <= free <= total or not total:
            raise ValueError
        if rows is not None:
            rows.extend([("Available", f"{free/2**20:.2f} GiB"), ("Total", f"{total/2**20:.2f} GiB")])
        return f"{(total-free)/2**20:.1f} GiB", f"Used of {total/2**20:.1f} GiB", 100*(total-free)/total
    except (KeyError, OSError, IndexError, ValueError):
        return "Unavailable", "Memory access restricted", None


def battery(rows=None):
    try:
        cmd = shutil.which("termux-battery-status")
        if not cmd:
            return "Unavailable", "Requires Termux:API", None
        result = subprocess.run([cmd], capture_output=True, timeout=3, check=True)
        info = json.loads(result.stdout)
        level = info["percentage"]
        if type(level) is not int or not 0 <= level <= 100:
            raise ValueError
        state = str(info.get("status", "")).replace("_", " ").capitalize()
        if rows is not None:
            for label, key in (("Health", "health"), ("Power source", "plugged"), ("Temperature", "temperature")):
                if info.get(key) is not None:
                    text = str(info[key]).replace("_", " ").capitalize()
                    if key == "plugged":
                        text = {"Plugged ac":"AC charger", "Plugged usb":"USB",
                                "Plugged wireless":"Wireless charger"}.get(text, text)
                    rows.append((label, text + (" °C" if key == "temperature" else "")))
        return f"{level}%", state, level
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        return "Unavailable", "Check Termux:API", None


def storage(rows=None):
    try:
        disk = shutil.disk_usage(Path.home())
        if rows is not None:
            for label, count in (("Used", disk.used), ("Reserved", max(0,disk.total-disk.used-disk.free)),
                                 ("Total",disk.total)):
                rows.append((label, f"{count/2**30:.2f} GiB"))
            rows.append(("Volume", "Termux home"))
        return f"{disk.free/2**30:.1f} GiB", f"Of {disk.total/2**30:.1f} GiB", 100*disk.free/disk.total
    except (OSError, ZeroDivisionError):
        return "Unavailable", "Home filesystem", None


class Monitor:
    def __init__(self, library):
        self.library = library
        self.last = (time.monotonic(), time.process_time())
        self.last_battery = None
        self.last_cpu = None
        self.trace = []

    def cpu(self):
        now, used = time.monotonic(), time.process_time()
        elapsed = now - self.last[0]
        delta = used - self.last[1]
        if elapsed < 1:
            return self.last_cpu or ("Measuring", "Average of one core", None)
        self.last = (now, used)
        self.trace = (self.trace + [100*delta/elapsed])[-20:]
        self.last_cpu = (f"{100*delta/elapsed:.1f}%", "Average of one core", None)
        return self.last_cpu

    def sample(self, keys, force=False):
        values = {}
        if "connect" in keys:
            from .connect.background import running
            view = getattr(self.projects.session,"connect",None)
            srv = view.server if view else None
            status = ("Off","Pair a browser",0)
            if srv and not srv.done.is_set():
                active = srv.pair.state=="viewer"
                status = ("Connected" if active else "Waiting",
                          "Always Connected" if srv.visit else "Private Wi-Fi",100)
            else:
                try:
                    if running(Path.home()/".local/state/selrotiux-connect"):
                        status = ("Sharing","Background viewing",100)
                except OSError:
                    status = ("Check","Open Local Connect",None)
            values["connect"] = status
        if "terminals" in keys:
            active = [item.title for item in self.projects.terminals.items if not item.closed.is_set()]
            detail = ("Resume · "+active[0]) if len(active)==1 else (", ".join(active[:2]) if active else "Open a shell")
            values["terminals"] = (f"{len(active)} active",detail,None)
        if "linux" in keys:
            from .distros import summary
            values["linux"] = summary()
        if "timers" in keys:
            try:
                with self.projects.automation.store.db() as db:
                    count, due = db.execute("SELECT count(*),min(coalesce(due,0)) FROM schedules WHERE state='active'").fetchone()
                note = "Schedule a routine"
                if count:
                    note = "Running now" if not due else "Next target · "+datetime.fromtimestamp(due).strftime("%d %b · %H:%M")
                values["timers"] = (f"{count} active",note,None)
            except (ValueError,sqlite3.Error,OSError):
                values["timers"] = ("Unavailable","Check schedules",None)
        if "running" in keys:
            items = self.library.project_names()
            names = []
            unavailable = 0
            for key, name in items.items():
                state = self.library.display_status(key)
                if state.get("pid"):
                    names.append(name)
                unavailable += "error" in state
            detail = ", ".join(names[:3]) if names else "No active servers or scripts"
            if len(names) > 3:
                detail += f" and {len(names)-3} more"
            if unavailable:
                detail = (detail if names else "No confirmed servers") + f" · {unavailable} unknown"
            values["running"] = (f"{len(names)} of {len(items)}", detail, None)
        if "activity" in keys:
            events = self.library.organizer.recent()
            lines = [f'{e["at"][5:16]}   {e["event"]} · {e["name"]}' for e in events]
            values["activity"] = ("", "\n".join(lines) or "Install or launch a project to see it here.", None)
        if "cpu" in keys:
            values["cpu"] = self.cpu()
        if "ram" in keys:
            values["ram"] = memory()
        if "storage" in keys:
            values["storage"] = storage()
        if "runtime" in keys:
            versions = dict(metrics.runtimes())
            values["runtime"] = ("", "\n".join(f"{k}   {versions[k]}" for k in
                                 ("Python", "Node.js", "Git", "SQLite", "GUI binding")), None)
        if "battery" in keys:
            if force or not self.last_battery or time.monotonic() - self.last_battery[0] >= 60:
                self.last_battery = (time.monotonic(), battery())
            values["battery"] = self.last_battery[1]
        return {"time": datetime.now().strftime("%H:%M:%S"), "values": values, "trace": self.trace}

    def inspect(self, key):
        rows = []
        if key == "cpu":
            reading = self.cpu()
            rows.extend([("Scope", "Launcher process"), ("Recent samples", str(len(self.trace)))])
        elif key == "activity":
            reading = ("", "Recent project activity", None)
            rows.extend((e["name"], e["event"] + " · " + e["at"][5:16]) for e in self.library.organizer.recent())
            if not rows:
                rows.append(("No recent activity", ""))
        else:
            reading = {"battery":battery, "ram":memory, "storage":storage}[key](rows)
            if key == "battery":
                self.last_battery = (time.monotonic(), reading)
        rows.append(("Measured", datetime.now().strftime("%H:%M:%S")))
        return key, reading, rows
