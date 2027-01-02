"""Termux:GUI adapter. Project previews never share the launcher's event channel."""
from concurrent.futures import ThreadPoolExecutor, wait
import subprocess
import time
from urllib.parse import quote
import sqlite3
import json
import zipfile
import errno
import base64
import secrets
from select import select

from .render import asset, document, render
from .gui_boot import connect
from .preview import snapshot
from . import services, progress, screens, work_help

READY = """(() => {
  const label = document.getElementById('js');
  if (label) label.textContent = 'JavaScript is active. Swipe between filters or palettes.';
})()"""


def problem(error):
    if isinstance(error, zipfile.BadZipFile):
        return "This ZIP is damaged or incomplete. Copy it again or choose another archive."
    if isinstance(error, json.JSONDecodeError):
        return f"Invalid JSON at line {error.lineno}. Check the project manifest or export settings."
    if isinstance(error, subprocess.TimeoutExpired):
        return "The command timed out. Check Termux and your connection before retrying."
    if isinstance(error, subprocess.CalledProcessError):
        return f"Termux returned exit code {error.returncode}. Check the command and add-on permissions."
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return "Storage is full. Free space in Termux and try again."
    if isinstance(error, sqlite3.OperationalError) and "locked" in str(error).lower():
        return "The workspace is busy. Close other launcher sessions and retry."
    return str(error)[:700] or "Could not complete this operation."


