"""Detached Termux process owner. Never load code from the project into this interpreter."""
from datetime import datetime
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

MAX_LOG = 512 * 1024


def append(folder, data):
    if isinstance(data, str):
        now = datetime.now().isoformat(timespec="seconds")
        data = f"\n[{now}] {data}\n".encode()
    path = folder / "output.log"
    if path.is_symlink():
        raise ValueError("Linked log blocked.")
    if path.exists() and path.stat().st_size + len(data) > MAX_LOG:
        path.replace(folder / "previous.log")
    with path.open("ab") as stream:
        stream.write(data)


def identity(pid):
    """Require the original Linux session leader, process group and start tick."""
    if type(pid) is not int or pid <= 1:
        return None
    try:
        proc = Path("/proc") / str(pid)
        fields = (proc / "stat").read_bytes().rsplit(b") ", 1)[1].split()
        if (fields[0] in (b"Z", b"X") or int(fields[2]) != pid or int(fields[3]) != pid
                or proc.stat().st_uid != os.getuid()):
            return None
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        return f"{boot}:{int(fields[19])}"
    except (IndexError, OSError, ValueError):
        return None


def record(folder, **data):
    tmp = folder / "state.tmp"
    if tmp.is_symlink():
        raise ValueError("Linked process record blocked.")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(folder / "state.json")


def state(folder):
    path = folder / "state.json"
    if path.is_symlink():
        raise ValueError("Linked process record blocked.")
    try:
        with path.open("rb") as stream:
            raw = stream.read(4097)
    except FileNotFoundError:
        return {}
    try:
        data = json.loads(raw) if len(raw) <= 4096 else None
    except (ValueError, RecursionError):
        data = None
    if (not isinstance(data, dict)
            or ("exit" in data and type(data["exit"]) is not int)
            or ("pid" in data and (type(data["pid"]) is not int
                                   or not isinstance(data.get("start"), str)
                                   or type(data.get("port")) is not int
                                   or not 1 <= data["port"] <= 65535))
            or not ("pid" in data or "exit" in data or data.get("starting") is True)):
        raise ValueError("Unreadable process record. Check running processes in Termux before recovery.")
    if data.get("service") and (data["service"] is not True
            or any(type(data.get(k, 0)) is not int for k in ("worker", "attempt", "retries", "until", "retry_at"))
            or ("worker" in data and not isinstance(data.get("worker_start"), str))):
        raise ValueError("Invalid service state. Check the project log.")
    if data.get("start") and identity(data.get("pid")) == data["start"]:
        if data.get("service") and data.get("worker") and identity(data["worker"]) != data["worker_start"]:
            data.pop("worker")
            data.pop("worker_start")
        return data
    if data.get("service") and data.get("worker") and identity(data["worker"]) == data["worker_start"]:
        # Android may reclaim only the supervisor. Keep the original worker controllable.
        return dict(pid=data["worker"], start=data["worker_start"], port=data["port"], orphan=True)
    if "exit" in data:
        return data if "pid" not in data else {"exit": data["exit"]}
    if "pid" in data:
        return {"reason": "Process lost"}
    return {"exit": data.get("exit")}


def drain(pipe, folder, feed=None):
    with pipe:
        while chunk := pipe.read1(16384):
            append(folder, chunk)
            if feed:
                feed(chunk)
        if feed:
            feed(b"\n")


