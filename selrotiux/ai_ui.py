"""Session chat, sharing review and single-use terminal permissions."""
from datetime import date
from functools import partial
from html import escape
from threading import Event
import time
from . import full_access
from . import ai, ai_context, ai_tools, assisted, assisted_ui, doctor, ai_library, mini
from .launcher import icon

PAGES = {"ai","ai-review","ai-settings","ai-providers","ai-projects","ai-test","ai-permission","ai-result"} | assisted_ui.PAGES
PAGES |= ai_library.PAGES | mini.PAGES
PAGES |= {"ai-models","ai-access","ai-levels"}
ART = """<svg viewBox="0 0 122 112" aria-hidden="true">
<g transform="rotate(-9 60 52)"><rect x="14" y="20" width="94" height="73" rx="31" fill="#243c38"/>
<path d="M38 87v17l22-17" fill="#243c38"/>
<ellipse cx="45" cy="52" rx="5" ry="9" fill="#c2ffdc"/><ellipse cx="76" cy="52" rx="5" ry="9" fill="#c2ffdc"/>
<path d="M53 69q8 8 16 0" stroke="#c2ffdc" stroke-width="4" fill="none" stroke-linecap="round"/></g>
<path d="M95 1Q96 24 119 25Q96 27 95 49Q93 27 71 25Q93 24 95 1" fill="#ffcf4d" stroke="#243c38" stroke-width="2.6" stroke-linejoin="round"/></svg>"""


def block(text):
    return '<div class="ai-text">'+escape(text)+'</div>'


def answer(text):
    # Code is inert text. No rendered links, embedded HTML or command shortcuts.
    parts = text.split(chr(96)*3)
    return "".join(block(s.strip()) if i%2==0 else "<pre>"+escape(s.strip())+"</pre>"
                   for i,s in enumerate(parts) if s.strip())


