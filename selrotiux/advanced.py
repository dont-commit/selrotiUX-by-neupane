"""Account-free, opt-in tools for Settings and individual projects."""
from functools import partial
from html import escape
from pathlib import Path
import shlex
import os
import shutil
import subprocess

from . import __version__, imports, recovery, system_tools as host, transfer, playful, shortcuts
from .launcher import icon


class Tools:
    parents = {"shortcuts":"settings", "shortcut":"shortcuts",
               "runtimes": "settings", "integrations": "settings", "recovery": "settings",
               "updates": "settings", "transaction": "runtimes", "history": "settings",
               "rules": "manage", "versions": "manage", "exported": "versions",
               "erase": "logs", "logfile": "logs", "rollback": "versions", "recover": "recovery"}

    def __init__(self, projects):
        self.p = projects
        self.lib = projects.lib
        self.profile = self.lib.base.parent
        self.repo = self.profile / "release-source.txt"
        self.result = self.notes = ""
        self.inventory = self.plugins = {}
        self.file = None

    def option(self, key, title, hint, callback):
        return self.p.button(key, f"<span>{escape(title)}<small>{escape(hint)}</small></span>" + icon("next"),
                             callback, "option")

    def settings(self):
        html = ""
        groups = {"file-access":"Workspace tools","doctor":"System and software","recovery":"Maintenance"}
        for key, title, desc, callback in (
            ("file-access", "Files", "Visibility and write access", self.p.files.settings),
            ("connect","Local Connect","Use this phone from a browser",self.p.session.local_connect),
            ("ai-settings", "AI settings", "Provider and preferences", self.p.ai.settings),
            ("distros", "Linux distros", "PRoot-Distro containers and backups", partial(self.p.distros.open, "settings")),
            ("commands", "Command library", "Saved commands, routines and widgets", partial(self.p.automation.open, "settings")),
            ("shortcuts", "Launch shortcuts", "Widget, app menu and quick starts", None),
            ("doctor", "Environment doctor", "Check Termux and diagnose projects", self.p.doctor.environment),
            ("packages", "Packages", "Browse and update Termux packages", self.p.packages.open),
            ("runtimes", "Runtimes", "Python and Node.js packages", None),
            ("integrations", "Termux add-ons", "Check six optional integrations", None),
            ("recovery", "Recovery", "Checkpoints and archived projects", None),
            ("updates", "System updates", "selrotiUX " + __version__, None),
            ("history", "Command history", "Review recent commands", None)):
            if key=="connect" and (getattr(self.p.session,"safe_mode",False) or getattr(self.p.session,"browser",False)):
                continue
            if key=="updates" and getattr(self.p.session,"browser",False):
                html += '<p class="muted">Manage selrotiUX updates on the phone.</p>'
                continue
            if key in groups:
                if html:
                    html += "</div></section>"
                html += '<section class="setting-section"><h2 class="section-title">'+groups[key]+'</h2><div class="setting-list">'
            label = playful.badge(key, icon) + f'<span>{title}<small>{desc}</small></span>' + icon("next")
            html += self.p.button(key, label, callback or partial(self.open, key), "option shortcut")
        return html+"</div></section>"

    def open(self, page):
        self.result = ""
        if page == "runtimes":
            self.p.job("Reading package lists…", host.packages, self.show_packages)
        elif page == "integrations":
            self.p.job("Checking Termux add-ons…", host.companions, self.show_plugins)
        else:
            self.p.show(page)

    def show_packages(self, data):
        self.inventory = data
        self.p.show("runtimes")

    def show_plugins(self, data):
        self.plugins = data
        self.p.show("integrations")

    def report(self, message):
        self.result = message

    def page(self, page):
        html = getattr(self, page)()
        return ('<p role="status">' + escape(self.result) + "</p>" if self.result and
                page in ("recovery", "runtimes", "updates", "shortcuts") else "") + html

    def shortcuts(self):
        b = self.p.button
        home = Path.home()
        prefix = Path(os.environ.get("PREFIX", "/data/data/com.termux/files/usr"))
        html = ('<h1>Launch shortcuts</h1><div class="shell-card"><b>↗</b><h2>Termux:Widget</h2>'
                '<p>Open a screen directly from your home screen. Terminal opens the session list.</p></div>')
        for target, (_, title, glyph, tone) in shortcuts.TARGETS.items():
            state = shortcuts.status(home, shortcuts.ROOT, prefix, target)
            label = {"ready":"Installed", "missing":"Add shortcut", "repair":"Repair shortcut",
                     "conflict":"Custom file or link · protected"}[state]
            if target == "basic":
                label += " · Skip JavaScript"
            html += b("shortcut-"+target, '<span class="badge '+tone+'">'+icon(glyph)
                      + '</span><span>'+title+'<small>'+label+'</small></span>'+icon("out"),
                      partial(self.review_shortcut,target,state), "option shortcut")
        html += ("<section><h2>Using shortcuts</h2><p>Add or refresh the Termux widget in Android. For the app menu, open Termux:Widget and choose Create Shortcuts. Android may limit visible entries.</p>"
                 "<p>Close SelrotiUX first to open a different screen. Use Recents for an active session.</p></section>")
        return html + b("build-info","Installation and updates",partial(self.open,"updates"),"secondary")

    def review_shortcut(self, target, state):
        self.choice = target, state
        self.p.show("shortcut")

    def shortcut(self):
        target, state = self.choice
        home = Path.home()
        label = {"ready":"Remove", "missing":"Add", "repair":"Repair", "conflict":"Inspect"}[state]
        html = ("<h1>"+label+" "+shortcuts.TARGETS[target][1]+" shortcut?</h1><small>Widget task and launcher menu</small>"
                + "<pre>"+escape("\n".join(str(p.relative_to(home)) for p in shortcuts.paths(home,target)))+"</pre>")
        if state == "conflict":
            return html + "<p>An existing file differs or a path is linked. Both locations are left untouched.</p>"
        html += ("<p>Remove just these two generated scripts. Other shortcuts and all project files stay in place.</p>"
                 if state == "ready" else "<p>Write these two startup scripts in Termux Home. No project or shell command starts when you create them.</p>")
        return html + self.p.button("confirm-shortcut",label+" shortcut",self.change_shortcut,"primary") + self.p.button("cancel-shortcut","Cancel",self.p.back,"secondary")

    def change_shortcut(self):
        target, state = self.choice
        shortcuts.apply(Path.home(), shortcuts.ROOT, Path(os.environ["PREFIX"]), target, state)
        self.result = "Shortcut removed." if state == "ready" else "Shortcut ready. Refresh the Termux widget."
        self.p.show("shortcuts")

    def runtimes(self):
        b = self.p.button
        html = "<h1>Runtimes</h1><p>Termux shares these packages across apps. Each Python project gets its own venv. Node dependencies stay in the project.</p>"
        for name, (current, candidate) in self.inventory.items():
            if name == "nodejs" and current in ("(none)", "unknown"):
                continue
            if name == "nodejs-lts" and self.inventory["nodejs"][0] not in ("(none)", "unknown"):
                continue
            label = {"python": "Python · required", "nodejs": "Node.js", "nodejs-lts": "Node.js LTS"}[name]
            html += f"<section><h2>{label}</h2><small>Installed {escape(current)} · Available {escape(candidate)}</small>"
            if current == "unknown":
                html += "<p>Refresh package lists and check your Termux mirror.</p>"
            elif current == "(none)":
                html += b(name, "Review install", partial(self.prepare, name, "install"), "secondary")
            else:
                html += '<div class="row">' + b(name, "Check update", partial(self.prepare, name, "update"))
                if name != "python":
                    html += b("remove-" + name, "Review removal", partial(self.prepare, name, "remove"))
                html += "</div>"
            html += "</section>"
        html += b("refresh-lists", "Refresh package lists", partial(self.prepare, "python", "refresh"), "secondary")
        return html + b("rescan", "Reload installed versions", partial(self.open, "runtimes"), "secondary")

    def prepare(self, name, action):
        def done(plan):
            self.review = (name, action, plan)
            self.p.show("transaction")
        self.result = ""
        self.p.job("Checking package changes…", partial(host.plan, self.lib, name, action), done)

    def transaction(self):
        name, action, plan = self.review
        if not plan.changes:
            return "<h1>Up to date</h1><p>No changes in the local package lists. Refresh them to check the mirror.</p>"
        html = "<h1>Review changes</h1><pre>" + escape(shlex.join(plan.command)) + "</pre>"
        html += "<pre>" + escape("\n".join(plan.changes)) + "</pre>"
        if action != "refresh":
            html += "<p>These changes affect all of Termux. Python upgrades may require rebuilding virtual environments. Keep Termux open.</p>"

        def complete(text):
            self.result = text or "Package operation complete."
            self.open_after_apply()

        return html + self.p.button("apply", "Approve " + action, lambda: self.p.job(
            "Applying package changes…", partial(host.apply, self.lib, name, action, plan), complete), "primary")

    def open_after_apply(self):
        self.p.show("runtimes")
        self.p.job("Checking installed versions…", host.packages, self.show_packages)

    def integrations(self):
        html = ("<h1>Termux add-ons</h1><p>Optional. Use the same signing source as Termux. Keep F-Droid and GitHub builds separate. "
                "Android can hide installed apps. Open an add-on once, then check again.</p>")
        html += self.p.button("check", "Check again", partial(self.open, "integrations"), "secondary")
        for key, (name, purpose, guide) in host.PLUGINS.items():
            url = "https://github.com/termux/termux-" + key + "#installation"
            html += (f"<details><summary>{name}<small>{escape(self.plugins[key])}</small></summary>"
                     f"<h2>{purpose}</h2><p>{guide}</p>")
            html += self.p.button("guide-" + key, "Official instructions ↗", partial(self.browser, url)) + "</details>"
        return html

    def browser(self, url):
        subprocess.run(["termux-open-url", url], check=True, timeout=8)

    def set_repository(self):
        response = self.p.window.prompt("Release source", [("repo", "https://github.com/owner/repository")])
        if response is None:
            return
        url = response["repo"].strip()
        if url:
            imports.git_plan(url, "", Path("unused"))
        tmp = self.repo.with_suffix(".new")
        with tmp.open("x", encoding="utf-8") as stream:
            stream.write(url.rstrip("/").removesuffix(".git"))
        tmp.replace(self.repo)
        self.result = ""

    def updates(self):
        from .update_ui import Updates
        html = Updates(self).page()
        html += '<details><summary>Other repositories · read only</summary>'
        try:
            url = imports.read_small(self.repo) if self.repo.exists() else ""
            if url:
                imports.git_plan(url, "", Path("unused"))
        except (OSError,ValueError):
            url = ""
            html += "<small>Choose a valid repository for optional notes.</small>"
        if url:
            html += "<small>" + escape(url) + "</small>"
            html += self.p.button("check-other", "Read release notes", lambda: self.p.job("Checking GitHub…",
                partial(host.release, url), lambda data: self.report(" · ".join(data))), "secondary")
        html += self.p.button("source", "Set notes source", self.set_repository, "secondary")+"</details>"
        changes = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
        if changes.is_file():
            html += "<section><h2>What changed</h2><pre>" + escape(imports.read_small(changes)[:1300]) + "</pre></section>"
        return html

    def recovery(self):
        html = "<h1>Recovery</h1><p>Save both databases on this device. Export project files separately from Manage.</p>"
        html += self.p.button("backup", "Create checkpoint", lambda: self.p.job("Checking databases…",
            partial(recovery.backup, self.profile), lambda name: self.report("Verified checkpoint " + name)), "primary")
        copies = recovery.snapshots(self.profile)
        html += "<section><h2>Database checkpoints</h2>"
        if copies:
            html += "<p>Close selrotiUX and stop all projects. In the app directory run the command for your chosen checkpoint. The displaced files are retained. Restoring resets trust and automatic stops.</p>"
            for name in copies[:10]:
                html += f"<details><summary>{name}</summary><pre>.venv/bin/python -m selrotiux --restore {name}</pre></details>"
        else:
            html += "<p>No complete checkpoints yet.</p>"
        html += "</section><section><h2>Archived projects</h2>"
        rows = transfer.archived(self.lib)
        for item in rows:
            html += self.option("recover-" + item["id"], item["name"], item["id"][:8],
                                partial(self.review_restore, item["id"]))
        return html + ("" if rows else "<p>Previous versions and uninstalled projects will appear here.</p>") + "</section>"

    def review_restore(self, key):
        self.restore_id = key
        self.p.show("recover")

    def recover(self):
        key = self.restore_id
        return ("<h1>Restore project?</h1><p>Register this saved folder separately, with trust disabled. Any linked rollback becomes an independent project.</p>"
                + "<pre>" + escape(str(self.lib.source_root(key))) + "</pre>"
                + self.p.button("restore", "Restore to Home", lambda: self.p.installed(transfer.restore(self.lib, key)), "primary"))

    def history(self):
        lines = [row["at"] + " · " + row["project"][:8] + "\n" + row["command"] for row in self.lib.history()]
        return "<h1>Command history</h1><p>Recent project and package commands, newest first.</p><pre>" + escape("\n\n".join(lines) or "No commands recorded yet.") + "</pre>"

    def rules(self):
        key = self.p.current
        item = self.lib.get(key)
        plan = item["plan"]
        html = "<h1>Resources</h1><h2>" + escape(item["name"]) + "</h2>"
        html += "<p>" + host.process_metrics(self.lib, key) + "</p>"
        if self.lib.status(key).get("pid") and not item["on_close"]:
            html += "<small>To save battery when you finish, choose Stop on close.</small>"
        html += self.p.button("measure", "Refresh usage", partial(self.p.show, "rules"))
        html += "<h2>When selrotiUX closes</h2><small>Android may stop background work at any time.</small>"
        html += self.select(item, "on_close", [(0, "Keep running"), (1, "Stop")])
        html += "<h2>Stop above memory limit · MiB</h2><small>Checks the main process every two seconds from the next launch. Child processes are excluded. Choose Off for monitoring only.</small>"
        html += self.select(item, "ram_limit", [(0, "Off"), (128, "128"), (256, "256"), (512, "512"), (1024, "1 GiB")])
        html += "<h2>Log size</h2><small>Keep two files of this size from the next launch.</small>"
        html += self.select(item, "log_kib", [(128, "128 KiB"), (512, "512 KiB"), (2048, "2 MiB")])
        html += "<h2>At import</h2><p>" + escape(", ".join(plan.manifests) or "No dependency manifests") + "</p>"
        if plan.distro:
            html += "<p>Dependencies installed inside " + escape(plan.distro) + ".</p>"
        elif item["linked"]:
            html += "<p>Dependencies stay in the original environment.</p>"
        elif plan.kind.startswith("Python"):
            html += "<pre>" + escape(str(self.lib.folder(key, self.lib.envs))) + "</pre>"
        elif plan.kind == "Node.js":
            html += "<pre>" + escape(str(self.lib.folder(key, self.lib.sources) / "node_modules")) + "</pre>"
        for cmd in plan.install:
            html += "<pre>" + escape(shlex.join(cmd)) + "</pre>"
        return html

    def select(self, item, field, values):
        html = '<div class="group">'
        for value, label in values:
            config = {k: item[k] for k in ("on_close", "ram_limit", "log_kib")}
            config[field] = value
            html += self.p.button(field.replace("_", "-") + "-" + str(value), label,
                                  partial(self.lib.rules, item["id"], **config),
                                  "active" if item[field] == value else "")
        return html + "</div>"

    def versions(self):
        key = self.p.current
        item = self.lib.get(key)
        b = self.p.button
        html = "<h1>Updates and export</h1><p>" + escape(item["name"]) + " · " + escape(item["source"]) + "</p>"
        if self.lib.status(key).get("pid"):
            return html + "<p>Stop this project from Manage to make a consistent backup or switch versions.</p>"
        html += "<h2>Export ZIP</h2><small>Includes source, hidden files and launch settings. Check for secrets before sharing. Git history and linked dependencies stay behind.</small>"
        html += b("export", "Save source ZIP", partial(self.save, key, False), "primary")
        if item["linked"]:
            return html + "<p>Update files directly in the linked folder. Unlink and review again if the launch command changes.</p>"
        if item["plan"].kind != "Static" and not item["plan"].distro:
            html += b("dependencies", "Include dependency files", partial(self.save, key, True), "secondary")
            html += "<small>Dependency copies are for reference. Imports rebuild for your device.</small>"
        html += "<section><h2>Switch version</h2><p>Review a separate copy first. Keep the original folder and a source ZIP for recovery.</p>"
        if item["source"].lower().startswith("https://"):
            html += b("git", "Check GitHub branch", partial(self.compare, key, None), "secondary")
        if item["previous"]:
            html += b("rollback", "Review rollback", partial(self.p.show, "rollback"), "secondary")
        html += "<h2>From the ZIP inbox</h2><small>Choose a replacement or restore a saved export.</small>"
        for index, filename in enumerate(self.lib.archives()):
            html += self.option(f"replace-{index}", filename, "Inspect ZIP", partial(self.compare, key, filename))
        return html + "<pre>" + escape(str(self.lib.inbox)) + "</pre></section>"

    def compare(self, key, source):
        def reviewed(result):
            candidate, self.notes = result
            self.p.review(candidate)
        self.p.job("Inspecting replacement…", partial(transfer.comparison, self.lib, key, source), reviewed)

    def rollback(self):
        key = self.p.current
        old = self.lib.get(key)["previous"]
        return ("<h1>Switch back?</h1><p>Restore the previous working folder and its environment. The current files remain archived. Review trust before launching.</p>"
                + "<pre>" + escape(str(self.lib.source_root(old))) + "</pre>"
                + self.p.button("restore", "Switch to previous version", lambda:
                                 self.p.installed(transfer.restore(self.lib, old, key)), "primary"))

    def save(self, key, deps):
        self.p.job("Saving source ZIP…", partial(transfer.export, self.lib, key, deps),
                   partial(self.saved, "exported"))

    def saved(self, page, path):
        self.file = path
        self.p.show(page)

    def exported(self):
        html = "<h1>Saved privately</h1><pre>" + escape(str(self.file)) + "</pre>"
        html += "<p>Check for secrets before sharing. Android will ask where to send this file.</p>"
        if shutil.which("termux-share"):
            html += self.p.button("share", "Share with Android", self.share, "secondary")
        return html

    logfile = exported

    def share(self):
        if self.file.is_symlink() or not self.file.is_file():
            raise ValueError("Export unavailable.")
        self.p.job("Opening share sheet…", partial(subprocess.run, ["termux-share", "-a", "send",
                   str(self.file)], check=True, timeout=60), lambda _: None)

    def log_buttons(self, key):
        return ('<div class="row">' + self.p.button("save-log", "Export logs", partial(self.save_logs, key))
                + self.p.button("clear-log", "Clear logs", partial(self.p.show, "erase")) + "</div>")

    def logs(self, key):
        for name in ("previous.log", "output.log"):
            path = self.lib.folder(key) / name
            if path.is_file() and not path.is_symlink():
                yield path

    def save_logs(self, key):
        file = transfer.unique(self.lib.inbox, "logs", "txt")
        with file.open("xb") as stream:
            for path in self.logs(key):
                with path.open("rb") as source:
                    shutil.copyfileobj(source, stream)
        self.saved("logfile", file)

    def erase(self):
        key = self.p.current
        def clear():
            if self.lib.status(key).get("pid"):
                raise ValueError("Stop the project before clearing logs.")
            for path in self.logs(key):
                path.unlink()
            self.p.show("logs")
        return ("<h1>Clear both log files?</h1><p>This cannot be undone. Command history stays available.</p>"
                + self.p.button("clear", "Clear logs permanently", clear, "primary"))
