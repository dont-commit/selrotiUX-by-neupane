"""Guided installation and troubleshooting with separate network and install consent."""
from dataclasses import replace
from functools import partial
from html import escape
import shlex
import time

from . import ai, assisted as setup, conflicts, guest
from .launcher import icon

PAGES = {"ai-setup","ai-destination","ai-install"}


class Installer:
    def __init__(self, assistant):
        self.ai = assistant
        self.p = assistant.p
        self.b = self.p.button
        self.parent = "ai"
        self.preferred = self.key = self.note = ""
        self.report = None
        self.task_id = None
        self.extra = ()

    def start(self,keys):
        self.parent = "ai-tasks"
        self.preferred = ""
        self.note = "Setup task"
        self.pick(keys[0])
        self.extra = tuple(keys[1:])

    def open(self, preferred="", key=""):
        self.ai.init()
        self.parent = self.p.session.page
        if self.parent not in ("ai","ai-result"):
            self.ai.origin = self.parent
        self.preferred = preferred
        self.note = ""
        self.pick(key)

    def pick(self,key):
        self.task_id = None
        self.extra = ()
        self.report = None
        self.key = key if key in setup.TOOLS else ""
        self.p.show("ai-destination" if self.key else "ai-setup")

    def back(self):
        page = self.p.session.page
        self.report = None
        self.task_id = None
        if page=="ai-destination" and self.parent=="ai-tasks":
            return self.ai.library.builder((self.key,*self.extra))
        self.p.show({"ai-install":"ai-destination","ai-destination":"ai-setup"}.get(page,self.parent))

    def ask(self):
        result = self.p.window.prompt("What do you need?",[("content","Try “I get ffmpeg: command not found”")])
        if result is None:
            return
        question = result["content"].strip()
        if not 1<=len(question)<=4000:
            raise ValueError("Describe your goal in 1 to 4,000 characters.")
        self.ai.prepare("","",question)
        self.ai.install_mode = True

    def suggested(self,reply):
        self.note = ("Suggested by "+self.ai.config.title if reply in setup.TOOLS else
                     "No supported match. Choose a tool below or ask for advice in chat. Nothing was installed.")
        self.pick(reply)

    def choose(self,key):
        self.note = ""
        self.pick(key)

    def inspect(self,t,refresh=False):
        self.ai.library.checkpoint(t,"checking")
        self.report = None
        self.p.show("ai-destination")
        self.p.job("Checking "+t.title+"…",partial(setup.perform,self.p.lib,t,refresh=refresh),self.loaded)

    def loaded(self,report):
        self.ai.library.checkpoint(report.target,report.state,report.problem,report.versions)
        self.report = report
        self.p.show("ai-install")

    def lookup(self,report):
        t = replace(report.target,android_lookup=not report.target.android_lookup)
        self.inspect(t,report.state=="refresh" or report.problem in ("dns","network"))

    def approve(self,report):
        if (self.p.session.page!="ai-install" or report is not self.report or not report.transaction
                or not self.p.window.foreground):
            raise ValueError("Review the plan again before continuing.")
        self.ai.library.checkpoint(report.target,"applying",versions=report.versions)
        self.report = None
        self.p.show("ai-destination")
        title = "Refreshing lists" if report.state=="refresh" else "Installing "+report.target.names
        self.p.job(title+" in "+report.target.title+"…",
                   partial(setup.perform,self.p.lib,report.target,approved=report,
                           foreground=lambda:self.p.window.foreground),self.loaded)

    def solve(self,report,automatic):
        if self.p.session.page!="ai-install" or report is not self.report or not self.p.window.foreground:
            raise ValueError("Open the latest package check first.")
        if report.deadline and time.monotonic()>=report.deadline:
            self.report = replace(report,explanation="This check has expired. Tap Check again for the latest versions.")
            return
        config = self.ai.config
        if not self.ai.ready():
            return self.ai.settings()
        headers,raw = ai.payload(config,self.ai.key,[("user",self.shared_report(report))],False,
                                 instructions=conflicts.INSTRUCTIONS)
        month = ai.reserve(self.ai.db)

        def ask():
            reply,tokens = ai.request(config,headers,raw)
            return reply.strip().lower(),tokens

        def ready(plan):
            if plan.target.keys!=report.target.keys:
                self.task_id = None
            self.loaded(plan)
            if (automatic and self.p.session.prefs.mode=="standard" and self.p.window.foreground
                    and plan.state=="review" and report.repair and plan.transaction==report.repair
                    and plan.target==report.target and plan.changes==report.changes
                    and time.monotonic()<report.deadline):
                self.report = replace(plan, deadline=report.deadline)
                self.approve(self.report)

        def check(result):
            choice,tokens = result
            ai.record(self.ai.db,month,tokens)
            if not self.p.window.foreground or self.report is not report:
                return
            self.p.job("Checking the proposed fix…",partial(setup.resolve,self.p.lib,report,choice),ready)

        self.p.job("Asking "+config.title+" for a fix…",ask,check)

    def shared_report(self,report):
        data = report.summary()+"\n"+("Verified upgrade-only dependency changes in guest" if report.repair
                                     else "No approved upgrade plan. Test tools separately.")
        return ai.redact(data,self.ai.key)

    def conflict_panel(self,report):
        self.ai.init()
        b,tx = self.b,report.repair
        auto = bool(tx and self.p.session.prefs.mode=="standard")
        if tx:
            added = sum(s.startswith("Inst ") for s in tx.changes)-len(report.changes)
            html = f'<p>Linux needs these updates to install the tools. {added} new packages · no removals.</p>'
        else:
            html = '<p>These dependencies could not be installed together.</p>'
        if not report.changes:
            html += '<p>APT did not report the blocking package or version. Check again or refresh the lists.</p>'
        if tx:
            html += '<details><summary>Full install plan</summary><pre>'+escape(shlex.join(tx.command)+"\n"+"\n".join(tx.changes))+'</pre></details>'
        html += '<section class="repair"><h2>'+icon("chat")+' Check a fix with '+escape(self.ai.config.title)+'</h2>'
        html += '<p>Shares tool names and dependency details. Provider charges may apply.</p>'
        html += '<details><summary>What will be shared</summary><pre>'+escape(self.shared_report(report))+'</pre></details>'
        if not self.ai.ready():
            html += '<p>Connect your provider first. Return here to start the fix.</p>'
        elif auto:
            html += '<p><strong>Standard mode</strong> · This tap approves the exact plan above once if AI recommends it and APT confirms it. Downloads and package scripts can change your Linux environment.</p>'
        else:
            html += '<p>AI will look for a compatible plan. You review any installation first.</p>'
        html += b("solve-ai",icon("chat")+"Solve by AI",partial(self.solve,report,auto),"primary")
        html += "</section>"
        if tx:
            html += b("review-fix","Review updates without AI",partial(self.loaded,setup.upgrade_plan(report)),"secondary")
        elif report.problem=="conflict":
            html += b("review-refresh","Review list refresh",partial(self.inspect,report.target,True),"secondary")
        return html

    def catalogue(self):
        html = "<h1>Install a tool</h1>"
        if self.note and not self.key:
            html += '<div class="ai-risk butter">'+escape(self.note)+'</div>'
        html += '<div class="ai-guide"><h2>What’s missing?</h2><p>Describe a task or an error. AI can suggest one tool. You choose where it goes.</p>'
        html += self.b("find-tool",icon("chat")+"Describe the problem",self.ask,"primary")+"</div>"
        html += '<h2 class="section-title">Or choose without AI</h2>'
        for key,tool in setup.TOOLS.items():
            html += self.ai.option("tool-"+key,tool.title,tool.purpose,partial(self.choose,key))
        return html

    def destination(self):
        html = "<h1>Where to install?</h1>"
        tools = ", ".join(setup.TOOLS[k].title for k in (self.key,*self.extra))
        html += '<div class="ai-guide"><small>'+escape(self.note or "Selected tools")+'</small><h2>'+escape(tools)+'</h2></div>'
        html += "<p>Tap to check availability. A Linux check starts the container. Nothing installs yet.</p>"
        names = ["",*guest.choices()]
        if self.preferred and self.preferred in names:
            names.remove(self.preferred)
            names.insert(0,self.preferred)
        for index,name in enumerate(names):
            try:
                t = setup.target(self.key,name,self.extra)
            except (OSError,ValueError):
                continue
            html += self.ai.option(f"where-{index}",t.title,"Linux container · APT" if name else "Main environment",
                                   partial(self.inspect,t),"layers" if name else "terminal")
        html += "<small>Use trusted systems only. Your tools, destination and progress are saved in Setup tasks.</small>"
        return html+self.b("change-tool","Change tools",self.back,"secondary")

    def details(self):
        report = self.report
        t,b = report.target,self.b
        tool = setup.TOOLS[t.key]
        titles = {"installed":"Already installed","complete":"Installation verified","review":"Review installation",
                  "refresh":"Refresh package lists?","issue":"Setup help"}
        title = setup.GUIDE["paused"][0] if report.problem=="paused" else titles[report.state]
        html = "<h1>"+escape(title)+"</h1>"
        versions = " · ".join(n+" "+v for n,v in report.versions)
        html += '<div class="ai-guide"><small>'+escape(t.title)+'</small><h2>'+escape(t.names)+'</h2>'
        if report.changes and versions:
            html += '<details><summary>Requested versions</summary>'+escape(versions)+'</details>'
        else:
            html += escape(versions or (t.package+" "+report.version if report.version else ""))
        html += '</div>'
        if report.explanation:
            html += '<p role="status">'+escape(report.explanation)+'</p>'
        if report.changes:
            title = "Updated dependencies" if report.state=="complete" else "Dependency updates" if report.repair or report.transaction else "Conflicting packages"
            html += '<section class="conflicts"><h2>'+icon("layers")+escape(title)+'</h2>'
            for item in report.changes:
                if item.kind=="update":
                    html += ('<div><strong>'+escape(item.name)+'</strong><span>From '+escape(item.current)+
                             '</span><span>To '+escape(item.proposed)+'</span></div>')
                else:
                    html += '<div>'+escape(item.describe())+'</div>'
            html += '</section>'
        if report.problem=="paused":
            html += "<p>"+escape(setup.GUIDE["paused"][1])+"</p>"
            html += b("retry-setup","Recheck and continue",partial(self.inspect,t),"primary")
            return html+b("return-tasks","View saved tasks",self.ai.library.tasks,"secondary")
        if report.problem:
            title,note = setup.GUIDE[report.problem]
            if report.problem=="conflict":
                html += self.conflict_panel(report)
            else:
                html += '<div class="ai-risk butter">'+icon("shield")+"<div><strong>"+escape(title)+"</strong><br>"+escape(note)+"</div></div>"
            if report.problem=="lists":
                html += b("review-refresh","Review list refresh",partial(self.inspect,t,True),"primary")
            if t.distro and report.problem in ("dns","network") and not t.android_lookup:
                html += b("lookup","Review Android lookup",partial(self.lookup,report),"primary")
            if report.problem not in ("changed","unsupported"):
                html += b("retry-setup","Check again",partial(self.inspect,t),"secondary")
            html += self.ai.option("setup-help","Troubleshoot with AI","Review a short summary first",
                                   partial(self.ai.prepare,"Setup issue",report.summary(),
                                           "Explain the failed step in this specific environment. Avoid guessing which changes happened. Give two simple next steps, without shell commands."),"chat")
            return html+b("switch-target","Choose another destination",self.back,"secondary")
        if report.transaction:
            tx = report.transaction
            refresh = report.state=="refresh"
            if refresh:
                html += "<p>Downloads package lists from the configured sources and uses storage. Checks the tool again. Installation needs separate approval.</p>"
            else:
                names = [line.split()[1] for line in tx.changes if line.startswith("Inst ")]
                added = len(names)-len(report.changes)
                html += "<h2>"+str(added)+(" new package" if added==1 else " new packages")+"</h2>"
                html += '<div class="ai-packages">'+escape(", ".join(names))+'</div>'
                html += '<div class="ai-risk butter">'+icon("shield")+'<div><strong>Changes this environment</strong><br>Downloads software and runs package scripts. They can access files and affect other projects. A failure can leave partial changes.</div></div>'
            if t.distro:
                html += self.ai.option("lookup","Android lookup · "+("On" if t.android_lookup else "Off"),
                                        "Tap to use Linux lookup" if t.android_lookup else "Use if Linux cannot find package servers",
                                        partial(self.lookup,report),"web")
                if t.android_lookup:
                    html += "<small>Android looks up five Ubuntu and Debian servers. A temporary hosts file replaces the Linux lookup list for this command only.</small>"
                    html += "<details><summary>Servers</summary>"+escape(", ".join(setup.MIRRORS))+"</details>"
            html += "<details><summary>Command and changes</summary><pre>"+escape(shlex.join(tx.command))+"</pre>"
            if tx.changes:
                html += "<pre>"+escape("\n".join(tx.changes))+"</pre>"
            html += "</details><p>Only approve trusted sources. This review expires in 5 minutes.</p>"
            label = "Install missing tools once" if t.extra else "Install "+escape(tool.title)+" once"
            if report.changes:
                label = "Update dependencies and install once"
            html += b("approve-setup","Refresh lists once" if refresh else label,partial(self.approve,report),"primary")
            return html+b("cancel-setup","Cancel",self.back,"secondary")
        html += '<div class="ai-risk mint">'+icon("shield")+'<div>Package manager verified the requested tools in '+escape(t.title)+'.</div></div>'
        html += b("save-recipe","Save as recipe",partial(self.ai.library.save_recipe,t.keys),"secondary")
        html += b("finish-setup","Done",partial(self.p.show,self.parent),"primary")
        return html+b("another-tool","Install another tool",partial(self.choose,""),"secondary")

    def page(self,page):
        if page=="ai-setup":
            return self.catalogue()
        if page=="ai-destination":
            return self.destination()
        return self.details()