class Assistant:
    def __init__(self, projects):
        self.p = projects
        self.b = projects.button
        self.db = projects.session.db
        self.config = None
        self.key = self.notice = ""
        self.history = []
        self.origin = "dashboard"
        self.draft = self.context = self.label = ""
        self.follow = False
        self.check_mode = False
        self.install_mode = False
        self.installer = assisted_ui.Installer(self)
        self.library = ai_library.Library(self)
        self.apps = mini.Apps(self)
        self.creation = self.memory = ""
        self.pending = self.latest = None
        self.review_parent = self.settings_parent = "ai"
        self.models = []
        self.model_query = ""
        self.model_offset = 0
        self.hold = None
        self.level = "normal"
        self.task = ""
        self.task_result = None

    def init(self):
        if self.config is None:
            self.config = ai.profile(self.db,ai.preferences(self.db))

    def open(self):
        self.init()
        self.origin = self.p.session.page
        self.p.show("ai")

    def settings(self):
        self.init()
        self.settings_parent = self.p.session.page
        self.p.show("ai-settings")

    def back(self):
        page = self.p.session.page
        if page=="ai-access":
            self.task,self.hold = "",None
            self.level = "normal"
            return self.p.show("ai-levels")
        if page in ai_library.PAGES:
            return self.library.back()
        if page in assisted_ui.PAGES:
            return self.installer.back()
        if page=="ai-permission":
            return self.decline()
        if page=="ai-review":
            self.context = self.draft = self.label = ""
            self.memory = self.creation = ""
        self.p.show({"ai":self.origin,"ai-settings":self.settings_parent,"ai-providers":"ai-settings","ai-models":"ai-settings",
                     "ai-test":"ai-settings","ai-review":self.review_parent,"ai-mini":"ai-apps"}.get(page,"ai"))

    def reset(self):
        self.level = "normal"
        self.task_result = self.hold = None
        self.task = ""
        self.history.clear()
        self.follow = False
        self.pending = self.latest = None
        self.notice = ""

    def configure(self,config):
        previous = self.config
        if self.key and (self.key in config.url or self.key in config.model):
            raise ValueError("Keep your key in the separate API key field.")
        ai.save(self.db,config)
        if config != previous:
            self.models = []
            if (config.provider,config.url)!=(previous.provider,previous.url):
                self.key = ""
            self.reset()
            self.config = config
        self.p.show("ai-settings")

    def choose(self,name):
        self.configure(ai.profile(self.db,name))

    def field(self,name):
        c = self.config
        if name=="key":
            result = self.p.window.prompt("API key · "+c.title,[("ai-secret","Paste your key. Text stays hidden.")])
            if result is not None:
                value = result["ai-secret"]
                if not value or not value.isascii() or not value.isprintable() or " " in value or len(value)>1024:
                    raise ValueError("Enter a valid API key without spaces.")
                self.reset()
                self.key = value
                self.notice = "Key added for this session."
        elif name=="limit":
            result = self.p.window.prompt("Monthly request limit",[("port","0 to pause · maximum 10,000")])
            if result is not None:
                value = result["port"]
                if not value.isdecimal() or len(value)>5 or int(value)>10000:
                    raise ValueError("Enter a whole number from 0 to 10,000.")
                with self.db:
                    self.db.execute("UPDATE ai_limits SET requests=? WHERE id=1",(int(value),))
        else:
            fields = [("model","Model ID")]
            if c.provider in ("custom","local"):
                fields.append(("server","Full chat completions URL"))
            values = self.p.window.prompt("Edit connection",fields,{"model":c.model,"server":c.url})
            if values is not None:
                self.configure(ai.Config(c.provider,values["model"],values.get("server",c.url)).checked(discovery=c.provider=="custom"))

    def get_models(self):
        c,key = self.config,self.key
        c.checked(discovery=True)
        ai.auth(c,key)
        month = ai.reserve(self.db)
        def done(ids):
            ai.record(self.db,month,0)
            self.models = ids
            self.model_query,self.model_offset = "",0
            self.p.show("ai-models")
        self.p.job("Getting models from "+c.title+"…",partial(ai.models,c,key),done)

    def filter_models(self):
        result = self.p.window.prompt("Find a model",[("query","Part of a model ID")],{"query":self.model_query})
        if result is not None:
            self.model_query,self.model_offset = result["query"].strip()[:100],0

    def model_picker(self):
        c,b = self.config,self.b
        ids = [m for m in self.models if self.model_query.casefold() in m.casefold()]
        start = self.model_offset
        span = f"{start+1}–{min(len(ids),start+20)} of {len(ids)}" if ids else "No matches"
        html = "<h1>Choose a model</h1><small>"+escape(c.title)+" · "+span+" · Some models may not support chat.</small>"
        html += b("search-model",icon("search")+escape(self.model_query or "Search model IDs"),self.filter_models,"secondary")
        if self.model_query:
            html += b("all-models","Show all",self.clear_filter)
        html += b("manual-model","Enter model ID manually",partial(self.field,"model"))
        for delta,label in ((-20,"Previous"),(20,"Next")):
            if 0<=start+delta<len(ids):
                html += b("models-"+label.lower(),label,partial(setattr,self,"model_offset",start+delta),"secondary")
        for i,name in enumerate(ids[start:start+20]):
            html += b("model-"+str(i),"<span>"+escape(name)+"</span>"+icon("star" if name==c.model else "next"),
                      partial(self.configure,ai.Config(c.provider,name,c.url)),"option")
        return html

    def clear_filter(self):
        self.model_query,self.model_offset = "",0

    def forget(self):
        self.key = ""
        self.reset()
        self.notice = "Session key and conversation cleared."

    def write(self, edit=False, check=False):
        title = "Terminal check" if check or (edit and self.check_mode) else "Ask Selroti AI"
        hint = "Try “Which Python version do I have?”" if check else "Leave out secrets and private details."
        result = self.p.window.prompt(title,[("content",hint)],
                                      self.draft if edit else "")
        if result is None:
            return
        text = result["content"].strip()
        if not 1<=len(text)<=4000:
            raise ValueError("Enter a question up to 4,000 characters.")
        if not edit:
            self.prepare("", "", text, follow=bool(self.history))
            self.check_mode = check
        else:
            self.draft = ai.redact(text,self.key)

    def levels(self):
        html = "<h1>AI access</h1><p>Choose how AI handles your next task. Access returns to Normal when it ends.</p>"
        for level,glyph,title,note in (
            ("normal","chat","Normal","Ask a question or review a read-only check."),
            ("limited","shield","Full access · Limited","Hold 3 seconds. Approve each command. Up to 8 commands, 5 minutes each."),
            ("unrestricted","terminal","Full access · Unrestricted","Hold 5 seconds. No command approvals, time limit or request cap.")):
            if level!="normal" and getattr(self.p.session,"browser",False):
                note = note.split(". ",1)[1] if getattr(self.p.session,"full_control",False) else "On your phone · "+note
            fn = self.back if level=="normal" else partial(self.full_task,level)
            html += self.b("level-"+level,icon(glyph)+"<span>"+title+"<small>"+note+"</small></span>"+icon("next"),fn,"access-choice "+level)
        return html

    def full_task(self,level,edit=False):
        if not self.ready():
            self.settings()
            self.notice = "Connect a model first, then return to AI access."
            return
        result = self.p.window.prompt("Full access task",[("content","Specify the task, destination and limits.")],
                                      self.task if edit else "")
        if result is None:
            return
        text = result["content"].strip()
        if not 1<=len(text)<=4000:
            raise ValueError("Describe one task in up to 4,000 characters.")
        self.task = ai.redact(text,self.key)
        self.level = level
        self.p.show("ai-access")

    def access_page(self):
        self.hold = None
        limited = self.level=="limited"
        seconds = full_access.HOLDS[self.level]
        mode = "Limited" if limited else "Unrestricted"
        html = '<h1>Full access · '+mode+'</h1><div class="ai-risk '+("butter" if limited else "peach")+'">'+icon("shield")
        html += ('<div><strong>Any Termux command</strong><br>AI can read, delete or upload files and install software, even in Strict mode. Files locks do not apply.</div></div>'
                 '<div class="row"><h2>One task</h2>'+self.b("edit-task","Edit",partial(self.full_task,self.level,True))+'</div>'+block(self.task))
        terms = ("Approve each command. Up to 8 commands, 5 minutes each. Up to 9 paid requests within your monthly cap." if limited else
                 "No more approvals. No command or time limit. This task overrides your monthly request cap, even at zero. Charges can keep growing.")
        html += ('<p><strong>'+terms+'</strong></p><p>'+self.connection()+' receives this task and recent command output. Secrets may be exposed.</p>'
                 '<small>Stop or leave the app to end access. Changes and detached processes may persist.</small>')
        html += self.b("cancel-access","Cancel",self.back,"secondary")
        if getattr(self.p.session,"browser",False):
            if getattr(self.p.session,"full_control",False):
                return html + self.b("run-ai-task","Run "+mode.lower()+" task",self.run_desktop,"primary")
            return html + self.b("ask-phone","Request approval on phone",self.ask_phone,"primary")
        html += (f'<button id="grant-access" data-seconds="{seconds}" type="button" hidden><span>Hold {seconds} seconds · {mode}</span></button>'
                 '<small id="grant-hint">Full access requires WebView JavaScript.</small>')
        return html

    def arm(self,token):
        w = self.p.window
        if (self.p.session.page=="ai-access" and self.task and w.foreground and self.p.session.javascript
                and w.display.ready and w.display.frame and token==w.display.frame.token):
            self.hold = (self.p.session.prefix,self.task,self.config,self.level,time.monotonic())

    def grant(self):
        hold,self.hold = self.hold,None
        w = self.p.window
        seconds = full_access.HOLDS.get(self.level)
        if (not hold or self.p.session.page!="ai-access" or not w.foreground or not self.ready()
                or not seconds or hold[:4]!=(self.p.session.prefix,self.task,self.config,self.level)
                or not seconds<=time.monotonic()-hold[4]<=seconds+3):
            raise ValueError("No access granted. Hold continuously until the task starts.")
        self.start_task()

    def run_desktop(self):
        s = self.p.session
        if (not getattr(s,"browser",False) or not getattr(s,"full_control",False)
                or s.page!="ai-access" or not self.task or not self.ready()
                or self.level not in full_access.HOLDS):
            raise ValueError("Open the task in a full control session.")
        self.p.window.check()
        self.start_task()

    def ask_phone(self):
        w = self.p.window
        if not (getattr(self.p.session,"browser",False) and self.p.session.page=="ai-access"
                and self.task and self.ready() and self.level in full_access.HOLDS):
            raise ValueError("Review a task first.")
        if not w.ask_ai(self.task,self.config,self.level):
            self.back()
            self.p.error = "Request declined, canceled or expired. No AI task started."
            return
        self.start_task()

    def start_task(self):
        w = self.p.window
        db = self.db.execute("PRAGMA database_list").fetchone()[2]
        question,self.task = self.task,""
        stop = Event()
        approval = full_access.Approval() if self.level=="limited" else None
        def done(result):
            self.reset()
            reply,self.task_result = result
            self.history.append((question,reply))
            self.p.show("ai")
        self.p.show("ai")
        task = partial(full_access.run,db,self.config,self.key,question,stop,level=self.level,approval=approval)
        label = self.level.title()+" · "+self.config.title
        if getattr(self.p.session,"browser",False):
            self.p.message = label
            try:
                w.submit(task,done,cancel=stop,approval=approval)
            finally:
                self.level = "normal"
            return
        self.p.job(label,task,done)
        w.status.cancel = stop
        w.status.approval = approval
        w.work_hint = False
        w.busy_due = 0

    def create(self,kind):
        title,hint = ("Create a mini-app","Try “Track water and daily habits”") if kind=="mini" else ("Plan a setup task","Try “Set up Python and Git in Ubuntu”")
        result = self.p.window.prompt(title,[("content",hint)])
        if result is None:
            return
        text = result["content"].strip()
        if not 1<=len(text)<=4000:
            raise ValueError("Use 1 to 4,000 characters.")
        self.prepare("","",text)
        self.creation = kind

    def prepare(self,label,context,question,follow=False):
        self.init()
        page = self.p.session.page
        if page not in PAGES:
            self.origin = page
        self.review_parent = page
        self.check_mode = False
        self.install_mode = False
        self.creation = self.memory = ""
        self.label,self.context = label,context
        self.draft = ai.redact(question,self.key)
        self.follow = follow
        self.p.show("ai-review")

    def device(self):
        self.p.job("Checking this phone…",ai_context.device,
                   lambda note:self.prepare("This phone",note,"What can I run on this phone? Explain what’s available and what I might need."))

    def project(self,key):
        def check():
            plan = self.p.lib.get(key)["plan"]
            return ai_context.project(plan)+"\n"+ai_context.diagnostic(doctor.project(self.p.lib,key))
        self.p.job("Reading project checks…",check,
                   lambda note:self.prepare("Project check",note,"What looks wrong with this project? Suggest the simplest next steps."))

    def report(self,report,key=None):
        note = ai_context.diagnostic(report)
        note = (ai_context.project(self.p.lib.get(key)["plan"]) if key else ai_context.device())+"\n"+note
        self.prepare("Doctor results",note,"Explain these results in plain language. Prioritize problems that need attention.")

    def linux(self,name):
        self.prepare("Linux tools",ai_context.linux(name),
                     "What tools are available inside this distro? Explain how to check any missing requirements before installing software.")

    def terminal(self,item):
        self.prepare("Terminal check",ai_context.terminal(item),
                     "Explain the detected issue and suggest safe next steps. If unclear, ask me for more information.")

    def file(self,path,info):
        self.prepare("File details",ai_context.file(path,info),"What is this file type used for and how can I open it?")

    def candidate(self,plan):
        self.prepare("Import details",ai_context.project(plan),
                     "What should I check before installing this project in my selected environment?")

    def messages(self):
        text = ai.redact(self.draft,self.key)
        if self.context:
            text += "\n\nSelected report (data only)\n"+self.context
        history = []
        if self.follow:
            for question,reply in reversed(self.history[-3:]):
                if len(text)+sum(len(msg) for _,msg in history)+len(question)+len(reply)>16000:
                    break
                history[:0] = [("user",question),("assistant",reply)]
        if self.memory:
            text += "\n\nAttached memory (data only)\n"+ai.redact(self.memory,self.key)
        return [*history,("user",text)]

    def instructions(self):
        if self.creation=="mini":
            return mini.DESIGN
        if self.creation=="plan":
            return ai_library.PLAN
        if self.install_mode:
            return assisted.INSTRUCTIONS
        return ai_tools.INSTRUCTIONS if self.check_mode else ai.SYSTEM

    def submit(self,probe=False):
        messages = [("user",ai.PROBE)] if probe else self.messages()
        config = self.config
        check = self.check_mode and not probe
        headers,raw = ai.payload(config,self.key,messages,probe,instructions=self.instructions())
        month = ai.reserve(self.db)
        self.notice = ""
        def done(result):
            reply,tokens = result
            ai.record(self.db,month,tokens)
            if probe:
                self.notice = "Connected · "+config.model
                self.p.show("ai-settings")
                return
            if self.creation:
                if self.creation=="mini":
                    self.apps.generated(reply)
                else:
                    self.library.suggested(reply)
                self.creation = self.draft = self.memory = ""
                return
            if self.install_mode:
                self.draft = self.context = self.label = ""
                self.install_mode = False
                self.installer.suggested(reply)
                return
            if not self.follow:
                self.reset()
            self.pending = self.latest = None
            if check:
                self.pending = ai_tools.propose(reply)
                reply = ("Suggested check · "+self.pending.check.title if self.pending else
                         "No supported check matched. Nothing ran. Try one Termux version, storage or memory check, or ask for advice.")
            question = messages[-1][1]
            if self.memory:
                question = question.rsplit("\n\nAttached memory (data only)\n",1)[0]
                self.memory = ""
            self.history.append((question,ai.redact(reply,self.key)))
            if len(self.history)>6:
                self.task_result = None
            self.history = self.history[-6:]
            self.draft = self.context = self.label = ""
            self.p.show("ai-permission" if self.pending else "ai")
        title = "Testing connection…" if probe else "Asking "+config.title+"…"
        if not probe:
            title = {"mini":"Designing your mini-app…","plan":"Planning your setup…"}.get(self.creation,title)
            if self.install_mode or check:
                title = "Choosing a tool…" if self.install_mode else "Preparing a terminal check…"
        self.p.job(title,partial(ai.request,config,headers,raw),done)

    def decline(self):
        if self.pending:
            self.history[-1] = (self.history[-1][0],self.pending.check.title+" · Nothing ran.")
        self.pending = None
        self.p.show("ai")

    def approve(self,plan):
        if (self.p.session.page!="ai-permission" or self.pending is not plan or
                not plan.identity or not getattr(self.p.window,"foreground",True)):
            raise ValueError("This permission is no longer available.")
        self.pending = None
        self.p.show("ai")
        def done(result):
            result = ai_tools.Result(result.status,ai.redact(result.output,self.key),result.success)
            self.latest = (plan,result)
            self.history[-1] = (self.history[-1][0],plan.check.title+" · "+result.status+" · No output sent.")
            self.p.show("ai-result")
        self.p.job("Checking "+plan.check.title+"…",partial(ai_tools.run,plan),done)

    def permission(self):
        plan,b = self.pending,self.b
        item = plan.check
        html = '<h1>Allow this check?</h1><small>Suggested by '+self.connection()+'</small>'
        html += '<div class="ai-terminal">'+icon("terminal")+'<strong>'+escape(item.title)+'</strong><pre>'+escape(item.command)+'</pre></div>'
        html += '<div class="ai-risk '+("butter" if item.private else "mint")+'">'+icon("shield")
        html += '<div><strong>'+("Private information" if item.private else "Low risk")+'</strong><br>'+escape(item.disclosure)+'</div></div>'
        html += '<p>Runs once in Termux, outside projects and Linux containers. Read-only. No results sent to AI.</p>'
        html += '<details><summary>Command details</summary><small>Folder · '+escape(str(ai_tools.BIN.parent))+'</small>'
        html += '<pre>'+escape(str(ai_tools.BIN / item.command))+'</pre><small>Permission expires in 2 minutes. Stops after 6 seconds or 8 KiB of output.</small></details>'
        if plan.identity:
            html += b("allow-once","Allow once",partial(self.approve,plan),"primary")
        else:
            html += '<p role="alert">Tool unavailable in Termux. Check Packages. Nothing will run.</p>'
            if plan.name in assisted.TOOLS:
                html += b("setup-missing","Find "+escape(assisted.TOOLS[plan.name].title),partial(self.missing,plan.name),"primary")
        return html+b("deny","Don’t run" if plan.identity else "Back to chat",self.decline,"secondary")

    def missing(self,name):
        self.decline()
        self.installer.open(key=name)

    def result_page(self):
        plan,result = self.latest
        html = '<h1>'+escape(plan.check.title)+'</h1>'
        html += '<div class="ai-terminal">'+icon("terminal")+'<strong>Termux</strong><pre>$ '+escape(plan.check.command)+'</pre>'
        if result.output:
            html += '<pre>'+escape(result.output)+'</pre>'
        html += '</div><div class="ai-risk '+("mint" if result.success else "butter")+'">'+icon("shield")+escape(result.status)+'</div>'
        html += '<p>Kept on this phone. Review what to share before asking AI.</p>'
        if plan.name=="processes":
            html += '<small>Process names and IDs are excluded from the summary.</small>'
        html += self.b("explain-check","Review for AI",partial(self.prepare,"Terminal result",ai_tools.summary(plan,result),
                       "Explain this Termux check and suggest the next step in plain language."),"primary")
        return html+self.b("close-check","Back to chat",self.back,"secondary")

    def option(self,action,title,note,fn,glyph="out"):
        return self.b(action,"<span>"+escape(title)+"<small>"+escape(note)+"</small></span>"+icon(glyph),fn,"option")

    def ready(self):
        return bool(self.config.model and self.config.url and (self.key or self.config.provider in ("local","custom")))

    def connection(self):
        return escape(self.config.title+" · "+(self.config.model or "Choose a model"))


    def settings_page(self):
        c,b = self.config,self.b
        limit,count,tokens,unknown = ai.usage(self.db,date.today().isoformat()[:7])
        html = "<h1>AI settings</h1>"
        if self.notice:
            html += '<div class="ai-note" role="status">'+escape(self.notice)+'</div>'
        html += self.option("providers","Provider",c.title,partial(self.p.show,"ai-providers"))
        html += self.option("model","Model ID and server" if c.provider in ("local","custom") else "Model ID",c.model or "Enter manually or set up a server",partial(self.field,"model"),"edit-file")
        if c.url:
            html += '<small class="ai-url">'+escape(c.url)+'</small>'
            status = "Added for this session" if self.key else "Optional" if c.provider in ("custom","local") else "Required"
            html += self.option("key","API key",status,partial(self.field,"key"),"shield")
            html += self.option("get-model","Get models","Fetch IDs from "+c.title+" · 1 request",self.get_models,"list")
            if self.key:
                html += b("forget","Forget key and clear chat",self.forget,"secondary")
        if self.ready():
            html += b("test","Test connection",partial(self.p.show,"ai-test"),"primary")
        html += '<p class="ai-caption">Keys stay in memory until exit. Changing provider or server clears the key. Switching models clears chat.</p>'
        html += '<div class="ai-usage"><strong>'+str(count)+" / "+str(limit)+"</strong> requests this month"
        html += "<small>"+f"{tokens:,} tokens reported · {unknown} requests without usage data"+"</small></div>"
        html += self.option("limit","Monthly request limit","Includes tests and failed attempts",partial(self.field,"limit"),"settings")
        html += self.option("memories","Memory","Manage saved preferences",self.library.open_memory,"star")
        html += '<small>Across all providers on this device. Your provider sets prices. This limit does not cap charges.</small>'
        return html

    def review(self,probe):
        c,b = self.config,self.b
        html = "<h1>"+("Test connection?" if probe else "Review request" if self.check_mode or self.install_mode else "Review question")+"</h1>"
        html += '<div class="ai-to">'+icon("web")+"<span>"+self.connection()+"<small>"+escape(c.url)+"</small></span></div>"
        if probe:
            html += "<p>Send only this short test. Your provider may charge for it.</p>"+block(ai.PROBE)
        else:
            html += '<div class="row"><h2>Question</h2>'+b("edit","Edit",partial(self.write,True))+'</div>'+block(ai.redact(self.draft,self.key))
            if self.context:
                html += '<div class="row"><h2>'+escape(self.label)+'</h2>'+b("detach","Remove",partial(setattr,self,"context",""))+'</div>'
                html += '<div class="ai-data">'+block(self.context)+'</div>'
            if self.history and not self.install_mode and not self.creation:
                previous = self.messages()[:-1]
                if previous:
                    html += "<details><summary>Earlier messages included ("+str(len(previous))+")</summary>"
                    for role,text in previous:
                        html += "<strong>"+("You" if role=="user" else "Assistant")+"</strong>"+block(text)
                    html += "</details>"
                    html += b("omit","Remove earlier messages",partial(setattr,self,"follow",False))
                else:
                    html += "<small>This starts a new conversation.</small>"
            if self.memory:
                html += '<div class="row"><h2>Memory</h2>'+b("detach-memory","Remove",partial(setattr,self,"memory",""))+'</div>'+block(ai.redact(self.memory,self.key))
            elif not self.install_mode and self.library.store.rows("note"):
                html += b("attach-memory","Attach one memory",partial(self.p.show,"ai-notes"),"secondary")
            if self.creation:
                html += "<p>"+("AI designs a local preview. Save only what you want to keep." if self.creation=="mini" else
                               "AI can suggest up to six tools. Review the plan and choose the destination before anything runs.")+"</p>"
            elif self.install_mode:
                html += '<p>AI can suggest one tool from the list. You choose the destination and approve any changes separately.</p>'
            else:
                html += self.option("check-mode","Terminal check" if self.check_mode else "Advice only",
                                    "Switch to advice only" if self.check_mode else "Switch to a terminal check",
                                    partial(setattr,self,"check_mode",not self.check_mode),"terminal" if self.check_mode else "chat")
            if self.check_mode:
                html += '<p>AI can suggest one read-only Termux command. You decide whether to run it.</p>'
                html += '<details><summary>Supported checks</summary>'+block(" · ".join(c.title for c in ai_tools.CHECKS.values()))+'</details>'
            html += '<details><summary>Assistant instructions</summary>'+block(self.instructions())+'</details>'
            html += '<small>Review for private details. Your provider may store messages or charge for use.</small>'
        if self.ready():
            label = "Suggest a tool" if self.install_mode else "Suggest a check" if self.check_mode else "Send question"
            label = {"mini":"Generate preview","plan":"Suggest tools"}.get(self.creation,label)
            html += b("send-test" if probe else "send","Send test" if probe else label,partial(self.submit,probe),"primary")
        else:
            html += b("configure","Set up AI to send",self.settings,"primary")
        return html + b("cancel-ai","Cancel",self.back,"secondary")

    def picker(self):
        items = self.p.lib.items()
        html = "<h1>Choose a project</h1><p>Review a summary before sharing. Names, files and raw logs stay here.</p>"
        if not items:
            return html+"<p>Import a project in Projects to check it here.</p>"
        for i,item in enumerate(items[self.offset:self.offset+20]):
            html += self.b(f"ai-pick-{i}",icon("folder")+escape(item["name"])+icon("out"),
                           partial(self.project,item["id"]),"option")
        for delta,title in [(-20,"Previous"),(20,"Next")]:
            if 0<=self.offset+delta<len(items):
                html += self.b(title.lower(),title,partial(setattr,self,"offset",self.offset+delta),"secondary")
        return html

    def page(self,page):
        b = self.b
        if page in ai_library.PAGES:
            return self.library.page(page)
        if page in mini.PAGES:
            return self.apps.page(page)
        if page in assisted_ui.PAGES:
            return self.installer.page(page)
        if page=="ai-permission":
            return self.permission()
        if page=="ai-result":
            return self.result_page()
        if page in ("ai-review","ai-test"):
            return self.review(page=="ai-test")
        if page=="ai-settings":
            return self.settings_page()
        if page=="ai-models":
            return self.model_picker()
        if page=="ai-access":
            return self.access_page()
        if page=="ai-levels":
            return self.levels()
        if page=="ai-projects":
            return self.picker()
        if page=="ai-providers":
            html = "<h1>Choose provider</h1><p>Use your own account or a compatible model server. Switching providers clears your key and chat.</p>"
            for name,spec in ai.PROVIDERS.items():
                note = {"custom":"HTTPS · OpenAI-compatible","local":"On this phone · OpenAI-compatible"}.get(name,"API key required")
                html += self.option("provider-"+name,spec.title,note,partial(self.choose,name),
                                    "star" if name==self.config.provider else "out")
            return html
        self.offset = 0
        html = '<div class="row"><h1>Selroti AI</h1>'+b("ai-settings",icon("settings","AI settings"),self.settings,"tool sun-edit")+"</div>"
        html += b("full-access",icon("shield")+"AI access <strong>Normal</strong>"+icon("next"),partial(self.p.show,"ai-levels"),"access-current")
        shortcuts = '<div class="ai-companions">'+b("tasks",icon("layers")+"Setup tasks",self.library.tasks,"mint")
        shortcuts += b("apps",icon("grid")+"Mini-apps",partial(self.p.show,"ai-apps"),"lilac")
        shortcuts += b("memories",icon("star")+"Memory",self.library.open_memory,"butter")+"</div>"
        if self.history:
            html += '<div class="row"><small>'+self.connection()+'</small>'+b("new-chat","New chat",self.reset)+"</div>"
            if self.installer.report and self.installer.report.problem:
                html += b("resume-setup",icon("layers")+"Return to setup help",partial(self.p.show,"ai-install"),"secondary")
            for i,(question,reply) in enumerate(self.history):
                if i<len(self.history)-1:
                    title = question.splitlines()[0]
                    html += "<details><summary>"+escape(title[:36])+("…" if len(title)>36 else "")+"</summary>"
                prompt,_,report = question.partition("\n\nSelected report (data only)\n")
                attachment = "<details><summary>Shared summary</summary>"+block(report)+"</details>" if report else ""
                html += '<div class="ai-you">'+block(prompt)+attachment+'</div><div class="ai-answer">'+answer(reply)+'</div>'
                if i==0 and self.task_result is not None:
                    count = getattr(self.task_result,"total",len(self.task_result))
                    html += '<div class="ai-note">'+icon("shield")+' Full access ended · '+str(count)+(' shell call' if count==1 else ' shell calls')+'</div>'
                    if count>len(self.task_result):
                        html += '<small>Showing the last 32 commands.</small>'
                    for number,(command,result) in enumerate(self.task_result,count-len(self.task_result)+1):
                        html += ('<details><summary>Command '+str(number)+' · '+escape(result.splitlines()[0])+'</summary>'
                                 '<div class="ai-terminal"><pre>$ '+escape(command)+'\n'+escape(result)+'</pre></div></details>')
                if i<len(self.history)-1:
                    html += "</details>"
            if self.latest:
                html += self.option("last-check","View terminal result",self.latest[0].check.title,partial(self.p.show,"ai-result"),"terminal")
            html += '<small>Check important advice. Last six replies kept until exit.</small>'
        else:
            html += '<div class="ai-hero"><div><h2>How can I help?</h2><span>Ask about your phone, an error or a project.</span></div>'+ART+'</div>'
            html += self.option("connection",self.config.title if self.ready() else "Connect a provider",
                                self.config.model if self.ready() else "Use an API key or local AI",self.settings)
            html += '<h2 class="section-title">Check on this device</h2><div class="ai-grid">'
            html += b("device",icon("chip")+"This phone<small>Storage and tools</small>",self.device,"mint")
            html += b("project",icon("folder")+"Project<small>Find problems</small>",partial(self.p.show,"ai-projects"),"butter")+"</div>"
        if self.history:
            html += shortcuts
        html += self.option("guided-setup","Install a tool","Find missing software or fix a setup issue",self.installer.open,"layers")
        html += self.option("terminal-check","Terminal check","Review one command before it runs",partial(self.write,check=True),"terminal")
        if not self.history:
            html += '<h2 class="section-title">Your AI tools</h2>'+shortcuts
            html += '<div class="ai-privacy">'+icon("shield")+'<small>Advice is read-only. Choose AI access above for command tasks.</small></div>'
        return html+'<div class="ai-compose">'+b("write",icon("chat")+("Ask a follow-up" if self.history else "Ask a question")+icon("up"),self.write,"primary")+"</div>"