def terminate(pid):
    try:
        os.killpg(pid, signal.SIGTERM)
        time.sleep(.2)
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def over_limit(pid, start, limit):
    if limit not in (128, 256, 512, 1024) or not start or identity(pid) != start:
        return False
    try:
        fields = (Path("/proc") / str(pid) / "stat").read_bytes().rsplit(b") ", 1)[1].split()
        return int(fields[21]) * os.sysconf("SC_PAGE_SIZE") > limit * 2**20
    except (IndexError, OSError, ValueError):
        return False


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def supervise(folder, port, command, limit, retries, seconds):
    """Own one launch, including its finite retry budget and optional stop timer."""
    pid = os.getpid()
    start = identity(pid)
    if not start:
        raise RuntimeError("Cannot verify the service supervisor.")
    stopping = False

    def request_stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, request_stop)
    until = int(boottime() + seconds + .999) if seconds else 0
    base = dict(service=True, pid=pid, start=start, port=port, retries=retries, until=until)
    code, reason, attempt = 1, "", 0

    def cancelled():
        if stopping:
            return "Stopped"
        return "Timer ended" if until and boottime() >= until else ""

    try:
        for attempt in range(retries + 1):
            reason = cancelled()
            if reason:
                break
            if attempt:
                append(folder, f"Retry {attempt} of {retries}")
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, start_new_session=True)
            reader = threading.Thread(target=drain, args=(child.stdout, folder), daemon=True)
            try:
                reader.start()
                tick = identity(child.pid)
                if tick:
                    record(folder, **base, worker=child.pid, worker_start=tick, attempt=attempt)
                elif not os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
                    raise RuntimeError("Cannot verify the service process.")
                while not os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
                    reason = cancelled()
                    if not reason and over_limit(child.pid, tick, limit):
                        reason = f"Stopped by {limit} MiB memory rule"
                    if reason:
                        break
                    time.sleep(1)
            finally:
                # Keep the leader unreaped while signalling the worker group.
                if reason:
                    try:
                        os.killpg(child.pid, signal.SIGTERM)
                        os.killpg(child.pid, signal.SIGCONT)
                        for _ in range(30):
                            if os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
                                break
                            time.sleep(.05)
                    except ProcessLookupError:
                        pass
                terminate(child.pid)
                code = child.wait()
                if reader.ident is not None:
                    reader.join(1)
            reason = reason or cancelled()
            append(folder, f"Worker exited with code {code}")
            if reason or code == 0 or attempt == retries:
                reason = reason or ("Finished" if not code else f"Failed · exit {code}")
                break
            delay = (2, 5, 15)[attempt]
            append(folder, f"Retry in {delay}s")
            record(folder, **base, attempt=attempt, retry_at=int(boottime()) + delay)
            for _ in range(delay):
                if cancelled():
                    break
                time.sleep(1)
    except Exception as exc:
        reason = "Launch failed"
        append(folder, f"{reason}: {exc}")
    finally:
        record(folder, service=True, exit=code, reason=reason, attempt=attempt)
        append(folder, reason)


def run(folder, port, command, limit=0):
    child = None
    code = 1
    try:
        interactive = os.isatty(0)
        if interactive:
            helper = Path(__file__).resolve().with_name("tty_exec.py")
            child = subprocess.Popen([sys.executable, "-I", str(helper), *command],
                                     stdin=0, stdout=0, stderr=0, start_new_session=True)
            os.close(0)
        else:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, start_new_session=True)
            reader = threading.Thread(target=drain, args=(child.stdout, folder), daemon=True)
            reader.start()
        start = identity(child.pid)
        if start:
            record(folder, pid=child.pid, start=start, port=port, interactive=interactive)
        elif not os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
            raise RuntimeError("Cannot verify the child process on this device.")
        # Keep the group leader unreaped until descendants have been signalled.
        if limit:
            while not os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG):
                if over_limit(child.pid, start, limit):
                    append(folder, f"Stopped by your {limit} MiB memory rule")
                    break
                time.sleep(2)
        else:
            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
    except Exception as exc:
        append(folder, f"Launch failed: {exc}")
    finally:
        if child:
            terminate(child.pid)
            code = child.wait()
            if 'reader' in locals():
                reader.join(1)
        append(folder, f"Exited with code {code}")
        record(folder, exit=code)


if __name__ == "__main__":
    MAX_LOG = int(sys.argv[4]) * 1024
    if sys.argv[5] == "--service":
        supervise(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[8:], int(sys.argv[3]),
                  int(sys.argv[6]), int(sys.argv[7]))
    else:
        run(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[5:], int(sys.argv[3]))
