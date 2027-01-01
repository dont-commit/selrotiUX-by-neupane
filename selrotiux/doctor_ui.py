"""Environment and project reports share a read-only screen and explicit next steps."""
from functools import partial
from html import escape
import subprocess

from . import doctor, imports
from .launcher import icon

PAGES = {"doctor", "diagnostics", "doctor-projects", "doctor-summary", "doctor-log"}
ACTIONS = {"packages":"Review packages", "integrations":"Check add-ons", "android":"Termux app settings",
           "storage":"Storage analyzer", "recovery":"Review recovery", "logs":"View original log",
           "files":"Browse files", "dependencies":"Review dependencies", "manage":"Manage project",
           "service":"Service controls", "rules":"Resource rules", "picker":"Choose project"}
TRACE = """<svg viewBox="0 0 100 88" aria-hidden="true">
<rect x="8" y="10" width="84" height="68" rx="23" fill="#253d3c"/>
<path d="M15 46h17l8-19 12 34 10-22 5 7h16" stroke="#aff8ce" stroke-width="6" fill="none" stroke-linejoin="round" stroke-linecap="round"/>
<circle cx="81" cy="17" r="13" fill="#ffdb72"/><path d="M75 17h12m-6-6v12" stroke="#253d3c" stroke-width="4" stroke-linecap="round"/></svg>"""


