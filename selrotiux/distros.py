"""PRoot-Distro 5 container controls. Only fixed operations reach the terminal."""
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from html import escape
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import stat
import subprocess

from .imports import clean_env
from .launcher import icon
from .playful import chart

PAGES = {"distros","distro","distro-review"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,126}")
IMAGE = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)?(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})?")
TITLES = {"login":"Open terminal","backup":"Back up","rename":"Rename","remove":"Remove","install":"Install"}


def root():
    return Path(os.environ.get("PREFIX","/data/data/com.termux/files/usr")) / "var/lib/proot-distro/containers"


def summary():
    if not shutil.which("proot-distro"):
        return "Set up","Install proot-distro",None
    try:
        names = [item.name for item in root().iterdir() if NAME.fullmatch(item.name)
                 and not item.is_symlink() and (item/"rootfs").is_dir()]
    except OSError:
        return "Open","Check installed distros",None
    return str(len(names))+" installed",", ".join(sorted(names)[:2]) or "Add a Linux distro",None


def cli():
    program = shutil.which("proot-distro")
    if not program or not Path(program).is_absolute():
        raise ValueError("Install proot-distro in Packages first.")
    return program


def environment():
    return dict(clean_env(),PD_FORCE_NO_COLORS="true",TERM="xterm-256color",PWD=str(Path.home()))


def query(*args):
    result = subprocess.run([cli(),*args],capture_output=True,env=environment(),cwd=Path.home(),
                            timeout=18,text=True,errors="replace",stdin=subprocess.DEVNULL)
    if result.returncode:
        raise ValueError("PRoot-Distro could not read containers. Check version 5 in Packages.")
    return result.stdout if args[0]=="list" else result.stdout+"\n"+result.stderr


def snapshot():
    installed = [name for name in query("list","--quiet").splitlines() if NAME.fullmatch(name)]
    sessions = {}
    for row in query("ps").splitlines():
        fields = row.strip().split(None, 5)
        if len(fields)>=3 and fields[0].isdigit() and fields[1] in installed:
            sessions[fields[1]] = sessions.get(fields[1],0)+1
    return {name:sessions.get(name,0) for name in sorted(installed)}


def identity(name):
    if not NAME.fullmatch(name):
        raise ValueError("Enter a container name starting with a letter or digit.")
    target = root()/name
    try:
        info = target.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode) or not stat.S_ISDIR((target/"rootfs").lstat().st_mode):
        raise ValueError("Check this container in Termux. Links are blocked.")
    return info.st_dev, info.st_ino, info.st_ctime_ns


@dataclass(frozen=True)
class Operation:
    kind: str
    name: str
    argv: tuple
    previous: tuple | None
    output: Path | None = None

    def check(self):
        if self.argv[0]!=cli() or self.previous!=identity(self.name):
            raise ValueError("Container changed. Refresh Linux distros.")
        if self.kind=="install" and os.path.lexists(Path.home()/self.argv[-1]):
            raise ValueError("An existing local path matches the image name.")
        if self.kind=="rename" and identity(self.argv[-1]) is not None:
            raise ValueError("That name is in use.")
        if self.kind in ("remove","rename","backup") and snapshot().get(self.name):
            raise ValueError("Close active sessions for this distro first.")
        if self.output:
            parent = self.output.parent
            if parent.is_symlink() or os.path.lexists(self.output):
                raise ValueError("Choose a fresh backup location.")
            parent.mkdir(mode=0o700,exist_ok=True)


def operation(kind,name,value=""):
    before = identity(name)
    if kind=="install":
        if before is not None or not IMAGE.fullmatch(value) or len(value)>220:
            raise ValueError("Use a new container name and a Docker Hub image such as debian:stable-slim.")
        return Operation(kind,name,(cli(),"install","--name",name,value),None)
    if before is None:
        raise ValueError("Container missing. Refresh Linux distros.")
    args = [cli(),kind]
    output = None
    if kind=="login":
        args += ["--isolated"]
        if value:
            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.-]{0,62}",value):
                raise ValueError("Enter a Linux username.")
            args += ["--user",value]
        args += [name]
    elif kind=="rename":
        if identity(value) is not None:
            raise ValueError("That name is already in use.")
        args += [name,value]
    elif kind=="backup":
        suffix = datetime.now().strftime("%Y%m%d-%H%M")+"-"+secrets.token_hex(4)
        output = Path.home()/"Selroti Backups"/f"{name}-{suffix}.tar.gz"
        args += ["--output",str(output),name]
    elif kind=="remove":
        args += [name]
    else:
        raise ValueError("Unknown distro action.")
    return Operation(kind,name,tuple(args),before,output)


