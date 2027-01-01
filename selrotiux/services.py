"""Foreground controls for project groups owned by this SelrotiUX workspace."""
from functools import partial
from html import escape
import os
from pathlib import Path
import shlex
import signal
import sqlite3

from . import runner, system_tools
from .launcher import icon

PAGES = {"services", "service", "service-start", "service-stop", "service-log"}
LIVE = {"services", "service"}
TIMERS = {0: "Off", 900: "15 min", 3600: "1 hr", 14400: "4 hr"}
RETRIES = {0: "Off", 1: "Once", 3: "3 times"}


def ticket(state):
    return state.get("pid"), state.get("start")


def worker(state):
    if state.get("service"):
        return state.get("worker"), state.get("worker_start")
    return ticket(state)


def elapsed(seconds):
    t = max(0, int(seconds))
    if t >= 3600:
        return f"{t//3600}h {t%3600//60}m"
    return f"{t//60}m {t%60:02d}s" if t >= 60 else f"{t}s"


def paused(state):
    pid, start = worker(state)
    if not pid:
        return False
    try:
        stat = (Path("/proc") / str(pid) / "stat").read_bytes().rsplit(b") ", 1)[1].split()
        return stat[0] == b"T" and runner.identity(pid) == start
    except (OSError, IndexError):
        return False


def suspend(lib, key, expected, resume):
    state = lib.status(key)
    pid, start = worker(state)
    if (not pid or not start or state.get("interactive") or (pid, start) != expected
            or paused(state) != resume or runner.identity(pid) != start):
        raise ValueError("Worker changed. Refresh Services.")
    os.killpg(pid, signal.SIGCONT if resume else signal.SIGSTOP)
    runner.append(lib.folder(key), "Resumed" if resume else "Paused")


def label(state):
    if state.get("error"):
        return "Check record"
    if not state.get("pid"):
        if isinstance(state.get("reason"), str):
            return state["reason"][:60]
        code = state.get("exit")
        return "Stopped" if code in (None, -15) else ("Finished" if code == 0 else f"Exit {code}")
    if state.get("interactive"):
        return "Terminal"
    if state.get("orphan"):
        return "Supervisor lost"
    if state.get("retry_at"):
        return "Retry pending"
    if state.get("service") and not state.get("worker"):
        return "Starting"
    return "Paused" if paused(state) else "Running"


def reading(lib, key, state, detail):
    if not state.get("pid"):
        return ""
    fields = []
    try:
        now = runner.boottime()
        fields.append(elapsed(now - int(state["start"].rsplit(":", 1)[1]) / os.sysconf("SC_CLK_TCK")))
        if state.get("retry_at"):
            fields.append("Retry in " + elapsed(state["retry_at"] - now))
        if state.get("until"):
            fields.append(elapsed(state["until"] - now) + " left")
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    if detail:
        fields.append(system_tools.process_metrics(lib, key))
    return " · ".join(fields)


def snapshot(lib, keys, detail):
    values, signatures = {}, {}
    for key in keys:
        state = lib.display_status(key)
        signatures[key] = (state, label(state))
        values[key] = reading(lib, key, state, detail)
    return signatures, values


def stop_group(lib, selected):
    done, errors = 0, []
    for key, name, expected in selected:
        try:
            if lib.status(key).get("interactive"):
                raise ValueError("Use Terminal to close this session.")
            lib.stop(key, expected=expected)
            done += 1
        except (OSError, ValueError, sqlite3.Error) as exc:
            errors.append(name + " · " + str(exc))
    return f"Stopped {done} of {len(selected)}." + (" " + " ".join(errors) if errors else "")


