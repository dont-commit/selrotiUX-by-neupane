"""Command library, routine editor and opt-in My space controls."""
from dataclasses import replace
from functools import partial
from html import escape
from hashlib import sha256
import shlex
import sqlite3

from . import services, schedule_ui
from .automation import COUNTS, DELAYS, GAPS, TEMPLATES, Plan, Store
from .launcher import icon

PAGES = {"commands", "routine", "routine-remove", "routine-review", "personal-widgets"} | schedule_ui.PAGES


def duration(value):
    return f"{value//60} min" if value >= 60 else f"{value}s"


def timing(plan):
    note = "Now" if not plan.delay else "After " + duration(plan.delay)
    if plan.count > 1:
        note += f" · {plan.count} runs · {duration(plan.gap)} between runs"
    return note


class Automation:
    def __init__(self, projects):
        self.p = projects
        self.b = projects.button
        self.store = Store(projects.lib.base.parent)
        self.schedules = schedule_ui.Schedules(self)
        self.origin = "dashboard"
        self.watch = {}

    def open(self, origin="dashboard", folder=None):
        if origin == "sessions" and self.p.terminals.origin == "routine":
            self.p.terminals.origin = "dashboard"
        self.origin = origin
        self.folder = folder or self.p.files.access.home
        self.p.show("commands")

    def back(self):
        page = self.p.session.page
        if page in schedule_ui.PAGES:
            return self.schedules.back()
        if page in ("routine-remove", "routine-review"):
            self.p.show("routine")
        elif page == "routine":
            self.p.show(self.parent)
        elif page == "personal-widgets":
            self.p.show(self.widget_parent)
        else:
            self.p.show(self.origin)

    def page(self, page):
        if page in schedule_ui.PAGES:
            return self.schedules.page(page)
        if page == "commands":
            return self.library()
        if page == "personal-widgets":
            return self.widgets()
        if page == "routine-remove":
            return ("<h1>Delete " + escape(self.original.name) + "?</h1><p>This removes the saved routine and its widget. Running sessions continue.</p>"
                    + self.b("delete-routine", "Delete routine", self.remove, "primary")
                    + self.b("cancel", "Cancel", self.back, "secondary"))
        if page == "routine-review":
            return self.review_page()
        return self.editor()

    def run(self):
        if self.origin == "sessions" and self.parent == "commands":
            self.origin = "dashboard"
        self.p.terminals.routine(self.plan,self.prepared)

    def library(self):
        b = self.b
        saved = self.store.all()
        html = ('<h1>Command library</h1><div class="auto-banner"><div class="auto-mark">'
                + icon("terminal") + '</div><div><h2>Build a routine</h2><small>Chain commands, delay a start or repeat a task.</small></div>'
                + b("new-routine",icon("plus")+"New routine",self.new,"primary") + '</div>')
        rows = self.schedules.engine.rows()
        active = sum(row[2]=="active" for row in rows.values())
        html += self.entry("schedules","Schedules", f"{active} active" if active else "Run while SelrotiUX is closed",
                           "clock","sky",self.schedules.hub)
        html += b("personal-widgets",icon("dash")+"My space widgets"+icon("out"),self.personal,"option")
        if saved:
            html += '<h2 class="section-title">Saved · ' + str(len(saved)) + '</h2>'
            for key,(plan,pin) in saved.items():
                html += self.entry(f"saved-{key}",plan.name,("Pinned · " if pin else "") + timing(plan),
                                   "clock" if plan.delay or plan.count>1 else "terminal","mint",partial(self.load,key))
        html += '<h2 class="section-title">Templates</h2><small>Working folder</small><pre>'+escape(str(self.folder))+'</pre>'
        for i,(name,text,detail,glyph,tone) in enumerate(TEMPLATES):
            html += self.entry(f"template-{i}",name,detail,glyph,tone,partial(self.edit,Plan(name,text,str(self.folder)),detail))
        return html

    def entry(self,action,title,detail,glyph,tone,callback):
        return self.b(action,'<span class="badge '+tone+'">'+icon(glyph)+'</span><span>'+escape(title)
                      +'<small>'+escape(detail)+'</small></span>'+icon("out"),callback,"option shortcut")

    def new(self):
        result = self.p.window.prompt("New routine",[("content","One program per line · quote spaces")])
        if result is not None:
            plan = Plan("My routine",result["content"],str(self.folder))
            plan.validate()
            self.edit(plan)

    def load(self,key):
        item = self.store.all().get(key)
        if not item:
            raise ValueError("Command removed. Refresh the library.")
        self.edit(item[0], key=key)

    def edit(self,plan,note="",key=None):
        self.parent = self.p.session.page
        self.plan = self.original = plan
        self.key, self.note = key,note
        self.p.show("routine")

    def change(self, **values):
        candidate = replace(self.plan,**values)
        candidate.validate()
        self.plan = candidate
        if values.keys() & {"delay","count","gap"}:
            self.p.launcher.focus = "timing"
        if "text" in values:
            self.note = ""

    def lines(self):
        value = self.p.window.prompt("Edit steps",[("content","One command per line · up to 8")],self.plan.text)
        if value is not None:
            self.change(text=value["content"])

    def folder_edit(self):
        value = self.p.window.prompt("Working folder",[("content","Absolute path or relative to Termux Home")],self.plan.folder)
        if value is not None:
            raw = value["content"].strip()
            path = self.p.files.access.home / raw.removeprefix("~/")
            with self.p.files.access.directory(path):
                self.change(folder=str(path))

    def save(self, copy=False):
        value = self.p.window.prompt("Save on this device",[("content","Name · keep secrets out of commands")],self.plan.name)
        if value is None:
            return
        plan = replace(self.plan,name=value["content"].strip())
        key = self.store.save(plan,None if copy else self.key,self.original)
        self.key, self.original, self.plan = key, plan, plan
        self.note = "Saved on this device."

    def remove(self):
        self.store.remove(self.key,self.original)
        self.p.show(self.parent)

    def options(self,title,field,choices):
        html = '<h2>'+title+'</h2><div class="auto-picks">'
        for n in choices:
            label = (str(n)+"×") if field=="count" else (duration(n) if n else "Now")
            html += self.b(f"{field}-{n}",label,partial(self.change,**{field:n}),
                           "selected" if getattr(self.plan,field)==n else "")
        return html+"</div>"

    def editor(self):
        plan,b = self.plan,self.b
        html = "<h1>"+escape(plan.name)+"</h1>"
        if self.note:
            html += "<p>"+escape(self.note)+"</p>"
        html += '<div class="auto-code"><small>Steps · stop on error</small><pre>'+escape(plan.text)+'</pre>'
        html += b("edit-steps",icon("terminal")+"Edit steps",self.lines)+"</div>"
        html += self.entry("folder","Working folder",plan.folder,"folder","butter",self.folder_edit)
        html += '<div id="row-timing" class="auto-timer">'+self.options("Start","delay",DELAYS)+self.options("Runs","count",COUNTS)
        if plan.count>1:
            html += self.options("Wait between runs","gap",GAPS)
        html += "</div>"+b("review-routine",icon("play")+"Review run",self.review,"primary")
        html += b("save-routine","Save changes" if self.key else "Save to library",self.save,"secondary")
        if self.key:
            html += self.entry("schedule","Background schedule","Run even when closed","clock","sky",
                               partial(self.schedules.edit,self.key))
            html += self.pin_button(self.key)
            html += b("duplicate","Save a copy",partial(self.save,True),"option")
            html += b("remove-routine","Delete routine",partial(self.p.show,"routine-remove"),"option")
        return html+"<p>Quote arguments with spaces. Use a separate line per command. Pipes, variables and wildcards are not expanded. Avoid secrets.</p>"

    def review(self):
        self.prepared = self.plan.prepare(self.p.files.access)
        self.p.show("routine-review")

    def review_page(self):
        commands = "\n".join(shlex.join(args) for args in self.prepared[2])
        return ('<h1>Run '+escape(self.plan.name)+'?</h1><p>'+timing(self.plan)+'</p><small>Working folder</small><pre>'
                +escape(self.plan.folder)+'</pre><small>Exact commands · in order</small><pre>'+escape(commands)
                +'</pre><p>Runs with Termux permissions, even with Files set to read-only. Commands can change or delete files. Only run trusted steps.</p>'
                +'<p>Keep SelrotiUX open. A failed step stops the routine. Use Ctrl+C in Terminal to cancel.</p>'
                +self.b("run-routine","Run in terminal",self.run,"primary")
                +self.b("edit-routine","Back to edit",self.back,"secondary"))

    def personal(self):
        self.widget_parent = self.p.session.page
        self.p.show("personal-widgets")

    def pin_button(self,key,title=None,pinned=None):
        if pinned is None:
            pinned = self.store.all().get(key,(None,False))[1]
        label = "Unpin" if pinned else "Pin"
        text = escape(title)+"<small>"+label+"</small>" if title else ("Unpin from My space" if pinned else "Pin to My space")
        return self.b(f"pin-command-{key}", icon("star",filled=pinned)+"<span>"+text+"</span>"+icon("out"),
                      partial(self.store.pin,key,not pinned),"option")

    def project_button(self,key,title=None,pinned=None):
        if pinned is None:
            pinned = key in self.store.projects()
        label = "Unpin" if pinned else "Pin"
        text = escape(title)+"<small>"+label+"</small>" if title else ("Remove project widget" if pinned else "Add to My space")
        token = sha256(key.encode()).hexdigest()[:24]
        mark = icon("dash") if title else '<span class="badge peach">'+icon("dash")+"</span>"
        return self.b("pin-project-"+token,mark+"<span>"+text+"</span>"+icon("out"),
                      partial(self.store.widget,key,not pinned),"option" if title else "option shortcut")

    def widgets(self):
        keys = self.store.projects()
        saved = self.store.all()
        items = {item["id"]:item["name"] for item in self.p.lib.items()}
        html = "<h1>My space widgets</h1><p>Pin up to six projects and six saved commands. Commands always open for review.</p><h2>Projects</h2>"
        for key in keys:
            html += self.project_button(key,items.get(key,"Unavailable project"),True)
        for key,name in items.items():
            if key not in keys:
                html += self.project_button(key,name,False)
        if not keys and not items:
            html += "<p>Install or link a project to add controls.</p>"
        html += "<h2>Commands</h2>"
        for key,(plan,pin) in saved.items():
            html += self.pin_button(key,plan.name,pin)
        if self.widget_parent == "commands":
            return html+self.b("library","Back to library",self.back,"secondary")
        return html+self.b("library","Command library",partial(self.open,"widgets"),"secondary")

    def dashboard(self):
        b,lib = self.b,self.p.lib
        self.watch = {}
        html = '<div class="quick-tools">'+b("commands",icon("terminal")+"Command library",partial(self.open,"dashboard"),"auto-link")
        html += b("ai",icon("chat")+"Selroti AI",self.p.ai.open,"auto-link ask-ai")+"</div>"
        try:
            pins = self.store.projects()
            commands = self.store.all()
        except (ValueError,sqlite3.Error,OSError):
            return "<small>Personal widgets unavailable. Check the routine database.</small>"
        if pins:
            names = {item["id"]:item["name"] for item in lib.items()}
            for key in pins:
                if key not in names:
                    continue
                i = len(self.watch)
                state = lib.display_status(key)
                self.watch[key] = (state,services.label(state))
                live = bool(state.get("pid"))
                html += '<section class="auto-project'+(' live' if live else '')+'">'
                html += b(f"widget-manage-{i}",icon("layers")+escape(names[key])+icon("out"),partial(self.p.show,"manage",key),"auto-name")
                html += f'<div id="w-personal{i}"><strong>'+escape(services.label(state))+'</strong>'
                html += '<small>'+escape(services.reading(lib,key,state,True))+'</small></div>'
                if live and state.get("port"):
                    html += '<small>127.0.0.1:'+escape(str(state["port"]))+'</small>'
                html += '<div class="auto-actions">'
                if not state.get("error"):
                    html += b(f"widget-open-{i}", "Open" if live else "Launch",partial(self.p.open,key))
                html += b(f"widget-logs-{i}","Logs",partial(self.p.show,"logs",key))
                if live and not state.get("interactive"):
                    html += b(f"widget-stop-{i}","Stop",partial(self.p.services.stop_request,[(key,names[key],services.ticket(state))]))
                html += "</div></section>"
        chips = ""
        for key,(plan,pin) in commands.items():
            if pin:
                chips += b(f"quick-{key}",icon("play")+"<span>"+escape(plan.name)+"<small>Review · "
                           +timing(plan)+"</small></span>",partial(self.load,key),"auto-chip")
        return html + ('<div class="auto-chips">'+chips+'</div>' if chips else "")
