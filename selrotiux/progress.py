"""Short, safe status updates from the current worker to its busy document."""
from contextvars import ContextVar
from collections import deque
import re
from threading import Lock
import time
import os
import selectors
import subprocess

current = ContextVar("current_job",default=None)
REVEAL = 10

HINTS = (
    ("connection|asking |designing your|planning your|choosing a tool|preparing a terminal check","Connecting to the selected provider"),
    ("github","Contacting GitHub for release information"),
    ("choose an archive","Waiting for you to select a ZIP in the Android file picker"),
    ("saving source","Collecting the project files for the ZIP archive"),
    ("project dependencies|environment","Reading the project runtime and its installed dependencies"),
    ("project check|checking project","Inspecting project files and runtime settings"),
    ("installing project|installing in","Rechecking the source and reviewed commands"),
    ("refreshing lists|checking termux…|checking linux · |installing ","Checking the destination and running projects"),
    ("copying paths","Sending the selected paths to the Android clipboard"),
    ("package|installed version","Reading package versions and dependency information"),
    ("archive|source|replacement","Inspecting project files and checking the source layout"),
    ("git|repository|commit|changes","Waiting for the local Git operation"),
    ("search|folder|file|cleanup|recycl|cop|mov|renam","Checking file access and directory entries"),
    ("diagnos|workspace|project without","Running local environment checks"),
    ("linux|distro","Reading installed containers and checking active sessions"),
    ("launch|restart|start","Starting the process and checking its status"),
    ("stop|closing","Waiting for the selected process to exit"),
    ("terminal","Preparing the terminal session and input stream"),
    ("dashboard|device|phone","Collecting storage, memory and runtime readings"),
    ("schedule|android|registering|add-ons","Waiting for Android to report the service status"),
    ("database","Checking data integrity and writing the checkpoint"),
    ("share sheet","Waiting for Android to open sharing options"),
    ("checking","Waiting for this device to report the result"),
    ("opening","Reading the selected item and preparing the viewer"),
)


def describe(message):
    for words,detail in HINTS:
        if any(word in message.lower() for word in words.split("|")):
            return detail
    return "Waiting for the current operation to finish on this device"


class Status:
    def __init__(self,message):
        self.lock = Lock()
        self.start = self.changed = time.monotonic()
        self.lines = [describe(message)]
        self.history = deque([(0,self.lines[0])],maxlen=60)
        self.streamed = False
        self.finished = None
        self.can_pause = self.paused = False
        self.cancel = None
        self.approval = None

    def run(self,task):
        token = current.set(self)
        try:
            return task()
        finally:
            current.reset(token)

    def update(self,text,output=""):
        with self.lock:
            if self.finished is not None:
                return
            now = time.monotonic()
            if text and text!=self.lines[-1]:
                self.lines = [*self.lines[-2:],text[:160]]
                self.changed = now
            elif not output:
                return
            self.streamed |= bool(output)
            self.history.append((int(now-self.start),(output or text)[:160]))

    def finish(self):
        with self.lock:
            self.finished = time.monotonic()
            self.can_pause = self.paused = False

    def terminal(self):
        with self.lock:
            age = int((self.finished or time.monotonic())-self.start)
            if age < REVEAL:
                return None
            return dict(lines=[f"{t//60:02d}:{t%60:02d}  {s}" for t,s in self.history],
                        idle=age-self.history[-1][0],stream=self.streamed,done=self.finished is not None)

    def pause(self):
        with self.lock:
            if self.cancel:
                self.cancel.set()
            if self.can_pause:
                self.paused = True

    def boundary(self,final):
        with self.lock:
            self.can_pause = not final
            return self.paused

    def snapshot(self):
        with self.lock:
            now = self.finished or time.monotonic()
            age = int(now-self.start)
            idle = int(now-self.changed)
            timer = f"{age//60}:{age%60:02d} elapsed"
            if idle>=10:
                timer += f" · {idle}s on this step"
            label = ("Pausing at the next safe step" if self.paused else
                     "Pause before changes" if self.can_pause else "")
            if self.cancel and self.finished is None:
                label = "Stopping · waiting for the current request" if self.cancel.is_set() else "Stop AI task"
            return self.lines[-1],"\n".join(self.lines[:-1]),timer,label


def step(text):
    status = current.get()
    if status:
        status.update(text)


def boundary(final=False):
    status = current.get()
    return status is not None and status.boundary(final)


