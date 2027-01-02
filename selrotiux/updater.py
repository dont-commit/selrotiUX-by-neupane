"""Stable updater. This module must also run without importing the graphical application."""
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import Request, urlopen
from zipfile import ZipFile, BadZipFile

RELEASES = "https://github.com/dont-commit/selrotiUX-by-neupane/releases"
LIMIT = 16 * 1024 * 1024
MANIFEST = 16384
DEFAULTS = dict(check=True, download=True, auto=False, notify=True, recover=True, keep=3)
HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[2] if HERE.parent.name=="slots" and HERE.parents[1].name==".updates" else HERE
DBS = ("preferences.sqlite3","workspace/records/projects.sqlite3","routines.sqlite3","recycle.sqlite3")


def version(value):
    if not isinstance(value,str) or not re.fullmatch(r"(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}",value,re.ASCII):
        raise ValueError("Only numbered stable releases are supported.")
    return tuple(map(int,value.split(".")))


def atomic(path, data):
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError("Linked update paths are blocked.")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
        if os.name=="posix":
            fd = os.open(path.parent,os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        tmp.unlink(missing_ok=True)


def read(path, default):
    if path.is_symlink():
        raise ValueError("Linked update records are blocked.")
    if not path.exists():
        return default
    return json.loads(path.read_bytes())


def write(path, data):
    atomic(path,json.dumps(data,separators=(",",":")).encode())


@contextmanager
def lock(path, message):
    import fcntl
    if path.is_symlink():
        raise ValueError("Linked lock is blocked.")
    with path.open("a") as handle:
        try:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(message) from None
        yield


def fetch(url, size, report, *, envelope=False):
    if not url.startswith(RELEASES+"/"):
        raise ValueError("Only official releases are accepted.")
    with urlopen(Request(url,headers={"User-Agent":"selrotiUX stable"}),timeout=15) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("HTTPS required.")
        data = bytearray()
        # The signed size covers the ZIP. The transport also carries one
        # bounded JSON header line. unpack() verifies both parts separately.
        limit = size+MANIFEST+1 if envelope else size
        header = None
        while True:
            block = response.read(min(65536,limit+1-len(data)))
            if not block:
                return bytes(data)
            data.extend(block)
            if envelope and header is None:
                split = data.find(b"\n")
                if split>MANIFEST or (split<0 and len(data)>MANIFEST):
                    raise ValueError("Invalid update header.")
                if split>=0:
                    header = split+1
                    limit = size+header
            if len(data)>limit:
                raise ValueError("Unexpected download size.")
            if envelope and header is not None:
                report(f"Downloading · {len(data)-header:,} of {size:,} bytes")


def verified(raw, key):
    if len(raw)>MANIFEST:
        raise ValueError("Update description is too large.")
    try:
        record = json.loads(raw)
        meta = record["release"]
        signature = b64decode(record["signature"],validate=True)
        body = json.dumps(meta,sort_keys=True,separators=(",",":")).encode()
        if len(signature)!=64 or not isinstance(meta,dict):
            raise ValueError
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError("Invalid update description.") from exc
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/"message").write_bytes(body)
        (folder/"signature").write_bytes(signature)
        if not shutil.which("openssl"):
            raise ValueError("Install openssl-tool in Termux to verify releases.")
        result = subprocess.run(["openssl","pkeyutl","-verify","-rawin","-pubin","-inkey",str(key),
                                 "-in",str(folder/"message"),"-sigfile",str(folder/"signature")],
                                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        if result.returncode:
            raise ValueError("Signature check failed. Nothing was installed.")
    version(meta.get("version"))
    if (meta.get("product")!="selrotiUX" or meta.get("format")!=1 or meta.get("profile")!=1
            or meta.get("binding")!="0.1.6" or not isinstance(meta.get("size"),int)
            or not 0<meta["size"]<=LIMIT or not isinstance(meta.get("notes"),str)
            or not re.fullmatch("[0-9a-f]{64}",meta.get("sha256",""))):
        raise ValueError("Incompatible update. Use the official installer.")
    return meta


def unpack(data, key):
    line, sep, payload = data.partition(b"\n")
    meta = verified(line,key)
    if not sep or len(payload)!=meta["size"] or sha256(payload).hexdigest()!=meta["sha256"]:
        raise ValueError("Incomplete or damaged update. Download again.")
    prefix = "selrotiux-"+meta["version"]+"/"
    files = {}
    try:
        with ZipFile(BytesIO(payload)) as z:
            if sum(f.file_size for f in z.infolist())>48*1024*1024:
                raise ValueError("Too much expanded data.")
            for entry in z.infolist():
                path = entry.filename.removeprefix(prefix)
                if (not entry.filename.startswith(prefix) or not path or "\\" in path or ":" in path
                        or PurePosixPath(path).is_absolute() or ".." in path.split("/")
                        or str(PurePosixPath(path))!=path or path in files or path.startswith(".")):
                    raise ValueError("Invalid update file path.")
                files[path] = z.read(entry)
    except BadZipFile as exc:
        raise ValueError("Damaged release ZIP.") from exc
    if files.get("selrotiux/release.pub")!=key.read_bytes() or "selrotiux/__main__.py" not in files:
        raise ValueError("This release requires a new installer.")
    return meta,files


def wifi():
    if not shutil.which("termux-wifi-connectioninfo"):
        return False
    try:
        data = subprocess.check_output(["termux-wifi-connectioninfo"],timeout=6,stderr=subprocess.DEVNULL)
        return json.loads(data).get("supplicant_state")=="COMPLETED"
    except (ValueError,OSError,AttributeError,subprocess.SubprocessError):
        return False


def notify(text):
    if shutil.which("termux-toast"):
        try:
            subprocess.Popen(["termux-toast",text],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:
            pass


class Manager:
    def __init__(self, root=ROOT, home=None, report=print):
        self.root = Path(root).resolve()
        self.home = (home or Path.home()).resolve()
        self.profile = self.home/".local/share/selrotiux"
        self.base = self.root/".updates"
        self.slots = self.base/"slots"
        self.key = self.root/"selrotiux/release.pub"
        self.state = self.base/"state.json"
        self.report = report
        if self.base.is_symlink() or self.slots.is_symlink():
            raise ValueError("Linked installation blocked.")

    def capture_previous(self, known):
        """Save a verified local pre-updater installation once, never a downloaded alpha."""
        if not known or self.state.exists():
            return
        prior = read(self.root/".selroti-install.json",{}).get("version","")
        if prior not in ("0.33.0a1","0.33.0a2","0.32.0a1"):
            return
        if not {"selrotiux/__main__.py","selrotiux/__init__.py"}<=known.keys():
            return
        items = {}
        for path, expected in known.items():
            if (not path or Path(path).is_absolute() or ".." in Path(path).parts
                    or path.startswith(".") or "\\" in path or ":" in path):
                raise ValueError("Invalid old installation receipt.")
            source = self.root/path
            if source.is_symlink() or not source.is_file() or any(p.is_symlink() for p in source.parents):
                return
            items[path] = source.read_bytes()
            if sha256(items[path]).hexdigest()!=expected:
                return
        self.slots.mkdir(mode=0o700,parents=True,exist_ok=True)
        slot = Path(tempfile.mkdtemp(prefix="slot-",dir=self.slots))
        for name, body in items.items():
            target = slot/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(body)
        record = dict(slot=slot.name,version=prior,size=sum(map(len,items.values())),
                      time=int(time.time()),legacy=known)
        return record

    def load(self):
        return read(self.state,dict(versions=[],events=[],blocked=[]))

    def save(self, state, message):
        state["events"] = [{"time":int(time.time()),"message":message}]+state["events"][:19]
        write(self.state,state)
        try:
            self.report(message)
        except OSError:
            pass

    def prefs(self):
        return DEFAULTS | read(self.base/"settings.json",{})

    def info(self):
        return read(self.base/"check.json",{})

    def set(self, name, value):
        write(self.base/"settings.json",self.prefs()|{name:value})
        if name=="skip" and value:
            with lock(self.base/"change.lock","Update in progress."):
                state = self.load()
                if state.get("pending",{}).get("version")==value:
                    state.pop("pending")
                    state["next"] = False
                    self.save(state,"Skipped "+value)

    def slot(self, entry):
        name = entry["slot"]
        if not re.fullmatch(r"slot-[a-z0-9_]+",name) or (self.slots/name).is_symlink():
            raise ValueError("Invalid installation slot.")
        return self.slots/name

    def check(self, automatic=False):
        with lock(self.base/"network.lock","An update check is already running."):
            info = self.info()
            now = int(time.time())
            prefs = self.prefs()
            if automatic and (not prefs["check"] or 0<=now-info.get("checked",0)<86400
                              or 0<=now-info.get("attempt",0)<3600):
                return
            info["attempt"] = now
            write(self.base/"check.json",info)
            self.report("Checking the official stable release")
            raw = fetch(RELEASES+"/latest/download/stable.json",MANIFEST,self.report)
            meta = verified(raw,self.key)
            v = meta["version"]
            if version(v)<version(info.get("version","0.0.0")):
                raise ValueError("GitHub returned an older manifest. Check again later.")
            write(self.base/"check.json",meta|{"checked":now,"attempt":now})
            current = self.load()
            available = "legacy" in current["versions"][0] or version(v)>version(current["versions"][0]["version"])
            if automatic and available and v not in current["blocked"] and prefs.get("skip")!=v:
                if prefs["notify"]:
                    notify("selrotiUX "+v+" available · Settings → System updates")
                if prefs["download"] and self.load().get("pending") is None and wifi():
                    self.download(meta,automatic=True)
            return meta

    def background(self):
        def task():
            time.sleep(2)
            try:
                self.check(True)
            except Exception:
                # Preserve valid offline state. Manual checks show the actual error.
                return
        if self.state.is_file() and self.prefs()["check"]:
            threading.Thread(target=task,daemon=True,name="stable-check").start()

    def download(self, meta, automatic=False):
        v = meta["version"]
        version(v)
        size = meta["size"]
        if type(size)!=int or not 0<size<=LIMIT:
            raise ValueError("Check for updates again.")
        self.space()
        data = fetch(RELEASES+"/download/v"+v+"/selrotiux-"+v+".sux",size,self.report,envelope=True)
        return self.stage(data,expected=v,automatic=automatic)

    def space(self):
        required = 128*1024**2 + sum((self.profile/f).stat().st_size for f in DBS if (self.profile/f).is_file())
        if shutil.disk_usage(self.root).free<required:
            raise ValueError(f"Free at least {required//1024**2+1} MiB for an update and backup.")

    def stage(self, data, expected=None, automatic=False):
        self.report("Verifying the publisher signature and download")
        self.space()
        meta, files = unpack(data,self.key)
        v = meta["version"]
        self.base.mkdir(exist_ok=True,mode=0o700)
        with lock(self.base/"change.lock","An update is already in progress."):
            state = self.load()
            if state["versions"] and state.get("trial"):
                raise ValueError("Start the current version successfully before updating again.")
            if expected and v!=expected:
                raise ValueError("Release changed. Check again.")
            if state["versions"] and "legacy" not in state["versions"][0] and version(v)<=version(state["versions"][0]["version"]):
                raise ValueError("Use Version history to go back to an earlier installation.")
            if automatic and (v in state["blocked"] or state.get("pending") or self.prefs().get("skip")==v):
                return
            self.report("Preparing a separate copy of selrotiUX")
            self.slots.mkdir(mode=0o700,exist_ok=True)
            slot = Path(tempfile.mkdtemp(prefix="slot-",dir=self.slots))
            try:
                for path, body in files.items():
                    dest = slot/path
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    dest.write_bytes(body)
                atomic(slot/"release.sux",data)
                entry = dict(version=v,slot=slot.name,time=int(time.time()),size=sum(map(len,files.values()))+len(data))
                self.probe(entry)
            except BaseException:
                shutil.rmtree(slot)
                raise
            old = state.get("pending")
            state["pending"] = entry
            state["next"] = False
            self.save(state,"Verified "+v+" · ready to install")
            if old:
                shutil.rmtree(self.slot(old),ignore_errors=True)
            return v

    def probe(self, entry, profile=None):
        self.report("Checking Python, Termux:GUI and database compatibility")
        script = """import sys, pathlib, sqlite3
sys.path.insert(0,sys.argv[1])
import selrotiux,selrotiux.__main__,termuxgui
from selrotiux import storage,render,android,automation
from selrotiux.engine import Library
from importlib.metadata import version
if selrotiux.__version__!=sys.argv[2] or version('termuxgui')!='0.1.6': raise ValueError('Runtime mismatch')
if len(sys.argv)>3:
    p=pathlib.Path(sys.argv[3])
    storage.open_store(p).close()
    Library(p/'workspace')
    automation.Store(p).all()
"""
        args = [str(self.root/".venv/bin/python"),"-I","-B","-c",script,str(self.slot(entry)),entry["version"]]
        if profile:
            args.append(str(profile))
        try:
            subprocess.run(args,check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except (OSError,subprocess.SubprocessError) as exc:
            raise ValueError("Compatibility check failed. Check Python, saved data and the GUI binding.") from exc

    def validate(self, entry):
        slot = self.slot(entry)
        if "legacy" in entry:
            for name, expected in entry["legacy"].items():
                path = slot/name
                if not path.is_relative_to(slot) or ".." in path.parts or path.is_symlink() or sha256(path.read_bytes()).hexdigest()!=expected:
                    raise ValueError("The saved pre-updater version changed.")
            return
        meta, files = unpack((slot/"release.sux").read_bytes(),self.key)
        if meta["version"]!=entry["version"] or any((slot/name).is_symlink() or
                (slot/name).read_bytes()!=data for name,data in files.items()):
            raise ValueError("Saved release changed. Repair before starting.")
        return files

    def checkpoint(self, entry):
        self.report("Backing up settings, projects, routines and recycle bin")
        folder = self.profile/"installation-backups"
        folder.mkdir(parents=True,exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix="update-",dir=folder))
        helper = runpy.run_path(str(self.root/"tools/install.py"))
        helper["checkpoint"](self.home,backup)
        with tempfile.TemporaryDirectory(dir=self.base) as tmp:
            for name in DBS:
                source = backup/Path(name).name
                if source.is_file():
                    dest = Path(tmp)/name
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(source,dest)
            def schemas():
                result = {}
                for name in DBS:
                    path = Path(tmp)/name
                    if path.is_file():
                        with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
                            result[name] = db.execute("PRAGMA user_version").fetchone()[0]
                        db.close()
                return result
            before = schemas()
            self.probe(entry,Path(tmp))
            after = schemas()
            if any(after.get(k)!=v for k,v in before.items()):
                raise ValueError("This release changes saved data formats. Use the migration installer.")
        return backup.name

    def idle(self):
        runpy.run_path(str(self.root/"tools/install.py"))["check_projects"](self.profile)

    def switch(self, v, rollback=False, held=False, legacy=None):
        from contextlib import nullcontext
        with lock(self.base/"change.lock","Update in progress."), (
                nullcontext() if held else lock(self.profile/"scheduler.lock","A scheduled routine is running.")):
            self.idle()
            self.space()
            state = self.load()
            old = [legacy] if legacy else state["versions"]
            target = next((r for r in old[1:] if r["version"]==v),None) if rollback else state.get("pending")
            if not target or target["version"]!=v:
                raise ValueError("Version unavailable. Reopen System updates.")
            self.report("Rechecking the selected version")
            self.validate(target)
            backup = self.checkpoint(target)
            self.idle()
            if not rollback:
                state.pop("pending")
            state["next"] = False
            replaced = [r for r in old if r!=target and r["version"]==v]
            state["versions"] = [target]+[r for r in old if r["version"]!=v]
            state["trial"] = bool(old) and "legacy" not in target
            state["backup"] = backup
            if rollback:
                state.pop("pending",None)
                state["blocked"] = list(dict.fromkeys([old[0]["version"]]+state["blocked"]))[:20]
            else:
                state["blocked"] = [x for x in state["blocked"] if x!=v]
            self.save(state,("Restored " if rollback else "Activated ")+v)
            for stale in replaced:
                shutil.rmtree(self.slot(stale),ignore_errors=True)
            return v

    def queue(self,v):
        with lock(self.base/"change.lock","Update in progress."):
            state = self.load()
            if v is None:
                state["next"] = False
                self.set("auto",False)
                self.save(state,"Automatic installation cancelled")
                return
            if state.get("pending",{}).get("version")!=v:
                raise ValueError("Download again before installing.")
            state["next"] = True
            self.save(state,"Scheduled "+v+" for next launch")

    def ready(self):
        if not self.load().get("trial"):
            return
        with lock(self.base/"change.lock","Update in progress."):
            state = self.load()
            state["trial"] = False
            self.save(state,"Startup verified · "+state["versions"][0]["version"])
            self.prune(state)

    def prune(self,state):
        keep = 1+max(1,min(5,int(self.prefs()["keep"])))
        if len(state["versions"])>keep and not state.get("trial"):
            extra = state["versions"][keep:]
            state["versions"] = state["versions"][:keep]
            write(self.state,state)
            for item in extra:
                shutil.rmtree(self.slot(item),ignore_errors=True)

    def recover(self):
        state = self.load()
        if not state.get("trial") or len(state["versions"])<2 or not self.prefs()["recover"]:
            return False
        bad, previous = state["versions"][:2]
        self.switch(previous["version"],rollback=True)
        state = self.load()
        state["trial"] = False
        state["versions"] = [e for e in state["versions"] if e["slot"]!=bad["slot"]]
        self.save(state,"Startup failed · restored "+previous["version"]+" after "+bad["version"])
        return True

    def repair(self,held=False):
        from contextlib import nullcontext
        with lock(self.base/"change.lock","Update in progress."), (
                nullcontext() if held else lock(self.profile/"scheduler.lock","A scheduled routine is running.")):
            self.idle()
            self.space()
            state = self.load()
            item = state["versions"][0]
            old = self.slot(item)
            if "legacy" in item:
                raise ValueError("Return to the stable release using --rollback before repairing.")
            data = (old/"release.sux").read_bytes()
            meta, files = unpack(data,self.key)
            if meta["version"]!=item["version"]:
                raise ValueError("Download the official installer to repair this version.")
            helper = runpy.run_path(str(self.root/"tools/install.py"))
            if not helper["binding"](self.root/".venv/bin/python"):
                wheel = (self.base/"binding.whl").read_bytes()
                if helper["digest"](wheel)!=helper["WHEEL_SHA"]:
                    raise ValueError("Use the offline installer to repair Python.")
                backup = Path(tempfile.mkdtemp(dir=self.base,prefix="runtime-"))
                helper["setup"](self.root,wheel,backup,True)
            slot = Path(tempfile.mkdtemp(prefix="slot-",dir=self.slots))
            for name,body in files.items():
                atomic(slot/name,body)
            atomic(slot/"release.sux",data)
            item["slot"] = slot.name
            self.probe(item)
            self.save(state,"Repaired "+item["version"])
            shutil.rmtree(old,ignore_errors=True)

    def clean(self):
        with lock(self.base/"change.lock","Update in progress."):
            state = self.load()
            active = state["versions"]
            if not active:
                raise ValueError("No active version.")
            self.prune(state)
            names = {e["slot"] for e in state["versions"]+[state.get("pending",{"slot":""})]}
            for folder in self.slots.glob("slot-*"):
                if folder.name not in names and folder.is_dir() and not folder.is_symlink():
                    shutil.rmtree(folder)
            self.save(state,"Cleaned unused app copies")

    def startup(self):
        state = self.load()
        prefs = self.prefs()
        pending = state.get("pending")
        if pending and not state.get("trial"):
            v = pending["version"]
            if state.get("next") or (prefs["auto"] and v not in state["blocked"] and prefs.get("skip")!=v):
                try:
                    self.switch(v)
                except (OSError,ValueError,sqlite3.Error,subprocess.SubprocessError) as exc:
                    self.report("Deferred update · "+str(exc))
                    notify("Update deferred. Check System updates.")
        return self.load()["versions"][0]