class Distros:
    def __init__(self,projects):
        self.p = projects
        self.b = projects.button
        self.origin = "dashboard"
        self.items = {}

    def open(self,origin="dashboard"):
        self.origin = origin
        self.reload()

    def reload(self):
        def done(items):
            self.items = items
            self.p.show("distros")
        if not shutil.which("proot-distro"):
            done({})
        else:
            self.p.job("Checking Linux distros…",snapshot,done)

    def back(self):
        page = self.p.session.page
        if page=="distro-review":
            self.p.show(self.parent)
        elif page=="distro":
            self.p.show("distros")
        else:
            self.p.show(self.origin)

    def select(self,name):
        self.name = name
        self.p.show("distro")

    def prepare(self,kind,custom=False):
        name = getattr(self,"name","")
        value = ""
        if kind=="install":
            answer = self.p.window.prompt("Install from Docker Hub",[("image","Image · debian:stable-slim"),("name","New container name")])
            if not answer:
                return
            name,value = answer["name"],answer["image"]
        elif custom or kind=="rename":
            answer = self.p.window.prompt(name,[("name","New container name" if kind=="rename" else "Linux username")])
            if not answer:
                return
            value = answer["name"]
        self.op = operation(kind,name,value)
        self.parent = self.p.session.page
        self.p.show("distro-review")

    def execute(self):
        op = self.op
        if op.kind=="remove":
            answer = self.p.window.prompt("Delete permanently",[("name","Type "+op.name+" to confirm")])
            if not answer:
                return
            if answer["name"]!=op.name:
                raise ValueError("Container name did not match. Nothing was removed.")
        self.p.terminals.start(distro=op)

    def backups(self):
        files = self.p.files
        files.reset()
        files.origin = "distros"
        self.p.show("files")
        files.browse(Path.home()/"Selroti Backups")

    def page(self,page):
        b = self.b
        if page=="distros":
            html = '<h1>Linux distros</h1>'
            if not shutil.which("proot-distro"):
                return html+'<p>Install proot-distro 5 in Termux to manage Linux containers.</p>'+b("packages","Open Packages",partial(self.p.packages.open,"distros"),"primary")
            running = sum(self.items.values())
            html += ('<div class="linux-hero"><div>'+icon("terminal")+'PRoot-Distro</div><strong>'
                     +str(len(self.items))+' installed</strong><small>'+str(running)
                     +(' running session' if running==1 else ' running sessions')+'</small>'+chart("linux")+'</div>')
            html += b("install-linux",icon("plus")+"Install distro",partial(self.prepare,"install"),"primary")
            html += '<div class="row"><h2>Containers</h2>'+b("reload-linux",icon("refresh")+"Refresh",self.reload)+"</div>"
            for i,(name,count) in enumerate(self.items.items()):
                detail = f"{count} active" if count else "Stopped"
                html += b(f"container-{i}",'<span class="badge mint">'+icon("layers")+'</span><span>'+escape(name)+
                          '<small>'+detail+'</small></span>'+icon("out"),partial(self.select,name),"option shortcut")
            if (Path.home()/"Selroti Backups").is_dir():
                html += b("backups",icon("folder")+"Open backups"+icon("out"),self.backups,"option")
            return html+b("linux-sessions",icon("terminal")+"Terminal sessions",partial(self.p.terminals.hub,"distros"),"secondary")
        if page=="distro":
            html = '<h1>'+escape(self.name)+'</h1><p>Start a Linux shell with isolated host mounts. Type exit to end the session.</p>'
            html += b("linux-login",icon("terminal")+"Open terminal",partial(self.prepare,"login"),"primary")
            html += b("linux-user","Log in as another user",partial(self.prepare,"login",True),"secondary")
            html += b("ai-help",icon("chat")+"Ask about Linux tools",partial(self.p.ai.linux,self.name),"option")
            html += b("guided-setup",icon("layers")+"Install a tool",partial(self.p.ai.installer.open,self.name),"option")
            for kind,glyph in (("backup","layers"),("rename","sort"),("remove","close")):
                html += b("linux-"+kind,icon(glyph)+TITLES[kind]+icon("out"),partial(self.prepare,kind),"option")
            return html
        op = self.op
        note = {"install":"Downloads a Docker Hub image into Termux. Check the publisher and allow space for the image and extracted files.",
                "login":"Uses isolated mounts. PRoot cannot safely contain untrusted programs. Run only software you trust.",
                "rename":"Existing scripts or shortcuts that use the old name may stop working.",
                "backup":"Writes a new compressed archive in Termux Home. Check free space and keep the archive private.",
                "remove":"Permanently deletes this container and all files inside it. The recycle bin cannot restore it. Back up first."}[op.kind]
        return ("<h1>"+TITLES[op.kind]+" · "+escape(op.name)+"?</h1><p>"+note+"</p><pre>"+escape(shlex.join(op.argv))
                +"</pre><p>Progress appears in Terminal. Keep SelrotiUX open until finished.</p>"
                +b("confirm-linux",TITLES[op.kind],self.execute,"primary")+b("cancel-linux","Cancel",self.back,"secondary"))
