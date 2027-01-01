"""In-process PTY handles. No network listener or on-disk terminal transcript."""
import base64
from functools import partial
from html import escape
import os
from pathlib import Path
import re
import shlex
import select
import shutil
import struct
import subprocess
import sys
import threading

from .launcher import icon
from .imports import clean_env

PAGES = ("sessions","shell-review","script-review","console","end-console","exit-terminals")
MAX_BACKLOG = 128 * 1024
MAX_SCRIPT = 4 * 1024 * 1024


def script_data(access, path):
    if path.suffix.lower() not in (".sh", ".bash") or not str(path).isprintable():
        raise ValueError("Choose a Bash script with a printable filename.")
    raw, meta = access.read(path, MAX_SCRIPT)
    if not raw.strip() or b"\0" in raw:
        raise ValueError("Choose a non-empty text script.")
    return raw, (meta.st_dev, meta.st_ino, meta.st_mtime_ns, meta.st_ctime_ns)


class Pty:
    def __init__(self, title, key=None):
        self.title, self.key = title, key
        self.proc = None
        self.lock = threading.Lock()
        self.closed = threading.Event()
        self.output = bytearray()
        self.pending = bytearray()
        self.total = 0
        self.master, self.slave = os.openpty()
        try:
            os.set_blocking(self.master, False)
            self.resize(44, 24)
        except Exception:
            self.close()
            raise

    def resize(self, cols, rows):
        import fcntl
        import termios
        if not (8 <= cols <= 300 and 2 <= rows <= 150):
            raise ValueError("Invalid terminal dimensions.")
        with self.lock:
            if self.master is not None and not self.closed.is_set():
                fcntl.ioctl(self.master,termios.TIOCSWINSZ,struct.pack("HHHH",rows,cols,0,0))

    def shell(self, path):
        exe = shutil.which("bash") or shutil.which("sh")
        if not exe:
            raise ValueError("No shell installed.")
        args = [exe, "--noprofile", "--norc", "-i"] if exe.endswith("bash") else [exe,"-i"]
        env = dict(os.environ, TERM="xterm-256color", HISTFILE=os.devnull, PS1=r"\w $ ", PWD=str(path))
        self.spawn(path, args, env)

    def script(self, access, path, reviewed, args):
        bash = shutil.which("bash")
        if not bash:
            raise ValueError("Install Bash in Termux first.")
        if script_data(access, path) != reviewed:
            raise ValueError("Script changed. Go back and review the current file.")
        env = dict(clean_env(), TERM="xterm-256color", HISTFILE=os.devnull, PWD=str(path.parent))
        self.spawn(path.parent, [bash, "--noprofile", "--norc", "--", str(path), *args], env)

    def routine(self, access, plan, prepared):
        if prepared != plan.prepare(access):
            raise ValueError("Working folder or program changed. Review the command again.")
        env = dict(clean_env(), TERM="xterm-256color", HISTFILE=os.devnull, PWD=plan.folder)
        self.spawn(Path(plan.folder), plan.argv(prepared), env)

    def spawn(self, path, args, env):
        proc = subprocess.Popen([sys.executable,"-I",str(Path(__file__).with_name("tty_exec.py").resolve()),*args],
                                cwd=path, env=env, stdin=self.slave, stdout=self.slave, stderr=self.slave,
                                start_new_session=True)
        self.attach(proc)

    def attach(self, proc):
        self.proc = proc
        os.close(self.slave)
        self.slave = None
        threading.Thread(target=self.pump, daemon=True).start()

    def pump(self):
        fd = self.master
        try:
            while not self.closed.is_set():
                ready, writable, _ = select.select([fd],[fd] if self.pending else [],[],.04)
                if writable:
                    with self.lock:
                        try:
                            del self.pending[:os.write(fd,self.pending)]
                        except BlockingIOError:
                            pass
                if ready:
                    try:
                        data = os.read(fd,32768)
                    except BlockingIOError:
                        continue
                    if not data:
                        break
                    with self.lock:
                        self.output.extend(data)
                        self.total += len(data)
                        del self.output[:-MAX_BACKLOG]
        except OSError:
            pass  # Linux PTYs return EIO after the last slave closes.
        finally:
            with self.lock:
                self.closed.set()
                self.pending.clear()
                os.close(fd)
                self.master = None
            self.proc.wait()

    def send(self, data):
        with self.lock:
            if self.closed.is_set():
                raise ValueError("Terminal closed.")
            if len(self.pending)+len(data)>65536:
                raise ValueError("Terminal input queue full.")
            self.pending.extend(data)

    def snapshot(self, offset=0, count=MAX_BACKLOG):
        with self.lock:
            start = self.total - len(self.output)
            pos = max(start,offset) - start
            block = bytes(self.output[pos:pos+count])
            return start + pos + len(block), block

    def close(self):
        self.closed.set()
        if self.slave is not None:
            os.close(self.slave)
            os.close(self.master)
            self.slave = self.master = None
        if self.proc and not self.key and self.proc.poll() is None:
            try:
                self.proc.wait(timeout=.45)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()


