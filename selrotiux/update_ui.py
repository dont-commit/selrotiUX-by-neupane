"""System updates use the launcher's native routes, jobs and progress view."""
from datetime import datetime
from functools import partial
from html import escape
from pathlib import Path

from . import __version__, progress, updater
from .launcher import icon


def stamp(seconds):
    return datetime.fromtimestamp(seconds).strftime("%d %b · %H:%M")


def banner(projects):
    if not (updater.ROOT/".updates/state.json").is_file():
        return ""
    try:
        m = updater.Manager()
        prefs, info, state = m.prefs(),m.info(),m.load()
        v = info.get("version")
        if not prefs["notify"]:
            return ""
        if state["events"] and state["events"][0]["message"].startswith("Startup failed"):
            label = "Previous version restored · View details"
        elif v and v!=prefs.get("skip") and v not in state["blocked"] and updater.version(v)>updater.version(__version__):
            label = "Update available · "+v
        else:
            return ""
    except (OSError,ValueError,KeyError):
        return ""
    return projects.button("see-update",icon("versions")+escape(label),
                           partial(projects.tools.open,"updates"),"secondary")


class Updates:
    def __init__(self, tools):
        self.tools = tools
        self.p = tools.p
        self.m = updater.Manager(report=progress.step)

    def check(self):
        self.p.job("Checking for updates",self.m.check,lambda meta:self.tools.report(
            "New stable release available." if updater.version(meta["version"])>updater.version(__version__)
            else "You’re up to date."))

    def download(self, info):
        self.p.job("Downloading selrotiUX",partial(self.m.download,info),
                   lambda v:self.tools.report("Verified "+v+". Ready to install."))

    def offline(self):
        answer = self.p.window.prompt("Install from a file",[("path","Full path to a signed .sux file")])
        if not answer:
            return
        path = Path(answer["path"].strip()).expanduser()
        def load():
            if not path.is_absolute() or not path.is_file() or path.suffix!=".sux":
                raise ValueError("Enter the full path to a signed .sux file.")
            with path.open("rb") as stream:
                return self.m.stage(stream.read(updater.LIMIT+updater.MANIFEST+1))
        self.p.job("Checking offline update",load,lambda v:self.tools.report("Verified "+v+". Ready to install."))

    def apply(self,v,rollback=False):
        if any(not t.closed.is_set() for t in self.p.terminals.items):
            raise ValueError("Close active terminal sessions before restarting.")
        def restart(_):
            self.p.session.restart = True
        self.p.job("Restoring "+v if rollback else "Installing "+v,partial(self.m.switch,v,rollback),restart)

    def setting(self,name,value):
        self.m.set(name,value)
        self.tools.report("Preferences saved.")

    def page(self):
        b = self.p.button
        m = self.m
        if not m.state.exists():
            return ("<h1>System updates</h1><p>This copy is running from source. Use the official installer "
                    "once to enable signed updates and rollback.</p>"+b("release-page","Open releases",
                    partial(self.tools.browser,updater.RELEASES),"primary"))
        info, prefs, state = m.info(),m.prefs(),m.load()
        v = info.get("version")
        available = v and updater.version(v)>updater.version(__version__)
        pending = state.get("pending")
        title = "Ready to install" if pending else "Update available" if available else "Up to date" if v else "Check for updates"
        html = ('<h1>System updates</h1><section class="release-card"><div class="release-mark">'+icon("versions")+
                '</div><strong>'+title+'</strong><span>selrotiUX '+__version__+' · Stable</span><small>'+
                ("Checked "+stamp(info["checked"]) if v else "No checks yet")+'</small></section>')
        if available:
            html += ("<h2>Version "+v+"</h2><small>"+f'{info["size"]/1024:.0f} KiB · Automatic backup'+
                     "</small><p class='release-notes'>"+escape(info["notes"])+"</p>")
            if v in state["blocked"]:
                html += "<p>Automatic installation paused for this version after a rollback.</p>"
            if not pending or pending["version"]!=v:
                html += b("download-update","Download "+v,partial(self.download,info),"primary")
            skipped = prefs.get("skip")==v
            html += b("skip-release","Allow this version" if skipped else "Skip this version",
                      partial(self.setting,"skip","" if skipped else v),"secondary")
        if pending:
            target = pending["version"]
            html += '<section class="release-ready"><h2>'+target+' · Verified</h2><p>Save your edits and stop projects first. Your files and settings stay in place.</p>'
            html += b("install-update","Install and restart",partial(self.apply,target),"primary")
            html += b("next-update","Cancel next launch" if state.get("next") else "Install on next launch",
                      partial(self.m.queue,None if state.get("next") else target),"secondary")+"</section>"
        html += b("check",icon("refresh")+"Check again" if v else "Check now",self.check,"primary")
        html += b("offline-update","Choose offline update by path",self.offline,"secondary")
        html += "<h2>Version history</h2>"
        for idx,item in enumerate(state["versions"]):
            name = item["version"]
            detail = f'{stamp(item["time"])} · {item["size"]/1048576:.1f} MiB'
            if not idx:
                html += '<p><b>'+name+' · Current</b><small>'+detail+'</small></p>'
            else:
                warning = ("This predates System updates. To return, close the app and run selrotiux --rollback in Termux. " if "legacy" in item else "")
                html += ('<details><summary>'+name+' · Restore<small>'+detail+'</small></summary>'
                         '<p>'+warning+'Restart with this saved version. Current databases and files will be kept. '
                         'Automatic installation of the version you leave will pause.</p>'+
                         b("restore-app-"+str(idx),"Restore "+name+" and restart",partial(self.apply,name,True),"primary")+"</details>")
        if len(state["versions"])==1:
            html += "<small>The previous stable version will appear here after your first update.</small>"
        html += "<details><summary>Update preferences</summary><p>Checks run after opening the app. Downloads on Wi-Fi require Termux:API. If Wi-Fi cannot be confirmed, use Download.</p>"
        for name,label in (("check","Check daily on launch"),("download","Download on Wi-Fi"),("auto","Install verified updates at launch"),
                           ("notify","Update reminders"),("recover","Recover failed startups")):
            html += self.tools.option("pref-"+name,label,"On" if prefs[name] else "Off",partial(self.setting,name,not prefs[name]))
        html += self.tools.option("retain","Keep previous versions",str(prefs["keep"]),partial(self.setting,"keep",prefs["keep"]%5+1))
        html += b("clean-versions","Remove copies beyond this limit",self.m.clean,"secondary")+"</details>"
        html += "<details><summary>Update activity</summary>"
        for event in state["events"]:
            html += "<p>"+escape(event["message"])+"<small>"+stamp(event["time"])+"</small></p>"
        return html+"</details>"+b("release-page","Release notes ↗",partial(self.tools.browser,updater.RELEASES),"secondary")
