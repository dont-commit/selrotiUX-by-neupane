"""A phone-approved, short-lived browser window over the real application models.

The HTTP threads only exchange messages. Session, callbacks and SQLite connections
belong to one worker and are never shared with the phone's GUI event loop.
"""
from concurrent.futures import ThreadPoolExecutor
import base64
import secrets
import threading
import time
from tempfile import TemporaryDirectory
from pathlib import Path

from .. import imports, preview, progress, render, storage, services, work_help
from ..android import problem
from ..session import Session
from ..full_access import HOLDS
from . import tools

HOLD = 5
LIMIT = 1800
HEARTBEAT = 30


class Closed(Exception):
    pass


class Desktop:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.phase = "waiting"
        self.ticket = secrets.token_urlsafe(32)
        self.match = f"{secrets.randbelow(10**6):06}"
        self.deadline = clock()+60
        self.last = clock()
        self.hold = self.status = self.frame = self.prompt_data = self.input = None
        self.event = self.response = self.terminal = None
        self.help_action = self.help_state = self.job_id = None
        self.note = ""
        self.permission = self.decision = None
        self.cv = threading.Condition()
        self.conn = self
        self.working = True
        self.full_control = False
        self.allow_browser_ai = True
        self.closed = threading.Event()

    @property
    def foreground(self):
        now = self.clock()
        return self.phase == "live" and now < self.deadline and now-self.last < HEARTBEAT

    def expired(self):
        return self.clock() >= self.deadline or self.clock()-self.last >= HEARTBEAT or self.phase=="closed"

    def arm(self, frame):
        with self.cv:
            if self.phase == "waiting" and frame:
                self.hold = frame, self.clock()
            elif self.foreground and self.permission and frame:
                self.hold = frame, self.clock(), self.permission["id"]

    def ask_ai(self, task, config, level):
        """The worker waits for a phone gesture bound to this one task."""
        with self.cv:
            self.check()
            end = self.clock()+90
            self.hold = self.decision = None
            self.permission = dict(id=secrets.token_hex(16), task=task, level=level,
                                   seconds=HOLDS[level], model=config.model, provider=config.title,
                                   endpoint=config.url, end=end)
            try:
                while self.decision is None and self.clock()<end:
                    self.cv.wait(.25)
                    self.check()
                return self.decision is True and self.clock()<end
            finally:
                self.permission = self.decision = self.hold = None

    def decide_ai(self, request, frame=None):
        with self.cv:
            if not self.foreground:
                raise ValueError("Browser session ended.")
            info = self.permission
            hold,self.hold = self.hold,None
            if (not info or info["id"]!=request or self.clock()>=info["end"]
                    or self.decision is not None):
                raise ValueError("This task request ended.")
            if frame is not None and (not hold or len(hold)!=3 or hold[0]!=frame or
                    hold[2]!=request or not info["seconds"]<=self.clock()-hold[1]<=info["seconds"]+3):
                raise ValueError("Hold continuously to approve this task.")
            self.decision = frame is not None
            self.cv.notify_all()

    def phone_state(self):
        with self.cv:
            if self.permission:
                return {"request":self.permission.copy()}
            if not self.status:
                return {}
            state = self.status
            command = state.approval.snapshot() if state.approval else None
            if not command and not state.cancel and time.monotonic()-state.start<1:
                return {}
            now,_,elapsed,pause = state.snapshot()
            return dict(job=self.job_id, label=self.message, now=now, elapsed=elapsed,
                        pause=pause, command=command)

    def phone_action(self, job, command=None):
        with self.cv:
            if not self.foreground or self.job_id!=job or not self.status:
                raise ValueError("This job ended.")
            if command is None:
                self.status.pause()
            elif (not self.status.approval or self.status.cancel.is_set()
                  or not self.status.approval.approve(command)):
                raise ValueError("This command is no longer waiting.")

    def approve(self, frame, directory, full_control=False):
        hold, self.hold = self.hold, None
        if (self.phase != "waiting" or self.expired() or not hold or frame != hold[0]
                or not HOLD <= self.clock()-hold[1] <= 8):
            raise ValueError("Hold continuously for five seconds to open the full app.")
        self.start(directory, self.clock()+LIMIT, full_control)

    def start(self, directory, deadline, full_control):
        if self.phase != "waiting" or self.expired() or deadline <= self.clock():
            raise ValueError("Desktop request ended.")
        self.full_control = full_control
        self.phase = "live"
        self.deadline = deadline
        self.thread = threading.Thread(target=self.run, args=(directory,), daemon=True)
        self.thread.start()

    def close(self):
        with self.cv:
            self.phase = "closed"
            self.permission = self.decision = None
            self.ticket = ""
            self.help_state = self.help_action = None
            self.hold = self.frame = self.prompt_data = self.input = self.event = self.response = None
            self.note = ""
            self.preview_url = None
            if self.status:
                self.status.pause()
            self.cv.notify_all()

    def check(self):
        if not self.foreground:
            raise Closed()

    def request(self, body):
        with self.cv:
            ticket = body.get("ticket")
            if (self.expired() or not isinstance(ticket, str) or not ticket.isascii()
                    or not secrets.compare_digest(ticket, self.ticket)):
                raise ValueError
            self.last = self.clock()
            op = body.get("op")
            if op=="stop":
                self.close()
                return {"closed":True}
            if self.phase == "waiting":
                if op != "poll":
                    raise ValueError
                return {"waiting":True}
            if self.permission:
                if op == "deny":
                    self.decide_ai(body.get("request"))
                elif op != "poll":
                    raise ValueError
                info = self.permission
                return {"working":True,"permission":info["id"],"level":info["level"],
                        "seconds":info["seconds"],"expires":max(0,int(info["end"]-self.clock()))}
            if op == "input":
                if (not self.prompt_data or self.input or body.get("id")!=self.prompt_data["id"]):
                    raise ValueError
                self.input = (body.get("values"),)
                self.prompt_data = None
                self.cv.notify_all()
                return {"working":True}
            if op == "command" and self.full_control:
                nonce = body.get("command")
                if not isinstance(nonce,str):
                    raise ValueError
                try:
                    self.phone_action(body.get("job"),nonce)
                except ValueError:
                    # A simultaneous stop or approval won the race. Refresh.
                    pass
                return {"working":True}
            if op in ("help","pause"):
                if not self.status or self.job_id != body.get("job"):
                    return {"working":True}
                if op == "pause":
                    self.status.pause()
                else:
                    action = body.get("action")
                    if not isinstance(action,str) or len(action)>6800 or not self.status.terminal():
                        raise ValueError
                    if not self.help_action:
                        self.help_action = action
                        self.cv.notify_all()
                return {"working":True}
            elif op == "event":
                if (self.working or not self.frame or body.get("token") != self.frame["token"]
                        or not isinstance(body.get("url"),str) or len(body["url"])>6000):
                    raise ValueError
                self.event = body["url"]
                self.working = True
                self.cv.notify_all()
                return {"working":True}
            elif op != "poll":
                raise ValueError
            if self.prompt_data:
                return {"prompt":self.prompt_data}
            if self.status:
                review = self.status.approval.snapshot() if self.status.approval else None
                return {"working":True, "job":self.message, "status":self.status.snapshot(),
                        "review":review[1] if review else None,
                        "command":review[0] if review and self.full_control else None,
                        "log":self.status.terminal(), "jobId":self.job_id, "help":self.help_state}
            if self.working:
                return {"working":True}
            data, self.response = self.response or {}, None
            if self.frame and self.frame["token"] != body.get("token"):
                data["frame"] = self.frame
            if self.terminal and self.terminal.ready:
                tty = self.terminal
                tty.offset, chunk = tty.active.snapshot(tty.offset,16384)
                data["tty"] = [base64.b64encode(chunk).decode(),tty.active.closed.is_set()]
            if self.note:
                data["toast"],self.note = self.note,""
            data["remaining"] = int(self.deadline-self.clock())
            return data

    def prompt(self, title, fields, initial="", *, targets=()):
        with self.cv:
            self.check()
            self.prompt_data = dict(id=secrets.token_hex(16),title=title,fields=fields,
                                    values=initial if isinstance(initial,dict) else {"content":initial},
                                    targets=list(targets))
            while not self.input:
                self.cv.wait(1)
                self.check()
            (values,), self.input = self.input,None
            if values is None:
                return None
            expected = {k for k,_ in fields}
            if targets:
                expected.add("distro")
            if (not isinstance(values,dict) or set(values)!=expected or
                    any(not isinstance(v,str) or "\0" in v for v in values.values())
                    or values.get("distro","") not in ("",*targets)):
                raise ValueError("Invalid input.")
            return {k:v if k=="content" else v.strip() for k,v in values.items()}

    def toast(self, text, long=False):
        self.note = text

    def submit(self, task, success, *, cancel=None, approval=None):
        self.check()
        p = self.session.projects
        helper = work_help.WorkHelp(p.ai,self.pool)
        with self.cv:
            self.check()
            self.message = p.message
            self.job_id = secrets.token_hex(12)
            status = self.status = p.progress = progress.Status(self.message)
            status.cancel, status.approval = cancel, approval
            job = self.pool.submit(status.run,task)
        def wake(_):
            with self.cv:
                self.cv.notify_all()
        job.add_done_callback(wake)
        try:
            while True:
                with self.cv:
                    if not self.foreground:
                        status.pause()
                        break
                    action,self.help_action = self.help_action,None
                if action:
                    try:
                        helper.action(action,status.terminal(),status.snapshot()[2])
                    except Closed:
                        status.pause()
                        break
                helper.poll()
                if job.done() and status.finished is None:
                    status.finish()
                with self.cv:
                    self.help_state = helper.state()
                    if job.done() and not helper.opened and not helper.future and not self.help_action:
                        break
                    if not self.help_action:
                        self.cv.wait(.25)
            result = job.result()
        finally:
            with self.cv:
                self.help_state = self.help_action = self.job_id = None
                self.status = p.progress = None
        if not self.foreground:
            from ..terminal import Pty
            if isinstance(result,Pty):
                result.close()
            raise Closed()
        success(result)

    def preview(self, url):
        self.check()
        self.preview_url = url
        self.extra["preview"] = preview.snapshot(url)

    def upload(self):
        # A private staging file. Nothing is installed by uploading an archive.
        folder = self.session.projects.lib.inbox
        with TemporaryDirectory(dir=folder) as tmp:
            path = folder / ("browser-"+secrets.token_hex(10)+".zip")
            partial = Path(tmp)/"transfer"
            with partial.open("xb") as output:
                self.receive_zip(output)
            self.check()
            if path.exists() or path.is_symlink():
                raise ValueError("Inbox entry already exists.")
            partial.rename(path)
        self.session.projects.inspect(path.name)

    def receive_zip(self,output):
        total = 0
        while True:
            answer = self.prompt("Choose a ZIP from this computer",[("zip-chunk","ZIP")],str(total))
            if not answer:
                raise ValueError("Upload canceled.")
            data = answer["zip-chunk"]
            if data == "done":
                break
            chunk = base64.b64decode(data,validate=True)
            total += len(chunk)
            if not chunk or total>imports.MAX_BYTES:
                raise ValueError("Choose a ZIP up to 128 MiB.")
            output.write(chunk)
        if not total:
            raise ValueError("Empty ZIP.")

    def dispatch(self, url):
        self.check()
        s = self.session
        p = s.projects
        if url=="back":
            if s.page=="dashboard":
                return {"home":True}
            self.preview_url = None
            s.back()
            return
        if url=="preview-refresh" and self.preview_url and s.page=="manage":
            if p.lib.url(p.current) != self.preview_url:
                self.preview_url = None
                return {"previewEnded": True}
            self.preview(self.preview_url)
            return self.extra
        self.preview_url = None
        if not url.startswith(s.prefix):
            raise ValueError("That screen has changed.")
        action = url[len(s.prefix):]
        if s.page=="console" and action.startswith("pty-"):
            p.terminals.message(action[4:])
            return {"ack":True}
        if s.page=="studio" and action.startswith("draft-"):
            try:
                if not p.studio.receive(action[6:]):
                    return {"nextDraft":True}
            except ValueError:
                p.studio.chunks.clear()
                return {"draftError":True}
            return
        source = self.frame["tools"] if action.startswith("desk-") else self.frame["body"]
        if not s.decode(url) or ('"'+url+'"') not in source:
            raise ValueError("Action unavailable on this screen.")
        if action=="pulse":
            if s.page=="dashboard":
                return {"dashboard":p.launcher.monitor.sample(tuple(p.launcher.dashboard_keys))}
            if s.page in services.LIVE:
                signatures,values = services.snapshot(p.lib,tuple(p.services.watch),s.page=="service")
                if signatures == p.services.watch:
                    return {"meters":values}
            return
        if s.page=="import" and action=="picker":
            self.upload()
            return
        if ((action == "updates" and s.page!="packages") or action in
                ("connect","connect-status","see-update","build-info","grant-task")):
            raise ValueError("Use the phone for pairing and launcher updates.")
        if s.page=="manage" and action in ("live","external"):
            p.preview()
            self.extra["watch"] = action=="live"
            return
        s.apply(action)

    def paint(self):
        s = self.session
        self.check()
        if s.page in ("exit","connect","updates"):
            s.page = "dashboard"
        try:
            view = render.render(s,s.prefs.theme=="dark",frame=True)
        except Exception as exc:
            s.projects.error = problem(exc)
            s.page = "unavailable"
            view = render.render(s,False,frame=True)
        return dict(view.metadata(),body=view.markup,styles=list(view.styles),tools=tools.menu(s),
                    system=s.prefs.theme=="system")

    def run(self, directory):
        db = None
        self.preview_url = None
        self.pool = ThreadPoolExecutor(max_workers=2,thread_name_prefix="connect-job")
        try:
            self.check()
            db = storage.open_store(directory)
            self.session = s = Session(db)
            s.browser = True
            s.full_control = self.full_control
            s.page = "dashboard"
            s.projects.window = self
            url = None
            while self.foreground:
                self.extra = {}
                try:
                    reply = self.dispatch(url) if url else None
                except Closed:
                    break
                except Exception as exc:
                    s.projects.error = problem(exc)
                    reply = None
                frame = self.paint() if reply is None else self.frame
                with self.cv:
                    self.check()
                    self.frame = frame
                    self.response = reply or self.extra
                    self.terminal = s.projects.terminals if s.page=="console" else None
                    self.working = False
                    while not self.event:
                        self.cv.wait(1)
                        self.check()
                    url,self.event = self.event,None
        except Closed:
            pass
        finally:
            self.close()
            try:
                if hasattr(self,"session"):
                    p = self.session.projects
                    p.terminals.shutdown()
                    if p.candidate:
                        try:
                            p.lib.discard(p.candidate)
                        except (OSError,ValueError):
                            pass
            finally:
                self.pool.shutdown(wait=False,cancel_futures=True)
                if db:
                    db.close()
                self.closed.set()