class Window:
    def __init__(self, tg, conn, session):
        self.tg, self.conn, self.session = tg, conn, session
        self.pending = None
        self.poll = None
        self.foreground = True
        self.stopped = False
        self.last_pulse = None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.help_pool = ThreadPoolExecutor(max_workers=1)
        self.previous_help = None
        session.projects.window = self
        self.activity = tg.Activity(conn, intercept=True)
        self.activity.setinputmode("resize")
        self.system_dark = self.activity.getconfiguration().get("dark_mode", False)
        self.root = tg.LinearLayout(self.activity)
        self.view = tg.WebView(self.activity, self.root)
        self.view.setdimensions(self.view.MATCH_PARENT, 0)
        self.view.setlinearlayoutparams(1)
        self.view.allownavigation(False)
        self.view.allowcontenturi(False)
        # This can block on a native prompt. The binding discards the result.
        # Only the packaged launcher document uses this WebView.
        if session.javascript:
            self.view.allowjavascript(True)
        self.last_style = None
        self.display = screens.Display()
        self.paint()

    def paint(self):
        if self.pending and (self.busy_shown or time.monotonic() < self.busy_due):
            return
        if self.pending and self.work_hint and self.display.ready and self.foreground:
            # Stay in context for short jobs. Escalate once for longer waits.
            self.work_hint = False
            self.busy_due = self.status.start + .95
            hint = (self.display.frame.token,self.session.projects.message,self.status.snapshot()[0])
            self.view.evaluatejs("window.selrotiWait?.(..."+json.dumps(hint)+")")
            return
        if self.pending:
            self.busy_shown = True
        s = self.session
        dark = self.system_dark if s.prefs.theme == "system" else s.prefs.theme == "dark"
        if dark != self.last_style:
            base, ink, accent, tint = ((0xFF211D1C, 0xFFCFBFB3, 0xFFFFAF8B, 0xFF4A3028)
                                       if dark else (0xFFFDF9F1, 0xFF6E6259, 0xFFA33221, 0xFFF7E2CF))
            self.colours = base, ink, accent, tint
            self.activity.settheme(0xFF211D1C, accent, base, ink, accent)
            self.last_style = dark
        try:
            frame = render(s, dark, frame=True)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
            # Never expose partially registered actions from a failed render.
            s.projects.error = problem(exc)
            s.page = "unavailable"
            self.last_style = None
            frame = render(s, dark, frame=True)
        if not s.javascript or frame.page=="console" or (frame.page=="studio" and not frame.key):
            self.display.reset()
        else:
            command = self.display.deliver(frame,asset)
            if command:
                self.view.evaluatejs(command)
                return
        self.full_document(frame)

    def full_document(self,frame):
        self.view.setdata(document(frame,self.session.javascript,True,self.display.positions.get(frame.key,0)))

    def check_display(self):
        display = self.display
        if display.deadline and time.monotonic() >= display.deadline:
            # Missing acknowledgement (e.g. Android restored an old document).
            # Resend the current frame only. Never replay the user's action.
            frame = display.frame
            display.reset()
            display.frame = frame
            self.full_document(frame)

    def submit(self, task, success):
        if getattr(self.session, "connect", None) and not self.session.connect.always:
            self.session.connect.stop()
        # Most navigation jobs finish before a loading page could be displayed.
        self.busy_due = time.monotonic() + .16
        self.busy_shown = False
        self.work_hint = bool(self.session.javascript and self.display.ready and self.display.frame
                              and self.display.frame.page not in ("busy","studio","console")
                              and self.foreground)
        self.status = self.session.projects.progress = progress.Status(self.session.projects.message)
        self.help = work_help.WorkHelp(self.session.projects.ai,self.help_pool)
        self.work_mounted = False
        self.last_progress = None
        self.next_progress = self.busy_due + .4
        self.live_progress = False
        self.pending = (self.pool.submit(self.status.run,task), success, self.session.page)
        self.session.page = "busy"

    def progress_tick(self):
        if self.help.poll():
            self.last_progress = None
            self.next_progress = 0
        now = time.monotonic()
        if not self.foreground or now<self.next_progress:
            return
        self.next_progress = now + (.4 if self.live_progress else 2)
        values = self.status.snapshot()
        terminal = self.status.terminal()
        review = self.status.approval.snapshot() if self.status.approval else None
        if (values,terminal,review) == self.last_progress and not (terminal and self.session.javascript and not self.work_mounted):
            return
        if self.session.javascript:
            # Only text and visibility change. The worker never supplies markup or URLs.
            extra = ""
            if self.status.approval:
                extra += """const box=document.getElementById('command-review'),review="""+json.dumps(review)+""";
                if(box){
                  box.hidden=!review;
                  const link=box.querySelector('a');
                  if(review && box.dataset.id!==review[0]){
                    box.dataset.id=review[0];
                    box.querySelector('pre').textContent=review[1];
                    box.querySelector('pre').scrollTop=0;
                    link.href="""+json.dumps(self.session.prefix+"approve-command-")+"""+review[0];
                  }else if(!review){link.removeAttribute('href');}
                }"""
            if terminal:
                if not self.work_mounted:
                    extra = asset("activity.js")+"\nmountActivity(pause,"+json.dumps(asset("activity.css"))+");"
                extra += "pause.updateActivity?.("+json.dumps([terminal,self.help.state()])+");"
            self.view.evaluatejs("""(()=>{const pause=document.getElementById('work-pause');
            if(!pause || pause.getAttribute('href')!=="""+json.dumps(self.session.prefix+"pause-job")+""")return;
            const v="""+json.dumps(values)+""";
            ['work-now','work-log','work-time','work-pause'].forEach((id,i)=>{
              const n=document.getElementById(id);n.textContent=v[i];n.hidden=!v[i]});
            console.log('selrotiux:progress');"""+extra+"})()")
        if not self.session.javascript or (not self.live_progress and self.last_progress is not None):
            # Basic mode and denied WebView JavaScript still get fresh status.
            self.busy_shown = False
            self.paint()
        self.last_progress = values,terminal,review

    def pulse(self):
        s = self.session
        if not self.foreground or self.poll or (s.page != "dashboard" and s.page not in services.LIVE):
            return
        ui = s.projects.launcher
        if s.page == "dashboard" and not ui.dashboard_keys and not s.projects.automation.watch:
            return
        now = time.monotonic()
        if self.last_pulse and self.last_pulse[0] == s.prefix and now - self.last_pulse[1] < 1:
            return
        self.last_pulse = (s.prefix, now)
        if s.page in services.LIVE:
            self.poll = (s.prefix, self.pool.submit(services.snapshot, s.projects.lib,
                         tuple(s.projects.services.watch), s.page == "service"))
        else:
            pins = tuple(s.projects.automation.watch)
            keys = tuple(ui.dashboard_keys)
            def sample():
                result = ui.monitor.sample(keys)
                if pins:
                    states, readings = services.snapshot(s.projects.lib,pins,True)
                    result["pins"] = states
                    for i,key in enumerate(pins):
                        result["values"][f"personal{i}"] = (states[key][1],readings[key],None)
                return result
            self.poll = (s.prefix, self.pool.submit(sample))

    def deliver(self):
        prefix, result = self.poll
        self.poll = None
        if not self.foreground or self.session.prefix != prefix or self.pending:
            return
        try:
            data = result.result()
        except (OSError, sqlite3.Error, ValueError):
            self.conn.toast("Could not refresh readings.", True)
            return
        if self.session.page in services.LIVE:
            signatures, values = data
            if signatures != self.session.projects.services.watch:
                self.paint()
            else:
                self.view.evaluatejs("window.updateServices?.(" + json.dumps(values, allow_nan=False) + ")")
        elif self.session.page == "dashboard":
            if data.pop("pins", {}) != self.session.projects.automation.watch:
                self.paint()
                return
            self.view.evaluatejs("window.updateDashboard?.(" + json.dumps(data, allow_nan=False) + ")")

    def complete(self):
        future, success, previous = self.pending
        if not self.busy_shown and not self.work_hint and self.display.ready:
            self.view.evaluatejs("window.selrotiDone?.()")
        if self.help.future:
            self.previous_help = self.help
        self.help = None
        self.last_progress = self.session.projects.progress = self.status = None
        self.pending = None
        self.session.page = previous
        try:
            success(future.result())
        except Exception as exc:
            self.session.projects.error = problem(exc)
            if previous == "review" and self.session.projects.candidate:
                self.session.page = "versions" if self.session.projects.candidate.replaces else "import"
                self.session.projects.candidate = None
        if not getattr(self.session,"restart",False):
            self.paint()

    def input_sheet(self,title,fields,initial,targets):
        # Only the current trusted launcher can answer this single request.
        route = self.session.prefix+"input-"+secrets.token_hex(12)+"-"
        values = initial if isinstance(initial,dict) else {"content":initial}
        options = [self.display.frame.token,route,title,fields,values,targets]
        self.view.evaluatejs("window.inputSheet(..."+json.dumps(options)+")")
        encoded = ""
        for event in self.conn.events():
            kind,data = event.type,event.value
            if str(data.get("aid",self.activity.aid))!=str(self.activity.aid):
                continue
            if kind in ("pause","stop") and getattr(self.session, "connect", None):
                self.session.connect.suspend()
            if kind in ("pause","stop","resume"):
                self.foreground = kind=="resume"
                continue
            if kind in (self.tg.Event.destroy,self.tg.Event.webviewDestroyed,self.tg.Event.webviewError):
                raise RuntimeError("Input closed by Android.")
            if kind == self.tg.Event.back:
                self.view.evaluatejs("window.cancelSheet?.()")
                return None
            if kind!=self.tg.Event.webviewNavigation:
                continue
            url = data.get("url")
            if not isinstance(url,str) or not url.startswith(route):
                continue
            payload = url[len(route):]
            if payload=="cancel" or not self.foreground:
                return None
            try:
                offset,last,chunk = payload.split("-",2)
                if (offset!=str(len(encoded)) or last not in ("0","1") or not 0<len(chunk)<=1400
                        or len(encoded)+len(chunk)>280000):
                    raise ValueError()
                encoded += chunk
                if last=="0":
                    self.view.evaluatejs("window.sheetAck?.()")
                    continue
                result = json.loads(base64.b64decode(encoded,altchars=b"-_",validate=True).decode())
                expected = {key for key,_ in fields}
                if targets:
                    expected.add("distro")
                if (not isinstance(result,dict) or set(result)!=expected or
                        any(not isinstance(v,str) or "\x00" in v for v in result.values())
                        or result.get("distro","") not in ("",*targets)):
                    raise ValueError()
                return {k:v if k=="content" else v.strip() for k,v in result.items()}
            except (ValueError,TypeError,RecursionError):
                raise ValueError("Input could not be read. Try again.") from None

    def prompt(self, title, fields, initial="", *, targets=()):
        if (not any(key=="ai-secret" for key,_ in fields) and self.display.ready
                and self.display.sheets and self.session.javascript):
            return self.input_sheet(title,fields,initial,tuple(targets))
        tg = self.tg
        dialog = tg.Activity(self.conn, dialog=True)
        if any(name=="ai-secret" for name,_ in fields):
            dialog.setsecure(True)
        layout = tg.LinearLayout(dialog)
        tg.TextView(dialog, title, layout).settextsize(20)
        inputs = {}
        destinations = {}
        selected = ""
        if targets:
            tg.TextView(dialog, "Install in", layout)
            scroll = tg.HorizontalScrollView(dialog, layout)
            scroll.setwidth(280)
            row = tg.LinearLayout(dialog, scroll, vertical=False)
            for name in ["",*targets]:
                button = tg.Button(dialog, name or "✓ Termux", row)
                destinations[button.id] = (name,button)
        for key, label in fields:
            tg.TextView(dialog, label, layout)
            input_type = {"port": "number", "name": "text", "ai-secret":"textPassword"}.get(key, "textEmailAddress")
            if key == "content":
                inputs[key] = tg.EditText(dialog, initial, layout, singleline=False, inputtype="textMultiLine")
                inputs[key].setheight(190)
            else:
                value = initial.get(key,"") if isinstance(initial,dict) else ""
                inputs[key] = tg.EditText(dialog, value, layout, singleline=key!="ai-secret", inputtype=input_type)
                if key=="ai-secret":
                    # Some Termux:GUI versions ignore the password transformation.
                    inputs[key].settextcolor(0x00000000)
                    inputs[key].setheight(58)
            inputs[key].setwidth(280)
        buttons = tg.LinearLayout(dialog, layout, vertical=False)
        cancel = tg.Button(dialog, "Cancel", buttons)
        submit = tg.Button(dialog, "Continue", buttons)
        for event in self.conn.events():
            if str(event.value.get("aid")) != str(dialog.aid):
                continue
            if event.type == tg.Event.destroy and event.value.get("finishing"):
                return None
            if event.type == tg.Event.click and event.value.get("id") in destinations:
                selected = destinations[event.value["id"]][0]
                for name,button in destinations.values():
                    button.settext(("✓ " if name == selected else "") + (name or "Termux"))
                continue
            if event.type == tg.Event.click and event.value.get("id") in (cancel.id, submit.id):
                values = None
                if event.value["id"] == submit.id:
                    values = {k: field.gettext() if k == "content" else field.gettext().strip()
                              for k, field in inputs.items()}
                    if destinations:
                        values["distro"] = selected
                if "ai-secret" in inputs:
                    inputs["ai-secret"].settext("")
                dialog.finish()
                return values

    def preview(self, url):
        tg = self.tg
        with connect(tg) as conn:
            activity = tg.Activity(conn)
            base, ink, accent, tint = self.colours
            activity.settheme(0xFF211D1C, accent, base, ink, accent)
            root = tg.LinearLayout(activity)
            caption = tg.TextView(activity, "", root)
            caption.setlinearlayoutparams(0)
            caption.setdimensions(caption.MATCH_PARENT, 44)
            caption.settextsize(14)
            caption.settextcolor(ink)
            caption.setgravity(1, 1)
            view = tg.WebView(activity, root)
            view.setdimensions(view.MATCH_PARENT, 0)
            view.setlinearlayoutparams(1)
            view.allownavigation(False)
            view.allowcontenturi(False)
            bar = tg.LinearLayout(activity, root, vertical=False)
            bar.setlinearlayoutparams(0)
            bar.setdimensions(bar.MATCH_PARENT, 58)
            buttons = {}
            for label in ("Close", "Refresh", "Watch", "Live web"):
                button = tg.Button(activity, label, bar)
                button.setdimensions(0, 58)
                button.setlinearlayoutparams(1)
                button.settextsize(12)
                button.settextcolor(accent if label == "Live web" else ink)
                button.setbackgroundcolor(tint if label == "Live web" else base)
                if label == "Watch":
                    watch = button
                buttons[button.id] = label
            projects = self.session.projects
            name = projects.lib.get(projects.current)["name"]
            short = name if len(name) <= 19 else name[:18] + "…"

            key = projects.current
            watching, active, due = False, True, 0
            pending = previous = None

            def load():
                if projects.lib.url(key) != url:
                    raise RuntimeError("Server changed. Reopen preview.")
                return snapshot(url)

            while True:
                if pending and pending.done():
                    try:
                        page = pending.result()
                        if previous != page:
                            view.setdata(quote(page, safe=""))
                            previous = page
                        mode = "Watching" if watching else "Snapshot"
                        caption.settext(f"{short}  ·  {mode}  {time.strftime('%H:%M:%S')}")
                    except (OSError, RuntimeError, ValueError, sqlite3.Error):
                        caption.settext("Check the server and try Refresh.")
                        watching = False
                        watch.settext("Watch")
                    pending = None
                    due = time.monotonic() + 2 if watching else None
                if active and not pending and due is not None and time.monotonic() >= due:
                    pending = self.pool.submit(load)
                if pending or (active and due is not None):
                    event = conn.checkevent()
                    if event is None:
                        time.sleep(.1)
                        continue
                else:
                    event = next(conn.events())
                if event.type in ("pause", "stop", "resume"):
                    active = event.type == "resume"
                    continue
                if event.type == tg.Event.destroy and event.value.get("finishing"):
                    break
                if event.type == tg.Event.webviewDestroyed:
                    activity.finish()
                    raise RuntimeError("Preview closed. Try Browser instead.")
                if event.type == tg.Event.click:
                    label = buttons.get(event.value.get("id"))
                    if label == "Close":
                        activity.finish()
                        break
                    if label == "Live web":
                        projects.preview(external=True, live=True)
                    if label == "Watch":
                        watching = not watching
                        watch.settext("Pause" if watching else "Watch")
                        due = 0 if watching else None
                        caption.settext(short + ("  ·  Watching" if watching else "  ·  Paused"))
                    if label == "Refresh":
                        previous, due = None, 0

    def handle(self, event):
        kind, data = event.type, event.value
        events = self.tg.Event
        s = self.session
        if kind == events.webviewConsoleMessage and self.display.event(data.get("msg")):
            return True
        if (kind in ("pause", "stop", events.destroy) and getattr(s, "connect", None)
                and str(data.get("aid",self.activity.aid)) == str(self.activity.aid)):
            if kind == events.destroy:
                s.connect.stop()
            else:
                s.connect.suspend()
        if kind == events.destroy:
            if str(data.get("aid", self.activity.aid)) != str(self.activity.aid):
                return True
            if self.pending and self.status.cancel:
                self.status.pause()
            return not data.get("finishing")
        restore = False
        if str(data.get("aid", self.activity.aid)) == str(self.activity.aid):
            if kind in ("pause", "stop"):
                self.foreground = False
                s.projects.ai.hold = None
                if self.pending and self.status.cancel:
                    self.status.pause()
                if kind == "stop":
                    self.stopped = True
            elif kind == "resume":
                self.foreground = True
                restore, self.stopped = self.stopped, False
        if self.pending:
            if kind == events.webviewConsoleMessage and data.get("msg")=="selrotiux:progress":
                self.live_progress = True
            if kind == events.webviewConsoleMessage and data.get("msg")=="selrotiux:activity:"+s.prefix:
                self.work_mounted = True
            if self.foreground and str(data.get("aid",self.activity.aid))==str(self.activity.aid):
                url = data.get("url")
                route = s.prefix+"work-"
                if kind==events.back and self.help.opened:
                    self.help.action("close",self.status.terminal(),"")
                    self.last_progress = None
                    self.next_progress = 0
                elif kind==events.back and self.status.cancel:
                    self.status.pause()
                    self.next_progress = 0
                elif (kind==events.webviewNavigation and self.status.approval and not self.help.opened
                      and isinstance(url,str) and url.startswith(s.prefix+"approve-command-")
                      and not self.status.cancel.is_set()):
                    if self.status.approval.approve(url.removeprefix(s.prefix+"approve-command-")):
                        self.next_progress = 0
                        self.view.evaluatejs("document.getElementById('command-review')?.setAttribute('hidden','')")
                elif (kind==events.webviewNavigation and isinstance(url,str) and url.startswith(route)
                      and self.work_mounted and len(url)<7000):
                    if self.previous_help and self.previous_help.future:
                        self.conn.toast("Waiting for your previous AI request.",True)
                    else:
                        self.help.action(url[len(route):],self.status.terminal(),self.status.snapshot()[2])
                    self.last_progress = None
                    self.next_progress = 0
            if kind == events.webviewNavigation and data.get("url")==s.prefix+"pause-job" and self.foreground:
                self.status.pause()
                self.next_progress = 0
            if restore:
                self.busy_shown = False
                self.work_mounted = False
                self.next_progress = 0
                self.last_progress = None
            return True
        if kind in (events.webviewDestroyed, events.webviewError):
            raise RuntimeError("WebView unavailable. Reopen selrotiUX and check Android System WebView.")
        if kind == getattr(events, "resume", None) and s.page == "import" and s.projects.picking:
            s.projects.picker_returned()
        elif restore:
            if s.page == "studio":
                return True
            # Android can restore an older data: document after a stopped activity.
            # Reissue the current Python state and discard its stale action links.
            self.paint()
            return True
        elif kind == events.back:
            if self.display.overlay:
                self.display.overlay = False
                self.view.evaluatejs("window.dismissOverlay?.()")
                return True
            if s.page in ("home","settings") and self.display.searching:
                self.display.searching = False
                self.view.evaluatejs("window.clearProjectSearch?.()")
                return True
            if s.page == "studio" and getattr(self,"editor_ready",None) == s.prefix:
                self.view.evaluatejs("window.closeEditor()")
                return True
            s.back()
            if s.page == "exit":
                self.activity.finish()
                return False
        elif kind == events.webviewNavigation:
            url = data.get("url")
            if s.page=="connect" and url==s.prefix+"grant-task":
                try:
                    s.connect.approve_terminal()
                except (OSError, ValueError) as exc:
                    s.projects.error = problem(exc)
                self.paint()
                return True
            if s.page=="ai-access" and url==s.prefix+"grant-task":
                try:
                    s.projects.ai.grant()
                except (ValueError,sqlite3.Error) as exc:
                    s.projects.error = problem(exc)
                self.paint()
                return True
            channel = s.prefix+"pty-"
            if s.page == "console" and isinstance(url,str) and url.startswith(channel):
                try:
                    s.projects.terminals.message(url[len(channel):])
                    self.view.evaluatejs("window.ptyAck?.()")
                except (ValueError,OSError):
                    self.view.evaluatejs("window.ptyAck?.(true)")
                return True
            if s.page == "studio" and isinstance(url,str) and url.startswith(s.prefix+"draft-"):
                try:
                    if s.projects.studio.receive(url[len(s.prefix)+6:]):
                        self.paint()
                    else:
                        self.view.evaluatejs("window.nextDraft()")
                except ValueError:
                    s.projects.studio.chunks.clear()
                    self.view.evaluatejs("window.draftError()")
                return True
            action = s.decode(data.get("url"))
            if not action:
                return True
            if action == "pulse":
                self.pulse()
                return True
            try:
                s.apply(action)
                if s.page == "exit":
                    self.activity.finish()
                    return False
            except (sqlite3.Error, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                if action not in s.projects.actions:
                    self.conn.toast("Could not save changes. Check free space and reopen selrotiUX.", True)
                    return True
                s.projects.error = problem(exc)
        elif kind == events.webviewConsoleMessage:
            if s.page=="connect" and self.display.frame:
                if data.get("msg")=="selrotiux:hold:"+self.display.frame.token:
                    s.connect.hold_event(True)
                elif data.get("msg")=="selrotiux:release:"+self.display.frame.token:
                    s.connect.hold_event(False)
            if s.page=="ai-access" and self.display.frame:
                if data.get("msg")=="selrotiux:hold:"+self.display.frame.token:
                    s.projects.ai.arm(self.display.frame.token)
                elif data.get("msg")=="selrotiux:release:"+self.display.frame.token:
                    s.projects.ai.hold = None
            if s.page == "studio" and data.get("msg") == "selrotiux:editing":
                self.editor_ready = s.prefix
            if s.page == "settings" and data.get("msg") == "selrotiux:ready":
                self.view.evaluatejs(READY)
            return True
        elif kind == events.config:
            if s.page == "studio":
                return True
            dark = self.activity.getconfiguration().get("dark_mode", False)
            if dark == self.system_dark or s.prefs.theme != "system":
                self.system_dark = dark
                return True
            self.system_dark = dark
        else:
            return True
        self.paint()
        return True


def wait_for_event(connection, timeout, fallback):
    """Wake on Android input instead of polling through quiet periods."""
    # Termux:GUI 0.1.6 exposes the same socket its checkevent() selects on.
    # Never read from it directly; other bindings retain the old polling path.
    channel = getattr(connection, "_event", None)
    if channel is not None:
        try:
            select([channel], [], [], max(0, timeout))
            return
        except (TypeError, ValueError, OSError):
            pass
    time.sleep(fallback)


def run(session, tg, connection):
    window = Window(tg, connection, session)
    from .updater import Manager, ROOT
    if (ROOT/".updates/state.json").exists() and not getattr(session,"safe_mode",False):
        updater = Manager(report=lambda _:None)
        updater.ready()
        updater.background()
        # An in-app update changes the active slot without running the installer.
        from . import shortcuts
        if any(path.is_file() for path in shortcuts.paths(updater.home, "dashboard")):
            shortcuts.install_icon(updater.home)
    events = connection.events()
    try:
        while True:
            if window.previous_help and window.previous_help.poll():
                window.previous_help = None
            deadline = window.display.deadline if window.foreground else None
            connect = getattr(session, "connect", None)
            active = connect and (connect.server or (connect.watching and session.page == "connect" and window.foreground))
            if active and connect.tick() and not window.pending and window.foreground:
                window.paint()
            if active or window.pending or window.previous_help or window.poll or deadline or (session.page=="console" and window.foreground):
                if deadline:
                    window.check_display()
                if session.page=="console" and window.foreground:
                    session.projects.terminals.update(window.view)
                if window.poll and window.poll[1].done():
                    window.deliver()
                    continue
                if window.pending and window.pending[0].done():
                    if not window.help.opened:
                        window.complete()
                        if getattr(session,"restart",False):
                            window.activity.finish()
                            break
                        continue
                    if window.status.finished is None:
                        window.status.finish()
                        window.next_progress = 0
                if window.pending and window.foreground and not window.busy_shown and time.monotonic() >= window.busy_due:
                    window.paint()
                elif window.pending and window.busy_shown:
                    window.progress_tick()
                event = connection.checkevent()
                if event is None:
                    if not window.foreground:
                        wait_for_event(connection, .5, .25)
                    elif window.pending and not window.pending[0].done():
                        # Wake on completion instead of sleeping through a finished job.
                        wait([window.pending[0]], timeout=.04)
                    elif window.display.deadline and not (window.pending or window.poll or window.previous_help):
                        wait_for_event(connection, window.display.deadline-time.monotonic(), .012)
                    else:
                        interval = .035 if session.page=="console" else (.25 if active and not (window.pending or window.poll or window.previous_help) else .08)
                        wait_for_event(connection, interval, interval)
                    continue
            else:
                event = next(events)
            if not window.handle(event):
                break
    finally:
        if window.pending and window.status.cancel:
            window.status.pause()
        if getattr(session, "connect", None):
            session.connect.stop()
        window.pool.shutdown(wait=True)
        window.help_pool.shutdown(wait=True)
        for helper in (window.previous_help,getattr(window,"help",None)):
            if helper:
                helper.poll()
        session.projects.terminals.shutdown()