class Terminals:
    def __init__(self, p):
        self.p = p
        self.items = []
        self.active = None
        self.origin = "dashboard"
        self.ready = False
        self.offset = 0
        self.ended = False

    def back(self):
        page = self.p.session.page
        if page == "script-review":
            self.reviewed, self.script_args = None, ()
        if page == "sessions" and self.origin == "distros":
            return self.p.distros.reload()
        self.p.show({"console":"sessions", "end-console":"console",
                     "exit-terminals":"dashboard",
                     "script-review":"files", "shell-review":"sessions"}.get(page,self.origin))

    def hub(self, origin):
        self.origin = origin
        self.p.show("sessions")

    def review(self, path, origin=None):
        if origin:
            self.origin = origin
        self.path = path
        self.p.show("shell-review")

    def review_script(self, path):
        self.reviewed = script_data(self.p.files.access, path)
        self.script_path, self.script_args = path, ()
        self.p.show("script-review")

    def arguments(self):
        value = self.p.window.prompt("Run once", [("args", "Arguments · quote spaces, leave blank to clear")])
        if value is None:
            return
        raw = value["args"]
        if len(raw) > 2048 or not raw.isprintable():
            raise ValueError("Use up to 2048 printable characters.")
        args = tuple(shlex.split(raw))
        if len(args) > 64:
            raise ValueError("Use up to 64 arguments.")
        self.script_args = args

    def find(self, key):
        return next((item for item in self.items if item.key == key and not item.closed.is_set()),None)

    def display(self, item):
        self.active = item
        self.p.show("console")

    def routine(self, plan, prepared):
        self.start(plan=prepared, routine=plan)

    def start(self, key=None, plan=None, args=(), script=None, routine=None, distro=None):
        if len(self.items)>=6:
            raise ValueError("Close a terminal session first. Limit is six.")
        p = self.p
        if distro:
            title = distro.name+" · "+distro.kind
            self.origin = "distros"
        elif routine:
            title = routine.name
            self.origin = "routine"
        elif script:
            title = script.name
            self.origin = "files"
        elif key:
            title = p.lib.get(key)["name"]
            self.origin = "manage"
        else:
            title = self.path.name or "Home"
        mode = p.session.prefs.mode
        def task():
            item = Pty(title,key)
            try:
                if distro:
                    from .distros import environment
                    distro.check()
                    item.distro = distro.name
                    item.spawn(Path.home(),distro.argv,environment())
                elif routine:
                    item.routine(p.files.access, routine, plan)
                elif script:
                    item.script(p.files.access, script, plan, args)
                elif key:
                    p.lib.launch(key, mode, approved=True, expected=plan, args=args, terminal=item)
                else:
                    with p.files.access.directory(self.path):
                        item.shell(self.path)
                return item
            except Exception:
                item.close()
                raise
        def done(item):
            if script:
                self.reviewed, self.script_args = None, ()
            self.items.append(item)
            self.display(item)
        p.job("Opening terminal…",task,done)

    def stop(self, item):
        if item.key and not item.closed.is_set():
            self.p.lib.stop(item.key)
        item.close()

    def shutdown(self):
        for item in self.items:
            try:
                self.stop(item)
            except (OSError,ValueError):
                item.close()

    def remove(self):
        def finish(_):
            self.items.remove(self.active)
            self.active = None
            self.p.show("sessions")
        self.p.job("Closing session…",partial(self.stop,self.active),finish)

    def line(self):
        value = self.p.window.prompt("Terminal input",[("line","Line to send · avoid secrets")])
        if value is not None:
            self.active.send(value["line"].encode()+b"\r")

    def message(self, payload):
        if payload == "ready":
            self.ready = True
        elif self.ready:
            dims = re.fullmatch(r"size-(\d{1,3})-(\d{1,3})",payload)
            if dims:
                self.active.resize(*map(int,dims.groups()))
            elif re.fullmatch(r"key-[a-zA-Z0-9_=-]{1,4096}",payload):
                self.active.send(base64.b64decode(payload[4:],altchars=b"-_",validate=True))
            else:
                raise ValueError("Invalid terminal event.")

    def update(self, view):
        if not self.ready:
            return
        item = self.active
        self.offset, data = item.snapshot(self.offset,16384)
        ended = item.closed.is_set()
        if data or ended != self.ended:
            self.ended = ended
            view.evaluatejs("window.ptyOutput?.('"+base64.b64encode(data).decode()+"',"+str(ended).lower()+")")

    def page(self, page):
        b = self.p.button
        if page == "exit-terminals":
            return ("<h1>Exit Selroti UX?</h1><p>Interactive sessions are still running. Exiting will close them and clear their scrollback.</p>"
                    +b("keep-terminals","View sessions",partial(self.hub,"dashboard"),"primary")
                    +b("exit-app","End sessions and exit",partial(self.p.show,"exit"),"secondary"))
        if page == "sessions":
            html = '<h1>Terminal</h1><div class="shell-card"><b>&gt;_</b><h2>Termux shell</h2>'
            html += b("new-shell",icon("plus")+"New session",partial(self.review,Path.home().resolve()),"primary")+"</div>"
            html += b("commands",icon("book")+"Command library",partial(self.p.automation.open,"sessions"),"secondary")
            html += "<h2>Sessions · "+str(len(self.items))+"</h2>"
            for i,item in enumerate(self.items):
                state = "Ended" if item.closed.is_set() else "Running"
                kind = "Linux" if hasattr(item,"distro") else "Project" if item.key else "Shell"
                html += b(f"session-{i}",icon("terminal")+"<span>"+escape(item.title)
                          +f"<small>{kind} · {state}</small></span>"+icon("out"),partial(self.display,item),"option")
            return html+"<p>Back keeps sessions open. Exiting Selroti UX closes interactive sessions.</p>"
        if page == "script-review":
            path, args = self.script_path, self.script_args
            raw = self.reviewed[0]
            preview = raw[:16384].decode(errors="replace")
            note = "First 16 KiB shown. The whole file will run." if len(raw) > 16384 else "Script contents"
            return ("<h1>Run " + escape(path.name) + "?</h1><small>Working folder</small><pre>"
                    + escape(str(path.parent)) + "</pre><small>Command</small><pre>"
                    + escape(shlex.join(["bash", "--noprofile", "--norc", "--", str(path), *args])) + "</pre>"
                    "<p>Only run scripts you trust. Scripts can change files and use the network with Termux permissions, even when Files is read only.</p>"
                    + "<details><summary>" + note + "</summary><pre>" + escape(preview) + "</pre></details>"
                    + b("script-args", "Edit arguments" if args else "Add arguments", self.arguments, "secondary")
                    + b("script-start", icon("terminal")+"Run in terminal",
                        partial(self.start, plan=self.reviewed, args=args, script=path), "primary")
                    + b("cancel-script","Cancel",self.back,"secondary"))
        if page == "shell-review":
            return ("<h1>Open shell?</h1><pre>"+escape(str(self.path))+"</pre>"
                    "<p>Commands run with your Termux permissions. File manager write locks do not apply. "
                    "Only enter commands you understand.</p><p>Scrollback stays in memory. Avoid secrets.</p>"
                    +b("start-shell","Open terminal",self.start,"primary"))
        item = self.active
        if page == "end-console":
            return ("<h1>Close "+escape(item.title)+"?</h1><p>This ends the interactive process and clears its scrollback.</p>"
                    +b("stop-console","Close session",self.remove,"primary")
                    +b("cancel-end","Keep session",self.back,"secondary"))
        self.ready = self.ended = False
        self.offset = 0
        html = '<div class="tty-head"><strong>'+escape(item.title)+'</strong><small id="live">Terminal</small>'
        html += b("ai-help",icon("chat","Explain terminal issue"),partial(self.p.ai.terminal,item))
        html += b("end-console","Close",partial(self.p.show,"end-console"))+"</div>"
        html += '<div id="screen" data-channel="'+self.p.session.prefix+'pty-"></div>'
        html += ('<div id="compose"><button id="mode">Line</button>'
                 '<input id="ttyinput" aria-label="Terminal input" autocomplete="off" autocapitalize="off" '
                 'autocorrect="off" spellcheck="false" enterkeyhint="send" placeholder="Type a line…">'
                 '<button id="send">Send</button></div><div id="keys"></div>')
        raw = item.snapshot()[1][-12000:].decode(errors="replace")
        raw = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",raw)
        html += '<div id="basic"><small>Basic mode · refresh for new output. Enable JavaScript at startup for live input.</small><pre>'+escape(raw)+'</pre>'
        if item.closed.is_set():
            return html+"<small>Session ended</small></div>"
        html += b("send-line","Send line",self.line,"secondary")+b("tty-refresh","Refresh",partial(self.display,item),"secondary")
        return html+"</div>"
