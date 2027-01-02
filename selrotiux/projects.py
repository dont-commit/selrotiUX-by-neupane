"""Project pages register only the actions visible in the current document."""
from functools import partial
from html import escape
import json
import shlex
from pathlib import Path
import shutil
import subprocess
import time
import zipfile

from . import imports, storage, playful, guest
from .engine import Library, accepts_args
from .files import Files
from . import ai_ui, automation_ui, terminal, packages, services, git_ui, doctor_ui, doctor, distros
from .launcher import Launcher, app_icon, icon, last_opened
from .advanced import Tools


def commands(plan, include_install=True):
    result = "<h2>Linux · "+escape(plan.distro)+"</h2><small>PRoot-Distro · isolated mounts</small>" if plan.distro else ""
    if plan.install and include_install:
        result += "<h2>Install</h2><pre>" + escape("\n".join(map(shlex.join, plan.install))) + "</pre>"
    if plan.command:
        result += "<h2>Launch</h2><pre>" + escape(shlex.join(plan.command)) + "</pre>"
    if plan.scripts:
        result += "<h2>Package scripts</h2><pre>" + escape(json.dumps(plan.scripts, indent=2)) + "</pre>"
    return result


def status(data):
    if data.get("service") or data.get("orphan") or data.get("reason"):
        return escape(services.label(data))
    if data.get("pid"):
        return "Running · " + str(data["port"])
    if data.get("exit") in (-15,143):
        return "Stopped"
    if data.get("exit") is not None:
        return "Exited · " + str(data["exit"])
    return "Stopped"


