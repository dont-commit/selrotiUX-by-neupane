"""Review and manage opt-in Android schedules from the command library."""
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from html import escape
import shlex
import time

from .launcher import icon
from .scheduler import MODES, PERIODS, LIMIT, Rule, Scheduler, approved, stamp

PAGES = {"schedules","schedule","schedule-review","schedule-history"}


class Schedules:
    def __init__(self, library):
        self.lib = library
        self.p = library.p
        self.b = self.p.button
        self.engine = Scheduler(library.store,self.p.files.access)
        self.message = ""

    def hub(self,origin="commands"):
        self.origin = origin
        self.message = ""
        self.p.show("schedules")

    def back(self):
        self.message = ""
        dest = {"schedules":getattr(self,"origin","commands"),"schedule-review":"schedule","schedule-history":"schedules"}
        self.p.show(dest.get(self.p.session.page,getattr(self,"parent","commands")))

    def edit(self,key):
        if self.p.session.page == "routine" and self.lib.plan != self.lib.original:
            raise ValueError("Save changes or reopen the saved version before scheduling.")
        saved = self.lib.store.all().get(key)
        if not saved:
            raise ValueError("Routine removed. Reopen the library.")
        self.parent = self.p.session.page
        self.key,self.plan = key,saved[0]
        self.row = self.engine.rows().get(key)
        default = datetime.now()+timedelta(hours=1)
        self.rule = self.row[0] if self.row else Rule(clock=default.strftime("%H:%M"),date=default.strftime("%Y-%m-%d"))
        if self.rule.mode=="once" and self.row[2] in ("finished","interrupted"):
            self.rule = replace(self.rule,clock=default.strftime("%H:%M"),date=default.strftime("%Y-%m-%d"))
        self.message = ""
        self.p.show("schedule")

    def change(self,**values):
        self.message = ""
        self.rule = replace(self.rule,**values)

    def when(self):
        fields = [("time","Local time · HH:MM")]
        if self.rule.mode in ("once","weekly"):
            fields.append(("date","First date · YYYY-MM-DD"))
        values = self.p.window.prompt("Leave blank to keep current values",fields)
        if values is not None:
            candidate = replace(self.rule,clock=values["time"] or self.rule.clock,date=values.get("date") or self.rule.date)
            candidate.next(time.time())
            self.rule = candidate

    def review(self):
        if self.plan.delay + (self.plan.count-1)*self.plan.gap >= LIMIT:
            raise ValueError("Shorten the routine timers to fit a ten-minute background run.")
        self.target = self.rule.next(time.time())
        self.prepared = self.plan.prepare(self.p.files.access)
        self.p.show("schedule-review")

    def done(self,message):
        self.message = message
        self.p.show("schedules")

    def enable(self):
        rev = self.row[3] if self.row else None
        task = partial(self.engine.enable,self.key,self.plan,self.rule,approved(self.plan,self.prepared),rev,self.target)
        self.p.job("Registering with Android…",task,self.done)

    def disable(self,remove=False):
        self.p.job("Updating schedule…",partial(self.engine.disable,self.key,self.row[3],remove),self.done)

    def page(self,page):
        if page == "schedules":
            return self.listing()
        if page == "schedule-history":
            html = "<h1>Run history</h1><p>Latest 25 background runs. Command output stays off disk.</p>"
            html += self.b("refresh-history",icon("refresh")+"Refresh",partial(self.p.show,page),"secondary")
            history = self.engine.history()
            for name,start,end,result in history:
                elapsed = f" · {max(0,end-start)}s" if end else ""
                html += ('<div class="schedule-record"><b>'+escape(name)+'</b><small>'+stamp(start)+elapsed+
                         '</small><span>'+escape(result)+'</span></div>')
            return html if history else html+"<p>No runs yet.</p>"
        if page == "schedule-review":
            return self.confirmation()
        return self.editor()

    def listing(self):
        rows = self.engine.rows()
        saved = self.lib.store.all()
        count = sum(row[2]=="active" for row in rows.values())
        html = "<h1>Schedules</h1>"
        if self.message:
            html += '<p role="status">'+escape(self.message)+'</p>'
        last = self.engine.last_check()
        detail = ("Last check · "+stamp(last)) if last else "Checks about every 15 minutes when enabled, even with SelrotiUX closed."
        html += ('<div class="auto-banner"><div class="auto-mark">'+icon("clock")+'</div><div><h2>'
                 +str(count)+' active</h2><small>'+detail+'</small></div></div>')
        html += self.b("history-runs",icon("versions")+"Run history"+icon("out"),partial(self.p.show,"schedule-history"),"option")
        if not saved:
            html += '<p>Save a routine in Command library to schedule it here.</p>'
            html += self.b("return-library","Command library",partial(self.lib.open,getattr(self.lib,"origin","dashboard")),"secondary")
        for active in (True,False):
            keys = [key for key in saved if (key in rows)==active]
            if keys:
                html += '<h2 class="section-title">'+("Scheduled routines" if active else "Add a schedule")+'</h2>'
            for key in keys:
                label = "Choose when to run"
                if active:
                    rule,due,state,_ = rows[key]
                    label = ("Once" if rule.mode=="once" else rule.label())+" · "+(stamp(due) if due else ("Running" if state=="active" else state.title()))
                html += self.lib.entry(f"schedule-{key}",saved[key][0].name,label,"clock" if active else "plus",
                                       "mint" if active else "butter",partial(self.edit,key))
        html += '<section><h2>Android scheduler</h2><p>Requires Termux:API. Check and restore the Android job if scheduled runs stop. Low battery and Android restrictions can delay runs.</p>'
        html += self.b("sync-job","Check scheduler",lambda: self.p.job("Checking Android…",self.engine.sync,self.done),"secondary")
        return html+"</section>"

    def choices(self,field,items):
        html = '<div class="auto-picks">'
        for key,title in items.items():
            html += self.b(f"set-{field}-{key}",title,partial(self.change,**{field:key}),
                           "selected" if key==getattr(self.rule,field) else "")
        return html+"</div>"

    def editor(self):
        html = '<small>Background schedule</small><h1>'+escape(self.plan.name)+'</h1>'
        if self.row:
            rule,due,state,_ = self.row
            html += '<p>'+state.title()+' · '+rule.label()+("<br>Next target · "+stamp(due) if due else "")+"</p>"
            if state=="active":
                html += self.b("pause-schedule","Pause schedule",self.disable,"secondary")
        html += '<div class="auto-timer"><h2>Repeat</h2>'+self.choices("mode",MODES)
        if self.rule.mode=="interval":
            html += '<h2>Every</h2>'+self.choices("minutes",PERIODS)
        else:
            html += self.b("set-clock",icon("clock")+self.rule.label()+icon("out"),self.when,"option")
        html += "</div><p>Target times are approximate. Missed runs are combined into one at the next available check.</p>"
        html += self.b("schedule-review","Review schedule",self.review,"primary")
        if self.row:
            html += self.b("remove-schedule","Remove schedule",partial(self.disable,True),"secondary")
            html += "<small>Pausing or removing requests cancellation of a running background step. The saved routine stays in your library.</small>"
        return html

    def confirmation(self):
        plan = self.plan
        lines = "\n".join(shlex.join(step) for step in self.prepared[2])
        html = ('<h1>Allow unattended runs?</h1><div class="auto-timer"><h2>'+escape(plan.name)+'</h2>'
                +self.rule.label()+'<br>Next target · '+stamp(self.target)
                +f'<br>Delay {plan.delay}s · '+(f'{plan.count} runs · {plan.gap}s apart' if plan.count>1 else '1 run')+'</div>')
        html += '<small>Working folder</small><pre>'+escape(plan.folder)+'</pre><small>Commands</small><pre>'+escape(lines)+'</pre>'
        html += ("<p>Android may run these commands with Termux permissions after you close SelrotiUX or restart the phone. They can change files. Scripts are read at run time.</p>"
                 "<p>No input prompts. Ten minutes maximum per scheduled run. Run history records status without command output. This replaces any previous schedule for this routine.</p>")
        return html+self.b("enable-schedule","Enable schedule",self.enable,"primary")+self.b("cancel-schedule","Cancel",self.back,"secondary")
