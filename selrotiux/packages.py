"""Package browser and per-project dependency controls for the offline WebView."""
from functools import partial
from html import escape
import shlex

from . import dependencies as deps, system_tools as host
from .launcher import icon

PAGES = {"packages", "package", "dependencies", "changes"}
PAGE_SIZE = 16


class Packages:
    def __init__(self, projects):
        self.p = projects
        self.lib = projects.lib
        self.b = projects.button
        self.origin = "settings"
        self.dependency_parent = "manage"
        self.rows = {}
        self.report = None
        self.review = None
        self.reset()

    def reset(self):
        self.query = self.message = ""
        self.offset = 0
        self.filter = "All"

    def back(self):
        page = self.p.session.page
        if page == "changes":
            target = self.previous
            self.review = None
        else:
            target = {"packages": self.origin, "package": "packages", "dependencies": self.dependency_parent}[page]
        self.p.show(target)

    def open(self, origin="settings"):
        self.origin = origin
        self.reset()
        self.reload()

    def reload(self, message=""):
        def done(rows):
            self.rows = rows
            self.message = message
            self.p.show("packages")
        self.p.job("Reading Termux packages…", host.catalogue, done)

    def project(self, key, origin="manage"):
        self.dependency_parent = origin
        self.reset()
        self.p.job("Reading project dependencies…", partial(deps.inspect, self.lib, key), self.loaded)

    def loaded(self, report, message=""):
        self.report = report
        self.message = message
        self.p.show("dependencies", report.key)

    def select(self, label):
        self.offset = 0
        self.filter = label

    def search(self):
        result = self.p.window.prompt("Find packages", [("query", "Name or keyword")])
        if result is not None:
            self.find(result["query"])

    def find(self, text):
        self.query = text.strip()[:80]
        self.offset = 0

    def controls(self, options):
        b = self.b
        html = '<div class="searchline">' + b("find", icon("search") + escape(self.query or "Find packages"), self.search, "find")
        if self.query:
            html += b("reset", icon("close", "Clear search"), partial(self.find, ""), "tool")
        html += '</div><div class="filters">'
        for index, label in enumerate(options):
            html += b(f"filter-{index}", label, partial(self.select, label), "selected" if self.filter == label else "")
        return html + "</div>"

    def move(self, start):
        self.offset = start

    def results(self, names, row):
        count = len(names)
        if not count:
            return "<p>No matches in this list.</p>"
        if self.query:
            term = self.query.lower()
            names.sort(key=lambda n: (n.lower() != term, not n.lower().startswith(term)))
        start = self.offset if self.offset < count else 0
        end = min(count, start + PAGE_SIZE)
        html = f'<div class="row"><small>{start+1}–{end} of {count:,}</small><div class="tools">'
        if start:
            html += self.b("prev", "Previous", partial(self.move, start - PAGE_SIZE))
        if end < count:
            html += self.b("next", "Next", partial(self.move, end))
        html += "</div></div>"
        return html + "".join(row(i, name) for i, name in enumerate(names[start:end])) + (html if count > PAGE_SIZE else "")

    def detail(self, name):
        self.name = name
        self.p.show("package")

    def packages(self):
        b = self.b
        rows = self.rows.values()
        updates = sum(i.update for i in rows)
        installed = sum(bool(i.current) for i in rows)
        html = "<h1>Packages</h1>"
        html += '<div class="pkg-stats">'
        for key, label, number, tone in (("installed", "Installed", installed, "sky"), ("updates", "Updates", updates, "butter")):
            html += b(key, icon("layers" if key=="installed" else "versions")+f"<b>{number}</b>{label}", partial(self.select, label), tone)
        html += '</div><div class="row"><small>Termux · local lists</small>'
        html += b("reload", icon("refresh") + "Reload", self.reload) + "</div>"
        html += b("refresh", "Refresh lists from mirrors", partial(self.prepare, "python", "refresh"), "pkg-refresh")
        html += self.controls(("All", "Installed", "Updates"))
        names = [i.name for i in rows if (self.filter == "All" or (self.filter == "Installed" and i.current)
                 or (self.filter == "Updates" and i.update)) and self.query.lower() in (i.name + " " + i.summary).lower()]
        def row(i, name):
            item = self.rows[name]
            value = item.current or item.candidate
            if item.update:
                value += " → " + item.candidate
            mark = "Update" if item.update else "Installed" if item.current else "View"
            return b(f"pkg-{i}", f"<span>{escape(name)}<small>{escape(value)}</small></span>"
                     + f"<em>{mark}</em>" + icon("out"), partial(self.detail, name), "option pkg-row")
        return html + self.results(names, row)

    def package(self):
        item = self.rows[self.name]
        html = "<h1>" + escape(item.name) + "</h1><p>" + escape(item.summary) + "</p>"
        html += "<section class='pkg-info sky'><b>Termux</b><br>Installed · " + escape(item.current or "No")
        html += "<br>Repository · " + escape(item.candidate or "Unavailable") + "</section>"
        html += "<p>Shared by every Termux project. Package changes may affect your shell and other apps.</p>"
        if not item.current or item.update:
            action = "update" if item.current else "install"
            html += self.b("prepare", "Review " + action, partial(self.prepare, item.name, action), "primary")
        if item.current and not item.protected:
            html += self.b("remove", "Review removal", partial(self.prepare, item.name, "remove"), "secondary")
        elif item.protected:
            html += "<small>Protected from removal</small>"
        return html

    def prepare(self, name, action):
        def done(plan):
            self.review = (name, action, plan)
            self.p.show("changes")
        self.previous = self.p.session.page
        self.p.job("Simulating package changes…", partial(host.plan, self.lib, name, action), done)

    def add(self, name=""):
        python = self.report.python
        fields = [] if name else [("package", "Package name · " + ("requests" if python else "express"))]
        fields += [("version", "Exact version · blank for latest")]
        values = self.p.window.prompt("Install " + (name or "package"), fields)
        if values is not None:
            self.prepare_dep("add", name or values["package"].strip(), values["version"].strip())

    def prepare_dep(self, action, name="", version=""):
        def done(review):
            if review.report != self.report:
                self.loaded(review.report, "Dependencies changed. Check the new list and try again.")
                return
            self.review = review
            self.p.show("changes")
        self.previous = "dependencies"
        self.p.job("Checking environment…", partial(deps.plan, self.lib, self.report.key, action, name, version), done)

    def dependencies(self):
        r, b = self.report, self.b
        names = sorted(r.installed.keys() | r.required.keys())
        issues = {name for name in names if r.issue(name)}
        manager, tone = ("Python · pip", "lilac") if r.python else ("Node.js · npm", "mint")
        html = f'<h1>Dependencies</h1><section class="pkg-info {tone}"><b>{escape(r.title)}</b><br>{manager}'
        html += f'<div class="pkg-totals"><span><b>{len(r.installed)}</b> installed</span><span><b>{len(r.required)}</b> declared</span>'
        html += f'<span><b>{len(issues)}</b> flagged</span></div></section>'
        html += '<div class="row"><small>' + escape(", ".join(r.manifests) or "No manifest") + "</small>"
        html += b("reload", icon("refresh", "Rescan project"), partial(self.project, r.key, self.dependency_parent), "tool") + "</div>"
        if r.warning:
            html += "<p>" + escape(r.warning) + "</p>"
        else:
            html += b("add-dep", icon("plus") + "Add package", self.add, "primary")
            html += '<div class="row pkg-buttons">'
            if ("requirements.txt" if r.python else "package.json") in r.manifests:
                html += b("sync", "Sync manifest", partial(self.prepare_dep, "sync"), "secondary")
            html += b("check", "Run check", partial(self.prepare_dep, "check"), "secondary") + "</div>"
        html += "<details><summary>About this environment</summary><small>Flags show missing names and different exact pins. Version ranges need separate verification. Checks run pip check or npm ls at depth zero.</small><pre>" + escape(str(r.base)) + "</pre></details>"
        if not names:
            return html + "<p>No packages found here.</p>"
        html += self.controls(("All", "Declared", "Flagged"))
        names = [n for n in names if self.query.lower() in n.lower() and (self.filter == "All" or
                 (self.filter == "Declared" and n in r.required) or (self.filter == "Flagged" and n in issues))]
        def row(i, name):
            label = r.installed.get(name, "Not installed")
            if name in r.required:
                label += " · requires " + (r.required[name] or "any")
            issue = r.issue(name)
            body = "<details class='dep'><summary>" + escape(name)
            if issue:
                body += "<em>" + issue + "</em>"
            body += "<small>" + escape(label) + "</small></summary>"
            if r.warning or (r.python and name in deps.TOOLS):
                body += "<small>Read only</small>"
            else:
                body += b(f"pin-{i}", "Install version", partial(self.add, name))
                if name in r.installed:
                    body += b(f"up-{i}", "Latest", partial(self.prepare_dep, "update", name))
                    body += b(f"rm-{i}", "Remove", partial(self.prepare_dep, "remove", name))
            return body + "</details>"
        return html + self.results(names, row)

    def changes(self):
        if self.previous == "dependencies":
            review = self.review
            r = review.report
            command, action = review.command, review.action
            html = "<h1>Review command</h1><h2>" + escape(r.title) + "</h2>"
            if review.name:
                current = r.installed.get(review.name, "Not installed")
                target = "Remove" if action == "remove" else review.version or "Latest"
                html += "<div class='pkg-info " + ("lilac" if r.python else "mint") + "'><b>" + escape(review.name)
                html += "</b><br>" + escape(current + " → " + target) + "</div>"
            html += "<pre>" + escape(shlex.join(command)) + "</pre>"
            if action == "check":
                html += "<p>Run the project package checker and record its output in Logs.</p>"
            else:
                if r.python and action != "sync":
                    html += "<p>Update requirements.txt after success. " + ("Remove this declaration." if action == "remove" else "Pin the resolved version.") + "</p>"
                elif not r.python:
                    html += "<p>npm may change package.json, the lockfile and node_modules. Install scripts are disabled.</p>"
                if action == "sync":
                    summary = "\n".join(f"{n} {v or 'any'}" for n, v in list(r.required.items())[:50])
                    if len(r.required) > 50:
                        summary += f"\n… and {len(r.required)-50} more. See manifest."
                    html += "<h2>Declared packages</h2><pre>" + escape(summary or "None") + "</pre>"
                    html += ("<p>pip leaves extra packages in place.</p>" if r.python
                             else "<p>npm may prune unlisted packages.</p>")
                html += "<p>Launch trust will reset. Other versions may change."
                html += (" Removal may break this project." if action == "remove" else "") + "</p>"
            html += ("<small>Python startup and builds can access your Termux files.</small>" if r.python
                     else "<small>Only approve trusted packages and sources.</small>")
            task = partial(deps.apply, self.lib, review)
            def done(report):
                self.reset()
                self.loaded(report, "Check passed · See project logs." if action == "check" else "Dependencies updated · Launch trust reset.")
        else:
            name, action, plan = self.review
            if not plan.changes:
                return "<h1>Up to date</h1><p>No changes in the local package lists.</p>"
            html = "<h1>Review changes</h1>"
            if action != "refresh":
                affected = list(dict.fromkeys(line.split()[1] for line in plan.changes))
                html += "<div class='pkg-info sky'><b>" + action.title() + " " + escape(name) + "</b>"
                others = [n for n in affected if n != name]
                if others:
                    html += "<br>Also affects " + escape(", ".join(others))
                html += "</div>"
            html += "<pre>" + escape(shlex.join(plan.command)) + "</pre>"
            html += "<pre>" + escape("\n".join(plan.changes)) + "</pre><p>Applies to all of Termux. Keep the app open until it finishes.</p>"
            task = partial(host.apply, self.lib, name, action, plan)
            def done(_):
                self.reload("Termux package lists refreshed." if action == "refresh" else "Termux packages updated.")
        label = {"add": "Approve install", "remove": "Approve removal", "check": "Run check",
                 "refresh": "Refresh lists"}.get(action, "Approve " + action)
        return html + self.b("approve", label, lambda: self.p.job("Running package command…", task, done), "primary") + self.b("cancel", "Cancel", self.back, "secondary")

    def page(self, page):
        html = getattr(self, page)()
        if page in ("packages", "dependencies") and self.message:
            html = '<p role="status">' + escape(self.message) + "</p>" + html
        return html
