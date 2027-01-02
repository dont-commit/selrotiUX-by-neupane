"""Phone-only controls. A browser cannot dispatch these callbacks."""
from functools import partial
from html import escape
from pathlib import Path
import time
import os

from .connect.workspace import Workspace, active, safe, Problem

from .connect import identity, platform, background, trust, core


class Connect:
    def __init__(self, session):
        self.picker = self.review = None
        self.s = session
        self.p = session.projects
        self.root = Path.home() / ".local/state/selrotiux-connect"
        self.server = self.info = self.last = None
        self.watching = False
        self.next_check = 0
        self.manage = False
        self.ai_screen = None
        self.resetting = False
        self.note = ""
        self.pending_visit = None
        self.origin = "settings"

    @property
    def always(self):
        return bool(self.server and self.server.visit and not self.server.done.is_set())

    def suspend(self):
        self.pending_visit = None
        self.hold_event(False)
        if not self.always:
            self.stop()

    def review_visit(self, key, host):
        from .connect.always import Visit
        if self.server or background.running(self.root):
            raise ValueError("Stop the current sharing session first.")
        visit = Visit(self.root,key,host,self.p.lib.base.parent)
        visit.check_level()
        self.note = ""
        self.pending_visit = visit

    def enable_visit(self):
        visit, self.pending_visit = self.pending_visit, None
        if not visit or self.server or not self.p.window.foreground or not self.s.javascript:
            raise ValueError("Review Always Connected again.")
        network = platform.current()
        self.info = identity.inspect(self.root)
        from .connect.server import Server
        valid = {self.info.name + ":8742"} if self.info.name else set()
        if self.info.ip == network.ip:
            valid.add(network.ip + ":8742")
        if visit.host not in valid:
            raise ValueError("The saved address changed. Pair again on this Wi-Fi.")
        try:
            visit.start(self.s.prefix)
            self.server = Server(network,self.root,self.p.lib,self.info,"trusted",visit=visit)
        except Exception:
            visit.close()
            raise
        self.note = ""
        self.manage = False

    def open(self):
        self.origin = "dashboard" if self.s.page=="dashboard" else "settings"
        self.pending_visit = None
        self.p.show("connect")
        self.manage = False
        self.resetting = False
        if self.root.exists() and not self.server:
            self.p.job("Checking the local certificate", partial(identity.inspect, self.root), self.ready)

    def ready(self, info):
        self.info = info
        self.note = "" if background.running(self.root) or trust.Registry(self.root).devices() else (
            "Verify the fingerprint on your computer before trusting this certificate.")

    def prepare(self):
        def create():
            network = platform.current()
            identity.issue(self.root, network.ip)
            return identity.inspect(self.root)
        self.p.job("Creating a private Wi-Fi certificate", create, self.ready)

    def export(self):
        from hashlib import sha256
        public = (self.root / "trust.cer").read_bytes()
        if sha256(public).hexdigest() != self.info.digest:
            raise ValueError("Certificate changed. Reset trust.")
        name = f"selrotiUX-{self.info.digest[:12]}.cer"
        dest = Path("/storage/emulated/0/Download") / name
        if dest.exists():
            self.note = f"Already exported. Verify {name} before installing it."
            return
        with dest.open("xb") as output:
            output.write(public)
        self.note = f"Saved {name} in Downloads. Copy it by USB and verify the SHA-256 below."

    def start(self, mode="pair"):
        from .connect.server import Server
        if self.server or not self.p.window.foreground:
            return
        network = platform.current()
        if background.running(self.root):
            raise ValueError("Stop background sharing first.")
        self.info = identity.inspect(self.root)
        if network.ip != self.info.ip and not self.info.name:
            raise ValueError("Wi-Fi address changed. Remove the old Windows trust and reset here.")
        try:
            self.server = Server(network, self.root, self.p.lib, self.info, mode)
        except OSError as exc:
            raise ValueError("Cannot start HTTPS. Check the certificate and whether port 8742 is free.") from exc
        self.note = ""

    def stop(self):
        self.pending_visit = None
        if self.server:
            self.server.stop()
            self.reload_preferences()
            self.note = self.server.reason
            self.server = None
            self.last = self.picker = self.review = None

    def reload_preferences(self):
        from . import storage
        import sqlite3
        try:
            self.s.prefs = storage.read(self.s.db)
        except (ValueError,sqlite3.Error):
            self.p.error = "Reopen the app to refresh settings."

    def tick(self):
        server = self.server
        if not server:
            if self.watching and time.monotonic() >= self.next_check:
                self.next_check = time.monotonic()+1
                if not background.running(self.root):
                    self.watching = False
                    self.note = "Background sharing stopped."
                    return True
            return False
        with server.lock:
            if server.done.is_set() or (not server.visit and platform.uptime() - server.pulse > 2):
                self.stop()
                return True
            server.pulse = platform.uptime()
            share = server.pair.workspace
            if share:
                share.expire()
            remote = server.pair.remote
            if remote and not server.visit and self.s.page != "connect" and remote.phase == "live":
                server.pair.end_terminal()
                remote = None
            desktop = server.pair.desktop
            if desktop and not server.visit and self.s.page != "connect":
                server.pair.end_desktop()
                desktop = None
            state = (server.pair.state, desktop.phase if desktop else None, remote.phase if remote else None, share.key if share else None,
                     share.pending.key if share and share.pending else None, share.editing if share else False)
            if desktop and desktop.phase=="live" and self.s.page=="connect":
                progress = desktop.phone_state()
                request = progress.get("request", {})
                command = progress.get("command")
                state += (request.get("id"), progress.get("job"), command[0] if command else None,
                          progress.get("pause"), None if command else progress.get("elapsed"))
            if server.visit and self.s.page=="connect":
                state += (int((server.visit.until-platform.uptime())/60),)
            if self.last != state:
                if self.last and self.last[1] == "live" and not desktop:
                    self.reload_preferences()
                self.last = state
                return self.s.page in ("connect","dashboard","settings") or not server.visit
        return False

    def guarded(self, action, *args):
        srv = self.server
        if not srv or not self.p.window.foreground:
            raise Problem("Start a new connection.")
        with srv.lock:
            srv.check()
            if srv.pair.expired() or srv.pair.state != "viewer":
                raise Problem("Pair again first.")
            srv.pair.check_grant()
            action(*args)

    def choose(self, folder):
        self.picker = folder

    def share_folder(self, folder, expected):
        if not core.allows(self.server.pair,"workspace"):
            raise Problem("This browser can only view statistics.")
        if self.server.pair.remote or self.server.pair.desktop:
            raise Problem("End the terminal request first.")
        space = Workspace(self.p.files.access, folder, partial(active, self.p, folder))
        if not os.path.samestat(space.identity, expected):
            raise Problem("This folder has changed. Choose it again.")
        if self.server.pair.key:
            self.server.registry.record(self.server.pair.key, "Folder shared")
        self.server.pair.workspace = space
        self.picker = None

    def hold_event(self, start):
        if self.pending_visit:
            window = self.p.window
            if start and window.foreground and window.display.ready and self.s.javascript:
                self.pending_visit.arm(self.s.prefix)
            else:
                self.pending_visit.hold = None
            return
        srv = self.server
        if srv:
            with srv.lock:
                remote = srv.pair.desktop or srv.pair.remote
                if srv.pair.state == "pending" and srv.pair.key:
                    remote = srv.pair
                window = self.p.window
                if remote:
                    if start and window.foreground and window.display.ready and self.s.javascript:
                        remote.arm(self.s.prefix)
                    else:
                        remote.hold = None

    def approve_terminal(self):
        if self.pending_visit and self.s.page=="connect":
            return self.enable_visit()
        srv = self.server
        if srv and self.s.page == "connect" and self.s.javascript:
            with srv.lock:
                remote = srv.pair.remote
                if srv.pair.state == "pending" and srv.pair.key and self.p.window.foreground:
                    srv.check()
                    srv.pair.approve(srv.pair.match, self.s.prefix)
                elif srv.pair.desktop and srv.pair.desktop.phase == "waiting":
                    from .connect.core import allows
                    if not allows(srv.pair,"desktop"):
                        raise ValueError("Full access is required.")
                    self.guarded(srv.pair.desktop.approve, self.s.prefix, self.p.lib.base.parent, srv.pair.desktop.allow_browser_ai)
                    self.log_approval(srv, "Full app approved")
                elif srv.pair.desktop and self.ai_screen:
                    prefix,app,request,level = self.ai_screen
                    if prefix!=self.s.prefix or app is not srv.pair.desktop or not core.allows(srv.pair,"desktop"):
                        raise ValueError("Review the current request.")
                    self.guarded(app.decide_ai, request, prefix)
                    self.log_approval(srv, "AI task approved · "+level)
                elif remote and remote.phase == "waiting":
                    self.guarded(remote.approve, self.s.prefix)
                    self.log_approval(srv, "Terminal approved")

    @staticmethod
    def log_approval(srv, action):
        if srv.pair.key:
            try:
                srv.registry.record(srv.pair.key, action)
            except ValueError:
                srv.stop("Could not record approval. Sharing stopped.")
                raise

    def terminal_controls(self, srv):
        a = srv.pair
        b = self.p.button
        remote = a.remote
        if remote.phase == "ticket":
            return "<p>Waiting for the secure browser connection…</p>"
        if remote.phase == "live":
            if self.always:
                return "<h2>Terminal active</h2>" + b("stop-terminal","Stop terminal",partial(self.guarded,a.end_terminal),"secondary")
            return ("<h2>Terminal active</h2><p>Full Termux access for up to 15 minutes. "
                    "Leaving this screen closes the terminal. Detached processes may survive.</p>"
                    + b("stop-terminal","Stop terminal",partial(self.guarded,a.end_terminal),"primary"))
        return ("<h2>Allow full Termux access?</h2>"
                "<p>This browser could read credentials, delete files, install software or change the app. "
                "File locks do not apply. Changes and detached processes may persist.</p>"
                "<p>One new shell · 15 minutes maximum. Keep this screen open.</p>"
                + b("cancel-access","Deny terminal",partial(self.guarded,a.end_terminal),"secondary")
                + '<button id="grant-access" data-seconds="5" type="button" hidden>'
                  '<span>Hold 5 seconds · Allow terminal</span></button>'
                  '<small id="grant-hint">Requires JavaScript on this phone.</small>')

    def task_controls(self, app):
        state = app.phone_state()
        b = self.p.button
        self.ai_screen = None
        if "request" in state:
            info = state["request"]
            self.ai_screen = self.s.prefix,app,info["id"],info["level"]
            seconds = info["seconds"]
            warning = ("Review each command here. Up to eight commands, five minutes each."
                       if info["level"]=="limited" else
                       "No further approval. No command limit or monthly spending cap. Charges can continue until stopped.")
            return (f'<h2>Allow {info["level"]} AI access?</h2>'
                    f'<strong>{escape(info["provider"])} · {escape(info["model"])}</strong>'
                    f'<small>{escape(info["endpoint"])}</small><pre dir="auto">{escape(info["task"])}</pre>'
                    f'<p>{warning} Commands can read, upload or delete files. The provider receives the task and recent output.</p>'
                    + b("cancel-access","Deny task",partial(self.guarded,app.decide_ai,info["id"]),"secondary")
                    + f'<button id="grant-access" data-seconds="{seconds}" type="button" hidden>'
                      f'<span>Hold {seconds} seconds · Allow once</span></button>'
                      '<small id="grant-hint">Requires JavaScript on this phone.</small>')
        if not state:
            if self.always:
                return "<h2>Full control active</h2><p>Locking your phone keeps this workspace open. Stop sharing to end access.</p>"
            return ("<h2>Full app active</h2><p>Up to 30 minutes. Keep this screen open. "
                    "Leaving ends browser control. Saved changes and background processes may remain.</p>")
        html = (f'<h2>{escape(state["label"])}</h2><p>{escape(state["now"])}</p>'
                f'<small>{escape(state["elapsed"])}</small>')
        if state["command"]:
            nonce, command = state["command"]
            html += ('<h2>Run this command?</h2><pre dir="ltr">'+escape(command)+'</pre>'
                     '<p>Runs in Termux Home. Files can change. Output goes to your provider.</p>'
                     + b("phone-command", "Approve once", partial(self.guarded,app.phone_action,state["job"],nonce),"primary"))
        if state["pause"]:
            html += b("phone-stop",escape(state["pause"]),partial(self.guarded,app.phone_action,state["job"]),"secondary")
        return html

    def controls(self, srv):
        if srv.pair.desktop:
            self.picker = None
            app = srv.pair.desktop
            b = self.p.button
            if app.phase == "live":
                return (self.task_controls(app)
                        + b("end-app","End full app",partial(self.guarded,srv.pair.end_desktop),"secondary"))
            choice = b("ai-control", "Require AI approval on phone" if app.allow_browser_ai else "Allow AI control in browser",
                       partial(setattr,app,"allow_browser_ai",not app.allow_browser_ai),"secondary")
            return (f"<h2>Allow full app access?</h2><h1>{app.match}</h1>"
                    "<p>Check this number in the browser. For 30 minutes this computer can read secrets, "
                    "change files, run commands, install packages and schedule tasks. Changes can persist. "
                    "There is no separate phone review for each action.</p>"
                    + ("<p>Full control includes unrestricted AI commands and provider charges without phone prompts.</p>"
                       if app.allow_browser_ai else "<p>Elevated AI tasks need approval here.</p>") + choice
                    + b("cancel-access","Deny full app",partial(self.guarded,srv.pair.end_desktop),"secondary")
                    + '<button id="grant-access" data-seconds="5" type="button" hidden>'
                      '<span>Hold 5 seconds · Allow full app</span></button>'
                      '<small id="grant-hint">Requires JavaScript on this phone.</small>')
        if not core.allows(srv.pair,"workspace"):
            return "<p>Statistics only. Stop sharing to change permissions.</p>"
        if srv.pair.remote:
            self.picker = None
            return self.terminal_controls(srv)
        space = srv.pair.workspace
        access = self.p.files.access
        def button(key, label, fn, *args, primary=False):
            return self.p.button("share-" + key, label, partial(self.guarded, fn, *args),
                                 "primary" if primary else "secondary")
        if self.picker:
            path = self.picker
            html = "<h2>Choose one folder</h2><p>~/" + escape(str(path.relative_to(access.home))) + "</p>"
            with access.directory(path) as fd, os.scandir(fd) as entries:
                info = os.fstat(fd)
                names = []
                for index, entry in enumerate(entries):
                    if index >= 4096:
                        break
                    if entry.is_dir(follow_symlinks=False) and safe(entry.name, True):
                        names.append(entry.name)
            if path != access.home:
                html += "<p>Visible source and text files in all subfolders may contain secrets. Share only a trusted project.</p>"
                html += button("folder","Share this folder read only",self.share_folder,path,info,primary=True)
                html += button("up","Parent folder",self.choose,path.parent)
            html += button("cancel","Cancel",self.choose,None)
            for i, name in enumerate(sorted(names, key=str.casefold)[:100]):
                html += button(str(i), "▸ " + escape(name), self.choose, path / name)
            if len(names)>100:
                html += "<small>Showing the first 100 folders.</small>"
            return html
        if not space:
            return button("choose","Choose folder",self.choose,access.home,primary=True)
        label = escape(str(space.root.relative_to(access.home)))
        html = f"<h2>~/{label}</h2>"
        req = space.pending
        if req:
            html += f"<p>Change requested for <b>{escape(req.name)}</b></p>"
            if self.review != req.key:
                html += button("review","Review changes",setattr,self,"review",req.key,primary=True)
            else:
                line, diff = req.preview
                html += f"<small>From line {line} · − removed · + added · escapes shown</small>"
                html += '<pre style="white-space:pre-wrap;overflow-wrap:anywhere;text-align:left">'
                for marker, content in diff:
                    tone = "#ffdfd6" if marker == "- " else "#bcf4df"
                    html += f'<span style="background:{tone};color:#28201c">{marker}{escape(content)}</span>\n'
                html += "</pre><p>Saving may trigger external file watchers.</p>"
                html += button("approve","Save this change",space.decide,req.key,True,primary=True)
            html += button("decline","Decline",space.decide,req.key,False)
        else:
            if space.result:
                message = {"saved":"Saved on this phone.", "declined":"Change declined.",
                           "conflict":"File or permission changed. Reopen it.", "expired":"Review expired.",
                           "undone":"Last save undone."}.get(space.result["status"], "")
                html += "<p>" + message + "</p>"
            if space.undo:
                html += button("undo","Undo last save · "+escape(space.undo[0]),space.restore)
            if space.editing:
                html += "<p>Each save needs your approval. Undo is available until the next save or unshare.</p>"
                html += button("lock","Return to read only",setattr,space,"editing",False)
            elif access.level:
                html += "<p>Code may run automatically when files change. Stop watchers first. Review each change here.</p>"
                html += button("edit","Allow edit requests",space.unlock,primary=True)
            else:
                html += "<p>Read only. To edit, enable Normal files in Files → shield, then allow requests here.</p>"
        return html + button("revoke","Stop sharing folder",setattr,srv.pair,"workspace",None)

    def reset(self):
        self.stop()
        if not self.resetting:
            self.resetting = True
            return
        background.stop(self.root)
        for name in ("server.key", "trust.cer", *identity.LEAVES, *trust.FILES):
            (self.root / name).unlink(missing_ok=True)
        self.root.rmdir()
        self.info = None
        self.resetting = False
        self.note = "Trust reset. Remove the previous root from Windows too."

    def standby(self):
        self.p.job("Starting trusted background viewing", partial(background.start,self.root,self.p.lib.base),
                   partial(setattr,self,"note"))

    def end_standby(self):
        background.stop(self.root)
        self.note = "Background sharing stopped."

    def change(self, key, level=None):
        self.stop()
        background.stop(self.root)
        trust.Registry(self.root).change(key,level)
        self.note = ("Access changed to " + level + "." if level else "Browser revoked.") + " Sharing stopped."

    def devices(self):
        b = self.p.button
        store = trust.Registry(self.root)
        html = b("devices-back","Back to connection",partial(setattr,self,"manage",False),"secondary")
        html += ("<h2>Trusted browsers</h2><p>Viewer shares statistics. Workspace also allows folder sharing. "
                 "Full can request a shell or the entire app. A full app grant allows file changes and commands without further phone approval. "
                 "Changing access ends sharing.</p>")
        for i,(key,host,level) in enumerate(store.devices()):
            html += f"<section><strong>{trust.key_id(key)} · {escape(level)}</strong><p>{escape(host)}</p>"
            if level=="Full" and not self.watching:
                html += b(f"always-{i}", "Always Connected",partial(self.review_visit,key,host),"primary")
            for option in trust.LEVELS:
                if option != level:
                    html += b(f"level-{i}-{option}", "Change to "+option,partial(self.change,key,option),"secondary")
            html += b(f"forget-{i}", "Revoke browser",partial(self.change,key),"primary") + "</section>"
        html += "<h2>Recent activity</h2>"
        for stamp,device,event in store.history():
            date = time.strftime("%d %b · %H:%M",time.localtime(stamp))
            html += f"<p>{date} · {escape(event)}<br><small>{escape(device)}</small></p>"
        return html

    def page(self):
        b = self.p.button
        html = "<h1>Local Connect</h1>"
        if self.note:
            html += "<p role=status>" + escape(self.note) + "</p>"
        if self.pending_visit:
            grant = self.pending_visit
            return (html + '<section class="lc-risk"><strong>Always Connected · 8 hours</strong>'
                    + f'<p>{trust.key_id(grant.key)}<br>{escape(grant.host)}</p>'
                    + '<p>Anyone using this browser profile can read and change files, run terminals, schedule jobs and use unrestricted AI without phone approval, even while locked. Data can leave your phone and provider charges can grow.</p></section>'
                    + '<p>Use a private computer. Stop sharing from the notification. Leaving Wi-Fi or closing the app ends access.</p>'
                    + b("cancel-access","Cancel",partial(setattr,self,"pending_visit",None),"secondary")
                    + '<button id="grant-access" data-seconds="5" type="button" hidden><span>Hold 5 seconds · Enable full control</span></button>'
                      '<small id="grant-hint">Enable JavaScript on your phone to continue.</small>')
        if self.server:
            srv = self.server
            with srv.lock:
                a = srv.pair
                mode = "Edit requests" if a.workspace and a.workspace.editing else "Read only"
                if a.remote:
                    mode = "Full terminal access" if a.remote.phase == "live" else "Terminal request"
                if a.desktop:
                    mode = "Full app" if a.desktop.phase == "live" else "Full app request"
                url = a.host or (f"{srv.alias}:8742" if srv.alias else srv.host)
                if srv.visit:
                    url = srv.visit.host
                    mins = max(0,int((srv.visit.until-platform.uptime()+59)//60))
                    html += (f'<section class="lc-live"><small>Always Connected · {mins//60}h {mins%60}m left</small>'
                             f'<strong>https://{escape(url)}</strong><p>Full control while locked · {trust.key_id(srv.visit.key)}</p>')
                else:
                    html += f'<section class="lc-live"><strong>https://{escape(url)}</strong><p>{mode} · Keep this app open</p>'
                if not srv.visit and a.state == "waiting" and srv.alias and srv.host in srv.hosts:
                    html += f"<small>IP fallback · https://{srv.host}</small>"
                if a.state=="waiting" and srv.visit:
                    html += "<h2>Waiting for your browser</h2><p>Open the address above in the selected browser profile.</p>"
                elif a.state == "waiting" and a.mode == "trusted":
                    html += "<h2>Waiting for a trusted browser</h2><p>Open your saved address within 15 minutes.</p>"
                elif a.state == "waiting":
                    html += f"<p>Enter this code within two minutes</p><h1>{a.code[:4]} {a.code[4:]}</h1>"
                elif a.state == "pending":
                    html += (f"<p>Request from {a.peer}</p><h1>{a.match}</h1>"
                             "<p>Only approve if the number matches. Share battery, memory, storage and running project count.</p>")
                    if a.key:
                        html += (f"<p>Trust {trust.key_id(a.key)} until revoked? Anyone using this profile can "
                                 "reconnect while sharing is on.</p>"
                                 + b("cancel-access","Deny and stop",self.stop,"secondary")
                                 + '<button id="grant-access" data-seconds="5" type="button" hidden>'
                                   '<span>Hold 5 seconds · Trust viewer</span></button>'
                                   '<small id="grant-hint">Requires JavaScript on this phone.</small>')
                    else:
                        html += b("connect-approve", "Allow viewer", partial(a.approve, a.match), "primary")
                        html += ("<p>Optional for this visit. A folder still needs to be selected here. "
                                 "Starting a shell requires a separate five-second hold.</p>")
                        html += b("connect-folder-once", "Allow folder sharing", partial(a.approve, a.match, level="Workspace"), "secondary")
                        html += b("connect-shell-once", "Allow folder and terminal requests", partial(a.approve, a.match, level="Full"), "secondary")
                        html += b("connect-deny", "Deny and stop", self.stop, "secondary")
                elif a.state in ("approved", "viewer"):
                    if a.key and not srv.visit:
                        html += f"<strong>{trust.key_id(a.key)} · {a.level}</strong>"
                    elif not a.key:
                        ceiling = {"Viewer":"Statistics only","Workspace":"Folder sharing","Full":"Folder and terminal requests"}
                        html += f"<strong>This visit · {ceiling[a.level]}</strong>"
                    if a.remote or a.desktop:
                        html += f"<h2>Computer · {a.peer}</h2>"
                    elif srv.visit:
                        html += "<h2>Browser connected</h2>"
                    else:
                        html += f"<h2>Viewer · {a.peer}</h2><p>Ends after 15 minutes idle or two hours.</p>"
                html += "</section>"
                if srv.visit:
                    html += b("connect-stop","Stop sharing",self.stop,"primary")
                if a.state == "viewer":
                    html += self.controls(srv)
            if not srv.visit:
                html += b("connect-stop", "Stop sharing", self.stop, "primary")
            if a.key and a.state == "viewer":
                html += b("forget-current","Revoke this browser",partial(self.change,a.key),"secondary")
            return html
        if self.resetting:
            return (html + "<p>Remove the matching root from Windows. Reset deletes all trusted browsers, history and this phone’s keys.</p>"
                    + b("connect-reset", "Confirm reset", self.reset, "primary")
                    + b("connect-cancel", "Cancel", self.open, "secondary"))
        if self.info and self.manage:
            return html + self.devices()
        self.watching = background.running(self.root)
        if self.watching:
            address = (self.info.name or self.info.ip) if self.info else "Check certificate"
            return (html + f"<h2>Background viewing</h2><p>https://{address}:8742</p>"
                    "<p>Trusted browsers only · statistics only · up to 8 hours</p>"
                    + b("bg-stop","Stop background sharing",self.end_standby,"primary")
                    + b("devices","Trusted browsers",partial(setattr,self,"manage",True),"secondary"))
        from .launcher import icon
        from .playful import chart
        def row(key,title,detail,glyph,action):
            label = (icon(glyph) + f"<span>{title}<small>{detail}</small></span>" + icon("next"))
            return b(key,label,action,"option lc-row")
        hero = ('<section class="lc-hero"><div><small>PRIVATE WI-FI</small>'
                '<strong>Sharing off</strong><p>Open your workspace on a computer.</p></div>'
                + chart("connect") + "</section>")
        html += hero
        if self.info:
            registry = trust.Registry(self.root)
            devices = registry.devices()
            full = [(key,host) for key,host,level in devices if level=="Full"]
            html += '<h2>Connect a browser</h2><div class="lc-list">'
            if devices:
                html += row("trusted-start","Connect trusted browser","Keep this app on screen","connect",partial(self.start,"trusted"))
            html += row("connect-start","Pair a browser","Verify an eight-digit code","plus",self.start)
            if devices or registry.history():
                html += row("devices","Trusted browsers",f"{len(devices)} saved · Permissions and activity","shield",partial(setattr,self,"manage",True))
            html += "</div>"
            if devices:
                html += '<h2>While locked</h2><div class="lc-list">'
                action = partial(self.review_visit,*full[0]) if len(full)==1 else partial(setattr,self,"manage",True)
                hint = "Full control · 8 hours" if full else "Set a trusted browser to Full first"
                html += row("always","Always Connected",hint,"terminal",action)
                html += row("standby","Background viewing","Statistics only · 8 hours","pulse",self.standby) + "</div>"
            else:
                html += '<p>Pair and trust a browser, then select Full for Always Connected.</p>'
            html += ('<section class="lc-cert"><h2>Public certificate</h2>'
                     f'<strong>{escape(self.info.name or self.info.ip)}</strong>'
                     f'<small>{self.info.ip} · Valid until {self.info.expires} UTC</small>'
                     '<details><summary>Verify SHA-256 fingerprint</summary>'
                     f'<code>{self.info.digest}</code></details>'
                     + b("connect-export", "Save public certificate", self.export, "secondary") + '</section>')
        elif not self.root.exists():
            html += ('<h2>Set up Local Connect</h2><div class="lc-steps">'
                     '<p>Create a certificate on your phone.</p>'
                     '<p>Copy it by USB and verify its fingerprint on Windows before trusting it.</p>'
                     '<p>Pair Edge or Chrome on the same Wi-Fi.</p></div>'
                     + b("connect-create", "Create certificate", self.prepare, "primary"))
        html += "<p>Trust applies to your whole Windows account. Never continue past a browser warning.</p>"
        if self.root.exists():
            html += b("connect-reset", "Reset trust", self.reset, "secondary")
        return html