class Output:
    """Reassemble pipe fragments and emit only recognized package-manager events."""
    labels = {"Get:":"Downloading package data", "Hit:":"Checking cached indexes",
              "Ign:":"Download skipped or deferred", "Err:":"Download failed",
              "Reading package lists":"Reading package lists", "Building dependency":"Resolving dependencies",
              "Reading state information":"Reading installed package status",
              "Unpacking ":"Unpacking packages", "Setting up ":"Configuring packages",
              "Processing triggers":"Finishing package setup", "Waiting for cache":"Waiting for the package lock",
              "Collecting ":"Collecting Python packages", "Downloading ":"Downloading Python packages",
              "Installing collected packages":"Installing Python packages", "Building wheel for ":"Building a Python wheel",
              "npm warn":"npm reported a warning","npm error":"npm reported an error",
              "E: Failed to fetch":"Could not download package data"}

    def __init__(self):
        self.status = current.get()
        self.buffer = b""
        self.counts = {}

    def feed(self,chunk):
        if not self.status:
            return
        lines = (self.buffer+chunk.replace(b"\r",b"\n")).split(b"\n")
        self.buffer = lines.pop()[:1024]
        for raw in lines:
            if raw:
                self.line(raw[:1024].decode(errors="replace").strip())

    def line(self,line):
        git = re.match(r"(?:remote: )?((?:Counting objects|Compressing objects|Receiving objects|Resolving deltas|Updating files):\s+\d+% \(\d+/\d+\))",line)
        if git:
            self.status.update(git[1],git[1])
            return
        plan = re.match(r"(Inst|Conf) ([a-z0-9][a-z0-9.+:-]{0,79}) (?:\[[^]]*\] )?\(([0-9][\w.+:~-]{0,70})(?: |\))",line)
        if plan:
            self.status.update("Simulating package changes","Plan · "+" ".join(plan.groups()))
            return
        match = re.fullmatch(r"(?:Need to get [\d.,]+ [kMGT]?B of archives\.|Fetched [\d.,]+ [kMGT]?B in [\dhms ]+(?: \([\d.,]+ [kMGT]?B/s\))?|\d+ upgraded, \d+ newly installed, \d+ to remove and \d+ not upgraded\.|added \d+ packages? in \d+[ms]+)",line)
        if match:
            self.status.update("",line)
            return
        for prefix,label in self.labels.items():
            if not line.startswith(prefix):
                continue
            self.counts[prefix] = n = self.counts.get(prefix,0)+1
            detail = label
            if prefix in ("Get:","Hit:","Ign:","Err:"):
                # Strip repository, credentials, suite, and arbitrary diagnostic text.
                item = re.match(r"(?:Get|Hit|Ign|Err):(\d+) \S+ \S+ \S+ ([a-z0-9][a-z0-9+.-]{0,70}) \S+ ([0-9][\w.+:~-]{0,70})(?: (\[[0-9.,]+ [kMGT]?B\]))?$",line)
                index = re.match(r"\d+",line[len(prefix):])
                detail = prefix+(" ".join(filter(None,item.groups())) if item else f"{index[0] if index else n}  {label}")
            elif prefix in ("Setting up ","Unpacking ","Processing triggers"):
                item = re.match(r"(Setting up|Unpacking|Processing triggers for) ([a-z0-9][a-z0-9.+:-]{0,79}) \(([0-9][\w.+:~-]{0,70})\)",line)
                if item:
                    detail = f"{item[1]} {item[2]} ({item[3]})"
            elif prefix in ("Collecting ","Building wheel for "):
                package = re.match(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,60}(?=[ =<>\[]|$)",line[len(prefix):])
                if package:
                    detail = prefix+package[0]
            elif prefix.startswith(("Reading","Building dependency","Installing collected")):
                detail = ("Building dependency tree" if prefix=="Building dependency" else prefix)+"…"
            count = f" · {n}" if prefix.endswith((":", " ")) else ""
            self.status.update(label+count,detail)
            return
        for marker,label in (("Temporary failure resolving","Cannot resolve the repository address"),
                             ("Connection timed out","Repository connection timed out"),
                             ("Network is unreachable","Network is unreachable"),
                             ("Could not connect to","Could not connect to the repository")):
            if marker in line:
                self.status.update(label,label)
                return


def packages(argv,env,timeout):
    """Drain APT incrementally. Never forward repository URLs or script output."""
    code,output = stream(argv,env,timeout)
    if code:
        raise ValueError(output[-600:] or "Package command failed.")
    return output


def stream(argv,env,timeout,*,cwd=None,full=False):
    """Keep simulation evidence intact. Other commands only need an error tail."""
    feed = Output().feed
    limit = time.monotonic()+timeout
    tail = bytearray()
    with subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          env=env,cwd=cwd) as proc, selectors.DefaultSelector() as poll:
        try:
            poll.register(proc.stdout,selectors.EVENT_READ)
            while True:
                remaining = limit-time.monotonic()
                if remaining<=0 or not poll.select(remaining):
                    raise subprocess.TimeoutExpired(argv,timeout)
                chunk = os.read(proc.stdout.fileno(),16384)
                if not chunk:
                    break
                tail.extend(chunk)
                if not full:
                    del tail[:-8192]
                elif len(tail)>4*1024*1024:
                    raise ValueError("Package plan too large to review.")
                feed(chunk)
            feed(b"\n")
            code = proc.wait(timeout=max(0,limit-time.monotonic()))
        except BaseException:
            proc.kill()
            raise
    return code,tail.decode(errors="replace").strip()