class Projects:
    def __init__(self, session):
        self.session = session
        folder = Path(session.db.execute("PRAGMA database_list").fetchone()[2]).parent
        self.lib = Library(folder / "workspace")
        self.actions = {}
        self.current = self.candidate = None
        self.error = ""
        self.message = ""
        self.picking = None
        self.launcher = Launcher(self)
        self.tools = Tools(self)
        self.packages = packages.Packages(self)
        self.services = services.Services(self)
        self.files = Files(self)
        self.git = git_ui.Git(self)
        self.doctor = doctor_ui.Doctor(self)
        self.terminals = terminal.Terminals(self)
        self.automation = automation_ui.Automation(self)
        self.distros = distros.Distros(self)
        self.ai = ai_ui.Assistant(self)
        self.interactive = False
        from .studio import Studio
        self.studio = Studio(self)
        self.arguments = ()

    def button(self, name, text, callback, style=""):
        self.actions[name] = callback
        return self.link(name, text, style)

    def show(self, page, key=None):
        if key:
            self.current = key
        self.session.page = page
        self.error = ""

    def back(self):
        page = self.session.page
        if page in ai_ui.PAGES:
            return self.ai.back()
        if page in distros.PAGES:
            return self.distros.back()
        if page in automation_ui.PAGES:
            self.automation.back()
            return
        if page in doctor_ui.PAGES:
            self.doctor.back()
            return
        if page in git_ui.PAGES:
            self.git.back()
            return
        if page in services.PAGES:
            self.services.back()
            return
        if page in packages.PAGES:
            self.packages.back()
            return
        if page in terminal.PAGES:
            self.terminals.back()
            return
        if page in ("studio","draft"):
            self.studio.back()
            return
        if page == "authorize":
            self.arguments = ()
        if page == "manage":
            self.launcher.focus = self.current
        if page in self.tools.parents:
            self.show(self.tools.parents[page])
            return
        if page == "review" and self.candidate:
            target = "versions" if self.candidate.replaces else "import"
            if self.candidate.source.startswith("Files · "):
                target = "files"
            self.lib.discard(self.candidate)
            self.candidate = None
            self.show(target)
            return
        self.show({"review": "import", "logs": "manage", "authorize": "manage",
                   "remove": "manage", "trust": "manage"}.get(page, "home"))

    def job(self, message, task, success):
        self.message = message
        self.window.submit(task, success)

    def inspect(self, source=None, advanced=False):
        options = {}
        if not source or advanced:
            fields = [] if source else [("url", "Public GitHub URL"), ("branch", "Branch · optional")]
            fields += [("name", "Display name · optional"), ("entry", "Root entry file · optional"),
                       ("port", "Port · blank for automatic")]
            options = self.window.prompt("Inspect project", fields, targets=guest.choices())
            if options is None:
                return
            source = source or options.pop("url")
            if not source:
                raise ValueError("A GitHub URL is required.")
            options["port"] = int(options["port"] or 0)
        target = options.pop("distro","")
        def stage():
            candidate = self.lib.stage(source,**options)
            if target:
                try:
                    self.lib.target(candidate,target)
                except (OSError,ValueError):
                    self.lib.discard(candidate)
                    raise
            return candidate
        self.job("Inspecting source…", stage, self.review)

    def review(self, candidate):
        self.candidate = candidate
        self.show("review")

    def targets(self, candidate):
        if candidate.link:
            return ""
        plan = candidate.plan
        html = '<h2>Install in</h2><div class="target-list">'
        names = guest.choices()
        for index,name in enumerate(["",*names]):
            active = name == plan.distro
            label = icon("layers" if name else "terminal")+escape(name or "Termux")
            html += self.button(f"target-{index}",label,partial(self.lib.target,candidate,name),
                                "target active" if active else "target")
        html += "</div>"
        if not names:
            html += "<small>Install a Linux distro in My space to add more destinations.</small>"
        if plan.distro:
            html += "<small>Isolated PRoot login · "+escape(str(guest.base(candidate.key)/"app"))+"</small>"
            html += "<p>Project files and dependencies live in "+escape(plan.distro)+". Removing or renaming this distro breaks the project. Only use trusted code.</p>"
        return html

    def install(self):
        distro = self.candidate.plan.distro
        message = "Installing in "+distro+"…" if distro else "Installing project…"
        if self.candidate.setup:
            message = "Setting up "+distro+" and installing project…"
        self.job(message, partial(self.lib.install, self.candidate, approved=True),
                 self.installed)

    def installed(self, key):
        self.candidate = None
        self.launcher.select("all")
        self.show("manage", key)

    def custom(self, key, interactive=False):
        answer = self.window.prompt("Launch once", [("args", 'Arguments · quote spaces, e.g. --name "A B"')])
        if answer is None:
            return
        raw = answer["args"]
        if len(raw) > 2048 or not raw.isprintable():
            raise ValueError("Use up to 2048 printable characters.")
        args = tuple(shlex.split(raw))
        if interactive and not args:
            self.run(key, interactive=True)
            return
        if not args or len(args) > 64:
            raise ValueError("Enter 1–64 arguments.")
        self.run(key, args=args, interactive=interactive)

    def run(self, key, restart=False, approved=False, expected=None, args=(), interactive=False):
        self.current = key
        mode = storage.read(self.session.db).mode
        if (interactive or args or self.lib.needs_approval(key, mode)) and not approved:
            self.interactive = interactive
            self.arguments = args
            self.restart = restart
            self.show("authorize")
            return
        self.show("manage")
        self.arguments = ()
        if interactive:
            self.terminals.start(key,expected,args)
            return
        self.job("Restarting…" if restart else "Launching…",
                 partial(self.lib.launch, key, mode, approved, restart, expected, args), self.launched)

    def launched(self, data):
        self.show("manage")
        if data.get("pid") and self.lib.url(self.current):
            self.preview(just_launched=True)
        elif not data.get("pid"):
            self.show("logs")

    def preview(self, external=False, just_launched=False, live=False):
        url = self.lib.url(self.current)
        if not url:
            raise ValueError("No server responding yet. Check Logs and the configured port.")
        if not just_launched:
            self.lib.opened(self.current)
        if external:
            if live and self.lib.get(self.current)["plan"].kind == "Static":
                url += "?selroti-live"
            subprocess.run(["termux-open-url", url], check=True, timeout=8)
        else:
            self.window.preview(url)

    def open(self, key):
        self.show("manage", key)
        status_data = self.lib.display_status(key)
        if status_data.get("error"):
            return
        if not status_data.get("pid"):
            self.run(key)
        elif self.lib.url(key):
            self.preview()

    def set_port(self):
        values = self.window.prompt("Preview port", [("port", "1024–65535 · blank for automatic")])
        if values is not None:
            self.lib.update(self.current, port=int(values["port"] or 0))

    def change(self, **values):
        self.lib.update(self.current, **values)
        self.show("home" if values.get("archive") else "manage")

    def page(self):
        page = self.session.page
        b = self.button
        if page == "desktop-projects" and getattr(self.session, "browser", False):
            from .connect.tools import project_list
            return project_list(self)
        if page in ai_ui.PAGES:
            return self.ai.page(page)
        if page in distros.PAGES:
            return self.distros.page(page)
        if page in automation_ui.PAGES:
            return self.automation.page(page)
        if page in doctor_ui.PAGES:
            return self.doctor.page(page)
        if page in git_ui.PAGES:
            return self.git.page(page)
        if page in services.PAGES:
            return self.services.page(page)
        if page in packages.PAGES:
            return self.packages.page(page)
        if page in terminal.PAGES:
            return self.terminals.page(page)
        if page in ("studio","draft"):
            return self.studio.page(page)
        if page in self.tools.parents:
            return self.tools.page(page)
        if page == "import":
            html = "<h1>Import project</h1><p>Choose a source, then review the files and commands before installing.</p>"
            html += '<div class="sources">'
            html += b("github", playful.art("branch") + '<strong>GitHub</strong><small>Public repository</small>'
                      + icon("out"), self.inspect, "source lilac")
            browser = getattr(self.session,"browser",False)
            if browser or shutil.which("termux-storage-get"):
                html += b("picker", playful.art("archive") + '<strong>ZIP file</strong><small>Choose from ' + ("computer" if browser else "Android") + '</small>'
                          + icon("out"), self.pick, "source butter")
            html += '</div>' + b("link-folder",playful.art("folder")+'<span>Link an existing folder<small>Work in the original location</small></span>'+icon("next"),self.files.start_link,"link-source")
            html += '<div class="row inbox-title"><h2>ZIP inbox</h2>'
            html += b("reload", icon("refresh") + "Refresh", partial(self.show, "import")) + "</div>"
            html += "<details><summary>Private inbox location</summary><p>Copy a ZIP here, then tap Refresh.</p><pre>"
            html += escape(str(self.lib.inbox)) + "</pre></details>"
            archives = self.lib.archives()
            if not archives:
                html += '<div class="empty-inbox">' + playful.art("folder") + "<p>Your private inbox is empty.</p></div>"
            for i, filename in enumerate(archives):
                html += '<div class="row data">' + b(f"zip-{i}", icon("layers") + "<span>" + escape(filename) + "</span>", partial(self.inspect, filename))
                html += b(f"edit-{i}", 'Advanced<span class="sr"> ' + escape(filename) + '</span>', partial(self.inspect, filename, True), "compact") + "</div>"
            return html
        if page == "review":
            c = self.candidate
            p = c.plan
            html = f'<small>Review import</small><h1>{escape(c.name)}</h1><h2 class="compat">{escape(p.kind)} · {escape(p.compatibility)}</h2>'
            html += self.targets(c)
            html += b("ai-help",icon("chat")+"Ask about installation",partial(self.ai.candidate,p),"secondary")
            html += b("guided-setup",icon("layers")+"Install a missing tool",partial(self.ai.installer.open,p.distro),"secondary")
            html += f'<p>{escape(p.reason)}</p><small>{escape(c.source)}</small>'
            if c.replaces:
                html += "<pre>" + escape(self.tools.notes) + "</pre>"
                html += "<p>Save the current source ZIP and switch to a separate copy. Local edits stay in the old folder. Trust resets and dependencies reinstall.</p>"
            html += f'<p>Port {p.port or "automatic"} · {escape(", ".join(p.manifests) or "No manifests")}</p>'
            if c.link:
                html += "<p>Edits affect the original files. Unlinking leaves the folder intact.</p>"
                if p.kind == "Static":
                    html += "<p>All public files in this folder may be served on loopback. Choose a dedicated site folder.</p>"
            elif not p.distro:
                html += "<details><summary>Source folder</summary><pre>" + escape(str(self.lib.sources/c.key)) + "</pre></details>"
            if p.command and p.compatibility != "Unsupported":
                if p.distro:
                    missing = guest.missing(p)
                    setup = guest.setup(p)
                    if missing:
                        html += '<h2>Runtime check</h2><p>Could not find '+escape(", ".join(missing))+" in "+escape(p.distro)+".</p>"
                        if setup:
                            html += "<small>Optional · installs shared packages in this distro before the project.</small><pre>"+escape(chr(10).join(map(shlex.join,setup)))+"</pre>"
                            html += b("setup-runtime","✓ Include runtime packages" if c.setup else "Include runtime packages",
                                      partial(setattr,c,"setup",() if c.setup else tuple(setup)),
                                      "secondary active" if c.setup else "secondary")
                        if not c.setup:
                            html += "<small>Set up the runtime first or confirm you already have it in a custom location.</small>"
                if p.install:
                    html += "<p>Installing dependencies can execute build code with access to your Termux files. Only approve sources you trust.</p>"
                html += commands(p)
                label = "Approve &amp; switch version" if c.replaces else ("Approve &amp; install" if p.install else "Install project")
                if p.distro:
                    prefix = "Approve packages &amp; " if c.setup else "Use existing runtime &amp; " if missing else ""
                    label = prefix + ("switch to " if c.replaces else "install in ") + escape(p.distro)
                    label = label[0].upper()+label[1:]
                html += b("install", "Link folder" if c.link else label, self.install, "primary")
            return html + b("cancel", "Cancel import", self.back, "secondary")
        key = self.current
        record = self.lib.get(key)
        plan = record["plan"]
        name = escape(record["name"])
        if page == "logs":
            log = self.lib.logs(key)
            hint = doctor.last_issue(self.lib.display_status(key), log)
            note = ("<h2>" + escape(hint.title) + "</h2><small>" + escape(hint.detail) + "</small>") if hint else ""
            return (f'<h1>Logs · {name}</h1>' + note
                    + b("ai-help",icon("chat")+"Explain project checks",partial(self.ai.project,key),"secondary")
                    + b("diagnose", icon("doctor") + "Diagnose this project", partial(self.doctor.diagnose,key,"logs"), "secondary")
                    + b("reload", "Refresh", partial(self.show, "logs"))
                    + self.tools.log_buttons(key)
                    + '<pre class="logs">' + escape(log or "No output yet.") + "</pre>")
        if page == "authorize":
            extra = ""
            if self.arguments:
                extra = ("<h2>Arguments for this launch</h2><pre>" + escape(shlex.join(self.arguments))
                         + "</pre><p>Passed directly to the script. Avoid secrets. Other processes or script output may expose them.</p>")
            if self.interactive:
                extra += "<p>Interactive output stays in terminal memory. Closing the session stops the script.</p>"
                if accepts_args(plan):
                    extra += b("tty-args","Set optional arguments",partial(self.custom,key,True),"secondary")
            return (f"<h1>Run {name}?</h1><p>This code can access Termux files and use the network. "
                    "HOST is set to loopback, but projects can ignore it. Only run code you trust.</p>"
                    + commands(plan, False) + extra + b("allow", "Approve restart" if self.restart else "Approve launch",
                    partial(self.run, key, self.restart, True, plan, self.arguments, self.interactive), "primary"))
        if page=="delete-project":
            if self.lib.status(key).get("pid"):
                return ("<h1>Stop "+name+" first</h1><p>Stop the running project before deleting it.</p>"
                        +b("manage","Manage project",partial(self.show,"manage"),"primary"))
            note = "The linked folder and all its files will stay where they are." if record["linked"] else "Its files, environment and logs stay on this device."
            return (f"<h1>Delete {name}?</h1><p>Remove this project from Projects. {note} You can restore it from Recovery in Settings.</p>"
                    +b("keep-project","Keep project",self.session.back,"primary")
                    +b("archive","Delete project",partial(self.change,archive=True),"secondary"))
        if page == "remove":
            if record["linked"]:
                return (f"<h1>Unlink {name}?</h1><p>Keep the original folder and all its files. Restore the link from Recovery.</p>"
                        + b("archive","Unlink folder",partial(self.change,archive=True),"primary"))
            return (f"<h1>Uninstall {name}?</h1><p>Remove it from the launcher. Keep its source, environment and logs for manual recovery.</p>"
                    + b("archive", "Uninstall and keep files", partial(self.change, archive=True), "primary"))
        if page == "trust":
            return (f"<h1>Trust {name}?</h1><p>Standard mode can run this project again without asking, including future changes to its files. Strict mode always asks for code execution.</p>"
                    + commands(plan) + b("yes", "Trust project", partial(self.change, trusted=True), "primary"))
        data = self.lib.display_status(key)
        if data.get("error"):
            return (f'<h1>{name}</h1><p role="alert">{escape(data["error"])}</p>'
                    '<p>Process controls are paused. Check the log and the record below, then refresh.</p><pre>'
                    + escape(str(self.lib.meta / key / "state.json")) + "</pre>"
                    + b("diagnose", "Project diagnostics", partial(self.doctor.diagnose,key), "secondary")
                    + b("reload", "Refresh status", partial(self.show, "manage"), "primary")
                    + b("logs", "View logs", partial(self.show, "logs"), "secondary"))
        folder = next((f["name"] for f in self.lib.organizer.folders() if f["id"] == record["collection"]), "No folder")
        html = (f'<div class="launchpad"><div class="identity">{app_icon(plan.kind, record["icon"])}<div><h1>{name}</h1>'
                f'<small>{plan.kind} · {escape(plan.distro)+" · " if plan.distro else ""}{status(data)}</small></div>{self.launcher.star_button(record)}</div>')
        if data.get("pid"):
            html += f'<p>PID {services.worker(data)[0] or data["pid"]} · 127.0.0.1:{data["port"]}</p>'
            live = self.terminals.find(key)
            if data.get("service"):
                html += b("service", icon("pulse") + "Service controls", partial(self.services.detail,key,"manage"), "primary") + "</div>"
                if self.lib.url(key):
                    html += b("preview", icon("web") + "Preview snapshot", self.preview, "secondary")
            elif live:
                self.terminals.origin = "manage"
                html += b("attach",icon("terminal")+"Return to terminal",partial(self.terminals.display,live),"primary")+"</div>"
            else:
                html += b("preview", icon("web") + "Preview snapshot", self.preview, "primary")
                html += "</div>"
            if self.lib.url(key):
                hint = "Auto-reload in browser" if plan.kind == "Static" else "Open interactive site"
                html += b("live", icon("web") + ("Live preview · Watch snapshots" if getattr(self.session,"browser",False) else "Live preview · " + hint),
                          partial(self.preview, external=True, live=True), "secondary")
            html += '<div class="row controls">'
            if not data.get("service") or self.lib.url(key):
                html += b("external", icon("out") + ("Open snapshot" if getattr(self.session,"browser",False) else "Browser"), partial(self.preview, True))
            if not live and not data.get("service"):
                html += b("restart", icon("refresh") + "Restart", partial(self.run, key, True))
            html += b("stop", icon("stop",filled=True) + "Stop", lambda: self.job("Stopping…", partial(self.lib.stop, key, expected=services.ticket(data)),
                      lambda _: self.show("manage"))) + "</div>"
        else:
            html += b("launch", icon("play",filled=True) + "Launch", partial(self.run, key), "primary") + "</div>"
            if plan.kind != "Static":
                html += b("interactive",icon("terminal")+"Run in terminal",partial(self.run,key,interactive=True),"secondary")
            if accepts_args(plan):
                html += b("arguments", icon("static") + "Launch with arguments", partial(self.custom, key), "secondary")
            html += b("port", icon("port") + "Port<small>" + str(plan.port or "Automatic") + "</small>" + icon("settings"), self.set_port, "option")
        if record["linked"]:
            html += '<small>Linked · ' + escape(record["linked"]) + '</small>'
        html += '<div class="organize">'
        html += b("assign", playful.art("folder") + "<span>" + escape(folder) + "<small>Move project</small></span>", partial(self.show, "assign"), "butter")
        html += b("icons", '<span class="mosaic" aria-hidden="true"><i></i><i></i><i></i><i></i></span><span>Project icon<small>Customize</small></span>', partial(self.show, "icons"), "lilac")
        html += '</div><h2 class="section-title">Project tools</h2>'
        html += self.automation.project_button(key)
        html += b("ai-help",'<span class="badge lilac">'+icon("chat")+'</span><span>Ask about this project</span>'+icon("out"),partial(self.ai.project,key),"option shortcut")
        html += b("diagnose", '<span class="badge mint">' + icon("doctor") + '</span><span>Project diagnostics</span>'
                  + icon("out"), partial(self.doctor.diagnose,key), "option shortcut")
        html += b("git", '<span class="badge lilac">' + icon("branch") + '</span><span>Git</span>'
                  + icon("out"), self.git.open, "option shortcut")
        if not data.get("pid") or not data.get("service"):
            html += b("service", playful.badge("service", icon) + "<span>Background service</span>" + icon("out"),
                      partial(self.services.detail, key, "manage"), "option shortcut")
        html += b("browse", '<span class="badge butter">' + icon("folder") + '</span><span>Browse files</span>'
                  + icon("out"), partial(self.files.project, key), "option shortcut")
        if plan.kind.startswith("Python") or plan.kind == "Node.js":
            html += b("dependencies", playful.badge("dependencies", icon) + "<span>Dependencies</span>" + icon("out"),
                      partial(self.packages.project, key), "option shortcut")
        for target, title in (("logs","View logs"), ("rules","Resources and import details"), ("versions","Updates and export")):
            html += b(target, playful.badge(target, icon) + "<span>" + title + "</span>" + icon("out"), partial(self.show, target), "option shortcut")
        html += b("reload", icon("refresh") + "Refresh status", partial(self.show, "manage"), "option")
        if plan.kind != "Static" and not record["linked"] and not plan.distro:
            html += (b("untrust", "Revoke trust", partial(self.change, trusted=False), "option")
                     if record["trusted"] else b("trust", "Trust settings", partial(self.show, "trust"), "option"))
        html += "<p>Last opened · " + last_opened(record["opened"]) + "</p>"
        html += "<details><summary>Files and commands</summary><h2>Project folder</h2><pre>" + escape(str(guest.base(key)/"app") if plan.distro else record["linked"] or str(self.lib.sources/key)) + "</pre>"
        html += "<p>" + escape(plan.reason) + "</p>" + commands(plan) + "</details>"
        if not data.get("pid"):
            html += b("remove", "Unlink folder" if record["linked"] else "Uninstall", partial(self.show, "remove"), "secondary")
        return html

    def pick(self):
        import secrets
        dest = self.lib.inbox / ("Import-" + secrets.token_hex(3) + ".zip")
        self.picking = dest
        self.job("Choose an archive…", lambda: subprocess.run(
            ["termux-storage-get", str(dest)], timeout=120, check=True),
            lambda _: self.picker_returned() if dest.is_file() else self.show("import"))

    def picker_returned(self):
        # StorageGet can return before the system picker has copied the file.
        dest, self.picking = self.picking, None
        if not dest:
            return

        def wait_for_copy():
            for _ in range(30):
                if dest.is_file() and zipfile.is_zipfile(dest):
                    return dest.name
                time.sleep(.1)
            return None

        self.job("Checking archive…", wait_for_copy,
                 lambda name: self.inspect(name, advanced=True) if name else self.show("import"))