class Doctor:
    def __init__(self, projects):
        self.p = projects
        self.origin = "settings"
        self.parent = "manage"
        self.offset = 0
        self.key = None
        self.env = self.diagnosis = None

    def environment(self, origin="settings"):
        def ready(result):
            self.origin, self.env = origin, result
            self.offset = 0
            self.p.show("doctor")
        self.p.job("Checking Termux and workspace…",
                   partial(doctor.environment, self.p.lib, self.p.files.access), ready)

    def diagnose(self, key, parent="manage"):
        def ready(result):
            self.key, self.parent, self.diagnosis = key, parent, result
            self.p.show("diagnostics", key)
        self.p.job("Checking project without launching…", partial(doctor.project, self.p.lib, key), ready)

    def back(self):
        page = self.p.session.page
        target = {"doctor":self.origin, "doctor-projects":"doctor", "diagnostics":self.parent, "doctor-log":"diagnostics",
                  "doctor-summary":getattr(self, "summary_parent", "doctor")}[page]
        self.p.show(target)

    def go(self, action):
        p, key = self.p, self.key
        if action == "android":
            subprocess.run(["am","start","-a","android.settings.APPLICATION_DETAILS_SETTINGS","-d","package:com.termux"],
                           stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=6, env=imports.clean_env())
        elif action == "storage":
            p.files.reset()
            p.files.origin = p.session.page
            p.files.state = ("analyzer", None, 0)
            p.show("files")
        elif action == "packages":
            p.packages.open(p.session.page)
        elif action in ("integrations", "recovery"):
            p.tools.open(action)
        elif action == "picker":
            p.show("doctor-projects")
        elif action == "dependencies":
            p.packages.project(key, "diagnostics")
        elif action == "files":
            p.files.project(key)
            p.files.origin = "diagnostics"
        elif action == "service":
            p.services.detail(key, "diagnostics")
        elif action == "logs":
            p.show("doctor-log", key)
        elif action in ("manage", "rules"):
            p.show(action, key)

    def summary(self):
        self.summary_parent = self.p.session.page
        self.p.show("doctor-summary")

    def picker(self):
        b = self.p.button
        rows = self.p.lib.items()
        html = "<h1>Check a project</h1><p>Inspect the saved launch plan, dependencies and most recent run. No code will run.</p>"
        if not rows:
            return html + "<p>No projects yet.</p>" + b("import", "Import project", partial(self.p.show,"import"), "primary")
        if self.offset >= len(rows):
            self.offset = 0
        for i, item in enumerate(rows[self.offset:self.offset+20]):
            html += b(f"pick-{i}", '<span class="badge sky">' + icon("folder") + '</span><span>'
                      + escape(item["name"]) + "</span>" + icon("out"),
                      partial(self.diagnose,item["id"],"doctor-projects"), "option shortcut")
        for name, delta in (("Previous", -20), ("Next", 20)):
            if 0 <= self.offset + delta < len(rows):
                html += b(name.lower(), name, partial(setattr, self, "offset", self.offset + delta), "secondary")
        return html

    def page(self, page):
        b = self.p.button
        if page == "doctor-projects":
            return self.picker()
        if page == "doctor-log":
            log = self.p.lib.logs(self.key) or "No output yet."
            return ("<h1>Original log</h1><small>Recent output · May contain private data</small>"
                    + '<pre class="logs">' + escape(log) + "</pre>"
                    + b("done","Back to results",self.back,"secondary"))
        if page == "doctor-summary":
            result = self.env if self.summary_parent == "doctor" else self.diagnosis
            return ("<h1>Diagnostic summary</h1><p>Long press to select text. This summary leaves out names, paths, commands, ports and log output.</p>"
                    + "<pre>" + escape(result.summary()) + "</pre>"
                    + b("done","Back to results",self.back,"secondary"))
        env = page == "doctor"
        result = self.env if env else self.diagnosis
        refresh = partial(self.environment,self.origin) if env else partial(self.diagnose,self.key,self.parent)
        counts = {level:sum(row.level == level for row in result.checks) for level in doctor.LEVELS}
        tone = "peach" if counts["blocked"] else "butter" if counts["review"] else "mint"
        heading = ("Launch blocked" if not env else "Needs attention") if counts["blocked"] else (
                   "Review findings" if counts["review"] else "No issues found")
        title = "Environment doctor" if env else "Project diagnostics"
        subtitle = "Termux" if env else escape(self.p.lib.get(self.key)["name"])
        html = (f'<h1>{title}</h1><div class="doc-banner {tone}"><div><small>{subtitle} · {result.when[-8:]}</small>'
                + f'<strong>{heading}</strong></div>' + TRACE + '</div><div class="doc-totals">')
        for key, color in (("blocked","peach"),("review","butter"),("ok","mint"),("info","sky")):
            html += f'<div class="{color}"><strong>{counts[key]}</strong>{doctor.LEVELS[key]}</div>'
        html += '</div><div class="doc-buttons">' + b("recheck",icon("refresh")+"Check again", refresh, "primary")
        if env:
            html += b("choose",icon("folder")+"Check project",partial(self.go,"picker"),"secondary")
        else:
            html += b("original",icon("list")+"Original log",partial(self.go,"logs"),"secondary")
        html += '</div><small class="doc-notice">Read-only checks · No repairs applied</small>'
        html += b("ai-help",icon("chat")+"Explain with AI",partial(self.p.ai.report,result,None if env else self.key),"secondary")
        for level, label in doctor.LEVELS.items():
            if not counts[level]:
                continue
            collapsed = level in ("info", "ok")
            open_attr = " open" if level == "ok" and tone == "mint" else ""
            html += (f'<details class="doc-group"{open_attr}><summary>{label} ({counts[level]})</summary>'
                     if collapsed else f'<h2 class="section-title">{label}</h2>')
            for i, check in enumerate(result.checks):
                if check.level != level:
                    continue
                symbol = {"ok":"✓","review":"!","blocked":"×","info":"i"}[level]
                html += (f'<div class="doc-item {level}"><b aria-hidden="true">{symbol}</b><div><strong>'
                         + escape(check.title) + '</strong><small>' + escape(check.detail) + '</small>')
                if check.action:
                    html += b(f"step-{i}", ACTIONS[check.action]+icon("out"), partial(self.go,check.action))
                html += '</div></div>'
            if collapsed:
                html += '</details>'
        return html + b("summary",icon("list")+"View diagnostic summary",self.summary,"secondary")
