"""Desktop shortcuts register real Android callbacks on the current frame."""
import json
from functools import partial
from html import escape

from ..launcher import icon


# Keep unfinished forms, access reviews and destructive confirmations in focus.
LANDINGS = {
    "dashboard", "settings", "home", "files", "sessions", "distros", "services",
    "packages", "runtimes", "manage", "dependencies", "git", "doctor", "diagnostics",
    "ai", "ai-settings", "ai-tasks", "ai-memory", "ai-apps", "ai-setup",
    "commands", "schedules", "desktop-projects",
}
PROJECTS = {"git": "Git", "dependencies": "Dependencies", "diagnostics": "Project diagnostics",
            "preview": "Web preview"}


def menu(session):
    p = session.projects
    page = session.page
    if page not in LANDINGS or p.candidate:
        return ""
    if page == "files":
        if p.files.selection is not None or p.files.state[0] not in (
                "home", "folder", "file", "projects", "favourites", "analyzer", "bin"):
            return ""
        if p.files.state[0] in ("analyzer", "bin"):
            page = p.files.state[0]
    if page == "desktop-projects":
        page = p.desktop_tool

    def jump(key):
        session.tab("dashboard")
        if key in ("dashboard", "home", "files", "settings"):
            return session.destination(key)
        if key in PROJECTS:
            p.desktop_tool, p.desktop_offset = key, 0
            return p.show("desktop-projects")
        if key in ("analyzer", "bin"):
            return p.files.utility("dashboard", key)
        if key in ("commands", "schedules"):
            p.automation.open()
            if key == "schedules":
                p.automation.schedules.hub()
            return
        if key.startswith("ai"):
            p.ai.open()
            if key == "ai-setup":
                p.ai.installer.open()
            elif key == "ai-tasks":
                p.ai.library.tasks()
            elif key == "ai-memory":
                p.ai.library.open_memory()
            elif key == "ai-apps":
                p.show("ai-apps")
            elif key == "ai-settings":
                p.ai.settings()
            return
        routes = {
            "sessions": p.terminals.hub, "distros": p.distros.open,
            "packages": p.packages.open, "services": p.services.hub,
            "doctor": p.doctor.environment,
        }
        routes[key]("dashboard")

    groups = (
        ("Workspace", (("dashboard","My space","space"), ("home","Projects","grid"),
                       ("files","Files","folder"), ("sessions","Terminals","terminal"))),
        ("Development", (("distros","Linux distros","layers"), ("packages","Packages","versions"),
                         ("dependencies","Dependencies","node"), ("services","Services","pulse"),
                         ("git","Git","branch"), ("preview","Web preview","web"),
                         ("diagnostics","Project diagnostics","static"))),
        ("Selroti AI", (("ai","Chat","chat"), ("ai-setup","Installation help","help"),
                       ("ai-tasks","Tasks & recipes","list"), ("ai-apps","Mini-apps","grid"),
                       ("ai-memory","Memory","star"), ("ai-settings","AI settings","settings"))),
        ("Automation", (("commands","Command library","terminal"), ("schedules","Schedules","clock"))),
        ("System", (("doctor","Environment doctor","doctor"), ("analyzer","Storage & cleaner","dash"),
                    ("bin","Recycle bin","bin-file"), ("settings","Settings","cog"))),
    )
    rows = []
    for title, tools in groups:
        rows.append("<section><h3>"+title+"</h3>")
        for key, label, glyph in tools:
            name = "desk-"+key
            p.actions[name] = partial(jump, key)
            rows.append(p.link(name, icon(glyph)+escape(label), "desk-link", key == page))
        rows.append("</section>")
    return "".join(rows)


def project_list(p):
    tool = p.desktop_tool
    # Only read names and saved plans here. Loading each project would start
    # separate filesystem and database checks for the whole library.
    with p.lib.db() as db:
        rows = db.execute("SELECT id,name,plan FROM projects WHERE archived=0 ORDER BY position,rowid")
        items = []
        for row in rows:
            try:
                kind = json.loads(row["plan"])["kind"]
            except (ValueError,KeyError,TypeError):
                continue
            if not isinstance(kind, str):
                continue
            if tool == "dependencies" and not (kind.startswith("Python") or kind=="Node.js"):
                continue
            items.append((row["id"], row["name"], kind))
    offset = min(p.desktop_offset, max(0, (len(items)-1)//20*20))
    hint = {"dependencies":"Choose a Python or Node.js project.",
            "preview":"Choose a running site to watch changes. You can launch a stopped project after selecting it."}
    html = "<h1>"+PROJECTS[tool]+"</h1><p>"+hint.get(tool,"Choose a project on your phone.")+"</p>"
    if not items:
        return html + "<p>No matching projects.</p>" + p.button("import","Import a project",partial(p.show,"import"),"primary")

    def choose(key):
        p.show("manage", key)
        if tool == "git":
            p.git.open()
        elif tool == "dependencies":
            p.packages.project(key)
        elif tool == "diagnostics":
            p.doctor.diagnose(key)
        elif p.lib.url(key):
            p.preview()
            p.window.extra["watch"] = True
        else:
            p.window.toast("Launch the project to preview it here.")

    for i, (key, name, kind) in enumerate(items[offset:offset+20]):
        label = icon("folder")+"<span>"+escape(name)+"<small>"+escape(kind)+"</small></span>"
        html += p.button("pick-"+str(i),label+icon("next"),partial(choose,key),"option")
    for delta, label in ((-20,"Previous"), (20,"Next")):
        if 0 <= offset+delta < len(items):
            html += p.button("more-"+label.lower(),label,
                             partial(setattr,p,"desktop_offset",offset+delta),"secondary")
    return html