class Services:
    def __init__(self, projects):
        self.p = projects
        self.b = projects.button
        self.lib = projects.lib
        self.origin = "dashboard"
        self.message = ""
        self.watch = {}

    def hub(self, origin):
        self.origin = origin
        self.offset = 0
        self.active_only = False
        self.message = ""
        self.p.show("services")

    def detail(self, key, origin="services"):
        self.parent = origin
        self.message = ""
        self.timer = self.retries = 0
        self.p.show("service", key)

    def back(self):
        page = self.p.session.page
        self.message = ""
        if page == "services":
            self.p.show(self.origin)
        elif page == "service":
            self.p.show(self.parent)
        elif page == "service-stop":
            self.p.show(self.stop_parent)
        else:
            self.p.show("service")

    def page(self, page):
        self.watch = {}
        html = getattr(self, page.replace("-", "_"))()
        if page in LIVE and self.message:
            html = '<p role="status">' + escape(self.message) + '</p>' + html
        if page in LIVE and self.watch:
            self.p.actions["pulse"] = lambda: None
            html += '<div hidden id="svc-watch" data-pulse="' + self.p.session.prefix + 'pulse"></div>'
        return html

    def meter(self, key, state, detail=False):
        self.watch[key] = (state, label(state))
        value = reading(self.lib, key, state, detail)
        return f'<small id="meter-{key}">{escape(value)}</small>'

    def filter(self, active, offset=0):
        self.active_only = active
        self.offset = offset

    def services(self):
        rows = [(i, self.lib.display_status(i["id"])) for i in self.lib.items()]
        live = [(i, s) for i, s in rows if s.get("pid")]
        targets = [(i["id"], i["name"], ticket(s)) for i, s in live if not s.get("interactive")]
        html = "<h1>Services</h1>"
        html += '<div class="svc-banner"><div><strong>' + str(len(live)) + '</strong> active'
        html += f'<small>{len(targets)} background · {len(live)-len(targets)} terminal</small></div>'
        html += '<svg viewBox="0 0 96 56" aria-hidden="true"><rect width="96" height="56" rx="18" fill="#233839"/><path d="M10 30h15l8-15 13 28 12-33 9 20h19" stroke="#aceccc" stroke-width="5" stroke-linejoin="round" stroke-linecap="round" fill="none"/></svg></div>'
        html += '<div class="row"><h2>Projects</h2>' + self.b("refresh", icon("refresh") + "Refresh", partial(self.p.show, "services")) + "</div>"
        if not rows:
            return html + ("<p>Import a project to run it in the background, monitor memory and set a stop timer.</p>"
                           + self.b("import", icon("plus") + "Import project", partial(self.p.show, "import"), "primary")
                           + self.b("terminal", icon("terminal") + "Terminal sessions", partial(self.p.terminals.hub, "services"), "secondary"))
        html += '<div class="group">'
        for active, title in ((False, "All projects"), (True, "Active")):
            html += self.b("filter-" + str(int(active)), title, partial(self.filter, active), "active" if self.active_only == active else "")
        html += "</div>"
        chosen = live if self.active_only else live + [(i, s) for i, s in rows if not s.get("pid")]
        if self.offset >= len(chosen):
            self.offset = 0
        if not chosen:
            html += "<p>No active projects. Choose All projects to start a service.</p>"
        for i, state in chosen[self.offset:self.offset+16]:
            key = i["id"]
            tone = "mint" if state.get("pid") else "sky"
            mark = "terminal" if state.get("interactive") else "pulse"
            body = f'<span class="badge {tone}">{icon(mark)}</span><span>{escape(i["name"])}'
            body += "<small>" + escape(label(state)) + (" · Service" if state.get("pid") and state.get("service") else "") + "</small>"
            body += self.meter(key, state) + "</span>" + icon("out")
            html += self.b("svc-" + key, body, partial(self.detail, key), "option shortcut")
        if len(chosen) > 16:
            html += '<div class="row">'
            for delta, text in ((-16, "Previous"), (16, "Next")):
                pos = self.offset + delta
                if 0 <= pos < len(chosen):
                    html += self.b(text, text, partial(self.filter, self.active_only, pos))
            html += "</div>"
        if targets:
            html += self.b("stop-all", "Stop background projects", partial(self.stop_request, targets), "secondary")
        html += self.b("terminal", icon("terminal") + "Terminal sessions", partial(self.p.terminals.hub, "services"), "option")
        return html + "<small>Only projects launched by SelrotiUX appear here. Android may end background work.</small>"

    def choose(self, field, choices):
        html = '<div class="group">'
        for value, title in choices.items():
            html += self.b(f"{field}-{value}", title, partial(setattr, self, field, value),
                           "active" if getattr(self, field) == value else "")
        return html + "</div>"

    def service(self):
        key = self.p.current
        item = self.lib.get(key)
        state = self.lib.display_status(key)
        name = escape(item["name"])
        running = bool(state.get("pid"))
        b = self.b
        html = "<h1>" + name + "</h1>"
        html += '<section class="svc-info ' + ("mint" if running else "sky") + '"><div class="row"><strong>'
        html += escape(label(state)) + '</strong>' + b("refresh", icon("refresh", "Refresh"), partial(self.p.show, "service"), "tool") + "</div>"
        if running:
            pid = worker(state)[0]
            html += "<small>" + (f"PID {pid}" if pid else "Waiting for worker") + f' · Assigned port {state["port"]}</small>'
            if state.get("service"):
                html += f'<small>Service · {state.get("attempt",0)} of {state.get("retries",0)} retries used</small>'
        html += self.meter(key, state, True) + "</section>"
        if state.get("error"):
            return html + "<p>" + escape(state["error"]) + "</p>"
        if state.get("interactive"):
            return html + "<p>This project uses terminal input. End its session before running it as a service.</p>" + b(
                "terminal", "Terminal sessions", partial(self.p.terminals.hub, "service"), "primary")
        if running:
            html += '<div class="row pkg-buttons">'
            if worker(state)[0]:
                resume = paused(state)
                html += b("pause", icon("play" if resume else "pause") + ("Resume" if resume else "Pause"),
                          partial(self.toggle, key, worker(state), resume), "secondary")
            html += b("stop", icon("stop") + "Stop", partial(self.stop_request, [(key, item["name"], ticket(state))]), "secondary") + "</div>"
        html += b("log", icon("list") + "Project log" + icon("out"), partial(self.p.show, "service-log"), "option")
        html += "<h2>When SelrotiUX closes</h2>"
        html += self.p.tools.select(item, "on_close", [(0, "Keep running"), (1, "Stop")])
        html += "<h2>" + ("On restart" if running else "For this launch") + "</h2>"
        html += "<small>Stop timer · includes time paused</small>" + self.choose("timer", TIMERS)
        if item["linked"]:
            html += "<p>Linked projects require approval each time. Automatic retries are disabled.</p>"
        else:
            html += "<small>Retry after failure</small>" + self.choose("retries", RETRIES)
        html += b("review", icon("refresh" if running else "play") + ("Review restart" if running else "Review start"),
                  partial(self.review, ticket(state)), "primary")
        html += "<small>Android may end background work. Services use the default command without terminal input.</small>"
        return html + b("settings", icon("settings") + "Manage project", partial(self.p.show, "manage"), "option")

    def toggle(self, key, expected, resume):
        suspend(self.lib, key, expected, resume)
        self.message = "Resumed." if resume else "Paused. The project still holds memory and any open port."

    def service_log(self):
        return ("<h1>Project log</h1>" + self.b("refresh", icon("refresh") + "Refresh", partial(self.p.show, "service-log"))
                + "<pre>" + escape(self.lib.logs(self.p.current) or "No output yet.") + "</pre>")

    def review(self, previous):
        self.previous = previous
        self.p.show("service-start")

    def service_start(self):
        key = self.p.current
        item = self.lib.get(key)
        plan = item["plan"]
        restart = bool(self.previous[0])
        html = "<h1>" + ("Restart" if restart else "Start") + " service?</h1><h2>" + escape(item["name"]) + "</h2>"
        html += "<pre>" + escape(shlex.join(plan.command)) + "</pre>"
        if plan.scripts:
            html += "<pre>" + escape("\n".join(f"{n} · {v}" for n, v in plan.scripts.items())) + "</pre>"
        html += '<section class="svc-info butter">' + ("Stop on close" if item["on_close"] else "Keep running on close")
        html += "<br>Timer · " + TIMERS[self.timer] + "<br>Retry · " + RETRIES[self.retries]
        html += "<br>Memory limit · " + (str(item["ram_limit"]) + " MiB" if item["ram_limit"] else "Off") + "</section>"
        if self.retries:
            delay = "once after 2 seconds" if self.retries == 1 else "after 2, 5 and 15 seconds"
            html += f"<p>On failure, retry {delay} without asking, even if files change. Stops and memory limits cancel retries.</p>"
        if restart:
            html += "<p>Stops the current process first. Custom arguments from earlier launches are omitted.</p>"
        html += "<p>Only approve trusted projects. Code can access Termux files and the network. Android may stop the service.</p>"
        task = partial(self.lib.launch, key, self.p.session.prefs.mode, approved=True, restart=restart,
                       expected=plan, service=(self.retries, self.timer), previous=self.previous)
        return html + self.b("approve", "Approve restart" if restart else "Approve start", lambda: self.p.job(
            "Starting service…", task, lambda _: self.detail(key, self.parent)), "primary") + self.b("cancel", "Cancel", self.back, "secondary")

    def stop_request(self, selected):
        self.selected = selected
        self.stop_parent = self.p.session.page
        self.p.show("service-stop")

    def service_stop(self):
        html = "<h1>Stop background work?</h1><p>Stop these process groups and cancel pending retries. Unsaved work may be lost.</p>"
        html += "<pre>" + escape("\n".join(name for _, name, ident in self.selected)) + "</pre>"
        def done(message):
            self.p.show(self.stop_parent)
            self.message = message
        if self.stop_parent == "dashboard":
            key, _, ticket_id = self.selected[0]
            task = partial(self.lib.stop, key, expected=ticket_id)
            return html + self.b("confirm-stop", "Stop project", lambda: self.p.job("Stopping…",
                task, lambda _: self.p.show("dashboard")), "primary") + self.b("cancel", "Cancel", self.back, "secondary")
        return html + self.b("confirm-stop", "Stop selected", lambda: self.p.job("Stopping…",
            partial(stop_group, self.lib, self.selected), done), "primary") + self.b("cancel", "Cancel", self.back, "secondary")
