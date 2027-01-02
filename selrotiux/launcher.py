"""Project launcher, folder navigation and dashboard presentation."""
from datetime import datetime
from functools import lru_cache, partial
from html import escape
import json
import time

from .dashboard import Monitor
from . import playful
from .organize import ICONS, INTERVALS, WIDGETS

PATHS = {
    "connect":"M3 14V6q0-2 2-2h14q2 0 2 2v9H10M2 19h20M8 9q4-4 8 0m-6 2q2-2 4 0",
    "help": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 4.4 2.65Q12 12.4 12 14M12 17h.01",
    "space": "M3 11Q3 9 4.5 8L10 3.7Q12 2 14 3.7L19.5 8Q21 9 21 11V18Q21 21 18 21H6Q3 21 3 18ZM9 15.5Q12 19 15 15.5",
    "cog": "M10 2h4l.8 2.6 2 .95 2.5-.8 2 3.5-1.85 2V13.7l1.85 2-2 3.5-2.5-.8-2 .95L14 22h-4l-.8-2.65-2-.95-2.5.8-2-3.5 1.85-2v-3.45l-1.85-2 2-3.5 2.5.8 2-.95ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
    "next": "M9 6l6 6-6 6",
    "chat":"M4 4h16a2 2 0 012 2v10a2 2 0 01-2 2h-9l-6 4v-4H4a2 2 0 01-2-2V6a2 2 0 012-2ZM8 10v1m8-1v1m-6 2q2 2 4 0",
    "move-file":"M3 10V6a2 2 0 012-2h5l3 3h6a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2v-8M8 14h8m-3-3 3 3-3 3",
    "copy-file":"M9 7V5a2 2 0 012-2h8a2 2 0 012 2v10a2 2 0 01-2 2h-2M5 7h10a2 2 0 012 2v10a2 2 0 01-2 2H5a2 2 0 01-2-2V9a2 2 0 012-2Z",
    "bin-file":"M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7",
    "select-file":"M9 3H6a3 3 0 00-3 3v12a3 3 0 003 3h12a3 3 0 003-3v-6M8 11l4 4 9-11",
    "dots-file":"M12 5h.01M12 12h.01M12 19h.01",
    "edit-file":"M5 15l11-11 4 4L9 19l-5 1 1-5Zm9-9 4 4",

    "doctor":"M4 6V4h4M4 6v9q0 5 5 5h6q5 0 5-5V6q0-2-2-2H8M8 12h2l2-4 2 8 1-4h2",
    "branch":"M6 8v8m0-2c0-5 12 0 12-6M3 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0M15 5a3 3 0 1 0 6 0 3 3 0 1 0-6 0M3 19a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
    "pause":"M8 5v14M16 5v14",
    "terminal":"M5 4h14q3 0 3 3v10q0 3-3 3H5q-3 0-3-3V7q0-3 3-3ZM7 9l3 3-3 3m6 0h4",
    "shield":"M12 2Q16 5 21 5V10Q21 18 12 22Q3 18 3 10V5Q8 5 12 2ZM8 11L11 14L16 9",
    "port":"M3 5H21V16H3ZM12 16V20M7 20H17M7 9H9",
    "stop":"M5 5H19V19H5Z",
    "out":"M6 18L18 6M7 6H18V17",
    "battery":"M9 2H15M7 5H17V22H7ZM13 8L10 14H14L11 19",
    "chip":"M5 5H19V19H5ZM9 9H15V15H9ZM9 2V5M15 2V5M9 19V22M15 19V22M2 9H5M2 15H5M19 9H22M19 15H22",
    "layers":"M3 8L12 3L21 8L12 13ZM3 12L12 17L21 12M3 16L12 21L21 16",
    "pulse":"M2 12H7L10 4L14 20L17 12H22",
    "versions": "M12 15V3m-5 5 5-5 5 5M4 14v6h16v-6",
    "menu": "M3 6h18M3 12h18M3 18h12",
    "plus": "M12 4v16M4 12h16",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
    "folder": "M2 7q0-3 3-3h5l2.5 2.5H19q3 0 3 3V17q0 3-3 3H5q-3 0-3-3ZM2 10h20",
    "star": "M12 2.8l2.9 6 6.6.9-4.8 4.7 1.2 6.5-5.9-3.1-5.9 3.1 1.2-6.5-4.8-4.7 6.6-.9Z",
    "list": "M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1",
    "grid": "M5 3h3q2 0 2 2v3q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM16 3h3q2 0 2 2v3q0 2-2 2h-3q-2 0-2-2V5q0-2 2-2ZM5 14h3q2 0 2 2v3q0 2-2 2H5q-2 0-2-2v-3q0-2 2-2ZM21 17.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
    "up": "M12 20V4M5 11l7-7 7 7",
    "down": "M12 4v16M5 13l7 7 7-7",
    "back": "M20 12H4m7-7-7 7 7 7",
    "close": "M5 5l14 14M19 5 5 19",
    "sort": "M4 5h16M4 12h12M4 19h7",
    "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2",
    "play": "M6 4l13 8-13 8Z",
    "settings": "M3 8h5m4 0h9M3 16h10m4 0h4M12 8a2 2 0 1 1-4 0 2 2 0 1 1 4 0m5 8a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
    "dash": "M3 19V9h4v10zM10 19V4h4v15zM17 19v-7h4v7z",
    "refresh": "M20 10a8 8 0 1 0 0 5M20 4v6h-6",
    "expand": "M4 10V4h6m4 16h6v-6M5 5l14 14",
    "shrink": "M4 4l6 6m0-6v6H4m16 10-6-6m0 6v-6h6",
    "static": "M8 7l-5 5 5 5m8-10 5 5-5 5M14 4l-4 16",
    "node": "M12 2l9 5v10l-9 5-9-5V7ZM8 15V9l8 6V9",
    "python": "M5 8h9a3 3 0 0 1 0 6h-4v6M5 12h2m3-4V4h6M15 18h4",
    "web": "M3 12h18m-9-9c-6 6-6 12 0 18 6-6 6-12 0-18M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0",
    "summit": "M2 19 10 5l8 14H2Zm12-7 3-4 5 11h-4M7 11l3 2 3-2",
    "sun": "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
    "leaf": "M6 18C2 9 9 5 21 3c0 12-4 19-15 15ZM3 21l12-12m-5 5v-4m0 4h5",
    "book": "M12 6Q7 3 3 5v14q4-2 9 1 5-3 9-1V5q-4-2-9 1Zm0 0v14",
    "compass": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M16 8l-3 6-5 2 3-6Z",
    "tea": "M3 9h14v4a7 7 0 0 1-14 0V9Zm14 1h2a3 3 0 0 1-2 6M7 6l1-3m3 3 1-3M3 21h15",
    "moon": "M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Zm-3-12v6m-3-3h6",
}
FILTERS = {"all": "All", "starred": "Favourites", "recent": "Recent", "running": "Running"}
PAGE_SIZE = 24


@lru_cache(maxsize=128)
def icon(key, label="", filled=False):
    fill = "currentColor" if filled else "none"
    hidden = f'<span class="sr">{escape(label)}</span> ' if label else ""
    return (f'<svg aria-hidden="true" class="glyph" viewBox="0 0 24 24" fill="{fill}" '
            f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="{PATHS[key]}"/></svg>' + hidden)


def app_icon(kind, custom="auto"):
    shape = {"Static": "static", "Python": "python", "Python web": "web", "Node.js": "node"}[kind]
    if custom in ICONS and custom != "auto":
        shape = custom
    return f'<span class="appicon {shape}">{icon(shape)}</span>'


def last_opened(value):
    if not value:
        return "Never opened"
    try:
        date = datetime.fromisoformat(value)
        if date.date() == datetime.now().date():
            return "Today " + date.strftime("%H:%M")
        return date.strftime("%d %b %Y")
    except ValueError:
        return "Unknown date"


class Launcher:
    def __init__(self, projects):
        self.p = projects
        self.s = projects.session
        self.org = projects.lib.organizer
        self.monitor = Monitor(projects.lib)
        self.monitor.projects = projects
        self.filter = "all"
        self.collection = None
        self.query = ""
        self.offset = 0
        self.origin = "home"
        self.edit_folder = None
        self.folder_parent = "folders"
        self.focus = None
        self.dashboard_keys = []
        self.manual = False
        self.reading = None

    def nav(self, page):
        if page in ("drawer", "folders", "order", "widgets") and self.s.page != "drawer":
            self.origin = self.s.page if self.s.page in ("home", "settings", "dashboard", "files") else "home"
        self.p.show(page)

    def back(self):
        if self.s.page == "resource":
            self.p.show("dashboard")
        elif self.s.page == "home":
            if self.offset:
                self.offset = 0
            elif self.query:
                self.query = ""
            elif self.filter != "all":
                self.select("all", self.collection)
            else:
                self.select("all")
        elif self.s.page in ("assign", "icons"):
            self.p.show("manage")
        elif self.s.page == "dissolve":
            self.p.show(self.folder_parent)
        else:
            self.p.show(self.origin)

    def select(self, name, folder=None):
        self.filter, self.collection, self.query = name, folder, ""
        self.offset = 0
        self.p.show("home")

    def search(self):
        data = self.p.window.prompt("Find a project", [("query", "Name, runtime or folder")])
        if data is not None:
            self.offset = 0
            self.query = data["query"].strip()[:100]

    def turn(self, offset):
        self.offset = max(0, offset)

    def pager(self, total):
        if total <= PAGE_SIZE:
            return ""
        start = self.offset
        end = min(start + PAGE_SIZE, total)
        b = self.p.button
        prev = b("previous-page", "Previous", partial(self.turn, start - PAGE_SIZE)) if start else "<span></span>"
        more = b("next-page", "Next", partial(self.turn, end)) if end < total else "<span></span>"
        return (f'<nav class="pager" aria-label="Project pages">{prev}'
                f'<small>{start + 1}–{end} of {total}</small>{more}</nav>')

    def matches(self, items, folders):
        if self.filter == "recent":
            items = sorted((i for i in items if i["opened"]), key=lambda i: i["opened"], reverse=True)
        query = self.query.casefold()
        for item in items:
            if self.collection and item["collection"] != self.collection:
                continue
            if self.filter == "starred" and not item["favourite"]:
                continue
            try:
                saved = json.loads(item["plan"])
                kind = saved["kind"]
                item["distro"] = saved.get("distro","")
                if not isinstance(item["distro"],str):
                    raise ValueError
                if kind not in ("Static", "Python", "Python web", "Node.js"):
                    raise ValueError
            except (ValueError, KeyError, TypeError, RecursionError):
                kind = "Unavailable"
                item["distro"] = ""
            search = " ".join((item["name"], kind, item["distro"], folders.get(item["collection"], "")))
            if query not in search.casefold():
                continue
            state = None
            if self.filter == "running":
                state = self.p.lib.display_status(item["id"])
                if not state.get("pid"):
                    continue
            yield item, kind, search, state

    def folder_form(self, folder_id=None, assign=False):
        form = self.p.window.prompt("Rename folder" if folder_id else "New folder", [("name", "Folder name")])
        if form is not None:
            result = self.org.folder(form["name"], folder_id)
            if assign:
                self.assign(result)

    def assign(self, folder_id):
        self.org.assign(self.p.current, folder_id)
        self.p.show("manage")

    def choose_icon(self, name):
        self.org.set_icon(self.p.current, name)
        self.p.show("manage")

    def remove(self, folder_id):
        self.folder_parent = self.s.page
        self.edit_folder = folder_id
        self.p.show("dissolve")

    def dissolve(self):
        self.org.dissolve(self.edit_folder)
        if self.collection == self.edit_folder:
            self.collection = None
        self.p.show(self.folder_parent)

    def move(self, key, step):
        self.org.move(key, step)
        self.focus = key

    def edit(self, key, operation):
        self.org.edit(key, operation)
        self.focus = key

    def star_button(self, item, verbose=False):
        name = "Remove favourite" if item["favourite"] else "Add favourite"
        text = icon("star", "" if verbose else name + " " + item["name"], item["favourite"])
        return self.p.button("star-" + item["id"], text + (name if verbose else ""),
                             partial(self.star, item["id"]), "option" if verbose else "tool")

    def star(self, key):
        self.org.star(key)
        if self.s.page == "home":
            self.focus = key

    def home(self, artwork, tile):
        b = self.p.button
        layout = self.s.prefs.layout
        other = "list" if layout == "grid" else "grid"
        with self.p.lib.db() as db:
            folders = dict(db.execute("SELECT id,name FROM folders ORDER BY folded"))
        if self.collection not in folders:
            self.collection = None
        paged = self.filter != "running" and not self.query
        if paged:
            total,self.offset,items = self.p.lib.launcher_page(self.offset,PAGE_SIZE,self.filter,self.collection)
        else:
            items = self.p.lib.items()
        title = escape(folders.get(self.collection, "Projects"))
        tools = ""
        has_projects = bool(items)
        if paged and not items and (self.filter != "all" or self.collection):
            with self.p.lib.db() as db:
                has_projects = bool(db.execute("SELECT 1 FROM projects WHERE archived=0 LIMIT 1").fetchone())
        if has_projects:
            tools += b("order", icon("sort", "Reorder projects"), partial(self.nav, "order"), "tool")
        tools += self.p.link(other, icon(other, other.title() + " view"), "tool")
        header = self.app_bar(title, tools, bool(self.collection))
        html = ""
        if not has_projects and self.s.prefs.sample == "no" and not folders:
            return header, ('<section class="library-start">'+playful.workspace_art()
                    + '<h2>Start your library</h2><p>Import a GitHub project or ZIP, or link a folder already on your phone.</p>'
                    + b("import", icon("plus")+"Import project", partial(self.nav, "import"), "primary")+"</section>"
                    + '<h2 class="section-title">Try a sample</h2>'
                    + self.p.link("add",tile()+'<span>Try Rang<small>Explore colour palettes offline</small></span>'+icon("next"),"option rang-demo"))
        matches = self.matches(items, folders)
        if not paged:
            matches = list(matches)
            total = len(matches)
            self.offset = min(self.offset, max(0, total-1) // PAGE_SIZE * PAGE_SIZE)
            matches = matches[self.offset:self.offset+PAGE_SIZE]
        html += '<div class="searchline">'
        label = escape(self.query or "Search projects")
        html += b("search", icon("search") + f"<span>{label}</span>", self.search, "find native-find")
        if not self.query and total <= PAGE_SIZE:
            html += ('<label hidden class="find live-find">' + icon("search") +
                     '<input type="search" maxlength="100" autocomplete="off" placeholder="Search projects" aria-label="Search projects"></label>')
        html += b("import", icon("plus", "Import project"), partial(self.nav, "import"), "tool add") + "</div>"
        html += '<nav class="filters" aria-label="Filter projects">'
        for key, name in FILTERS.items():
            style = "selected" if self.filter == key else ""
            html += b("filter-" + key, name, partial(self.select, key, self.collection), style)
        html += "</nav>"
        if self.collection or self.query:
            html += b("clear", icon("back") + "All projects", partial(self.select, "all"), "clear")
        elif folders:
            html += '<div class="folderstrip">'
            for fid, name in folders.items():
                self.p.actions[f"delete-folder-{fid}"] = partial(self.remove,fid)
                html += f'<span data-select="{self.s.prefix}delete-folder-{fid}">'
                html += b("folder-" + str(fid), icon("folder") + escape(name), partial(self.select, "all", fid))+"</span>"
            html += "</div>"
        pager = self.pager(total)
        html += pager
        html += f'<div class="library {layout}-layout">'
        count = 0
        for item, kind, search, state in matches:
            key = item["id"]
            count += 1
            if kind == "Unavailable":
                html += (f'<article data-name="{escape(search)}"><strong>{escape(item["name"])}</strong>'
                         '<small>Damaged record. Check Recovery in Settings.</small></article>')
                continue
            if state is None:
                state = self.p.lib.display_status(key)
            live = bool(state.get("pid"))
            label = "Check status" if state.get("error") else ("Running" if live else "Stopped")
            runtime = (escape(item["distro"]) + " · ") if item["distro"] else ""
            state_text = f'<small class="{"live" if live else "idle"}">{kind} · {runtime}{label}</small>'
            info = (f'<span class="caption"><strong>{escape(item["name"])}</strong>{state_text}'
                    f'<small>{last_opened(item["opened"])}</small></span>')
            self.p.actions["actions-"+key] = partial(self.p.show,"project-actions",key)
            html += (f'<article id="row-{key}" data-pin="{key}" data-name="{escape(search)}" '
                     f'data-select="{self.s.prefix}actions-{key}">')
            html += b("open-" + key, app_icon(kind, item["icon"]) + info, partial(self.p.open, key), "project " + layout)
            html += '<div class="actions">' + self.star_button(item)
            html += b("manage-" + key, 'Manage<span class="sr"> ' + escape(item["name"]) + '</span>',
                      partial(self.p.show, "manage", key), "manage") + "</div></article>"
        if not self.offset and self.s.prefs.sample == "yes" and not self.collection and self.filter == "all" and self.query.casefold() in "rang sample":
            self.p.actions["rang-actions"] = partial(self.p.show,"rang-actions")
            html += f'<article data-name="Rang sample" data-select="{self.s.prefix}rang-actions">' + self.p.link(
                "open", tile() + "<span>Rang<small>Built-in sample</small></span>", "project " + layout) + "</article>"
            count += 1
        html += '</div>' + pager + '<p id="nothing" hidden>No matching projects. Try another name or clear your search.</p>'
        html += '<span id="results" class="sr" role="status"></span>'
        if not count:
            empty = {"all": "Move a project here from Manage.", "recent": "Your recently launched projects will appear here.",
                     "running": "No projects are running.", "starred": "Tap the star beside a project to save it here."}
            html += '<p class="empty">' + ("No matching projects." if self.query else empty[self.filter]) + "</p>"
        return header, html

    def project_actions(self):
        p = self.p
        if self.s.page=="rang-actions":
            return ("<h1>Remove Rang?</h1><p>Hide the built-in sample. You can show it again in Settings. Your palette stays saved.</p>"
                    +p.button("keep-rang","Keep Rang",self.s.back,"primary")
                    +p.button("hide-rang","Remove from Projects",self.hide_rang,"secondary"))
        item = p.lib.get(p.current)
        html = '<h1>'+escape(item["name"])+'</h1>'+self.star_button(item,True)
        for page,label,glyph in (("manage","Manage project","settings"), ("assign","Move to folder","folder"),
                                 ("icons","Change icon","grid"), ("logs","View logs","list")):
            html += p.button("project-"+page,icon(glyph)+"<span>"+label+"</span>"+icon("next"),
                             partial(p.show,page),"option")
        return html+p.button("delete-project",icon("bin-file")+"Delete project",partial(p.show,"delete-project"),"secondary")

    def hide_rang(self):
        self.s.update(sample="no")
        self.p.show("home")

    def app_bar(self, title, tools="", nested=False):
        if nested:
            lead = self.p.button("return", icon("back", "Back to Projects"), self.s.back, "tool")
        else:
            lead = self.p.button("drawer", icon("menu", "Open menu"), partial(self.nav, "drawer"), "tool")
        return lead + f'<h1>{title}</h1><div class="tools">{tools}</div>'

    def drawer(self, artwork):
        b = self.p.button
        html = '<nav class="drawer" aria-label="Navigation"><div class="drawer-jumps">'
        for key, label, glyph in (("all", "All projects", "grid"), ("starred", "Favourites", "star"),
                                  ("recent", "Recently opened", "clock"), ("running", "Running", "play")):
            html += b("go-" + key, icon(glyph) + label, partial(self.select, key))
        html += '</div><h2>Tools</h2>'
        html += b("terminals",icon("terminal")+"Terminal",partial(self.p.terminals.hub,self.origin))
        html += b("ai",icon("chat")+"Selroti AI",self.p.ai.open)
        html += b("distros",icon("layers")+"Linux distros",partial(self.p.distros.open,"drawer"))
        html += b("services",icon("pulse")+"Services",partial(self.p.services.hub,self.origin))
        html += b("packages",icon("layers")+"Packages",partial(self.p.packages.open,self.origin))
        html += b("commands",icon("book")+"Command library",partial(self.p.automation.open,"drawer"))
        html += b("doctor",icon("doctor")+"Environment doctor",partial(self.p.doctor.environment,"drawer"))
        html += '<h2>Organize</h2>'
        for page, label, glyph in (("folders", "Folders", "folder"), ("order", "Reorder projects", "sort"),
                                   ("import", "Import project", "plus"), ("dashboard", "My space", "dash"),
                                   ("settings", "Settings", "settings")):
            html += b("go-" + page, icon(glyph) + label, partial(self.nav, page))
        return html + "</nav>"

    def arrows(self, key, name, index, total, widget=False):
        out = ""
        for glyph, delta in (("up", -1), ("down", 1)):
            if 0 <= index + delta < total:
                action = partial(self.edit, key, glyph) if widget else partial(self.move, key, delta)
                out += self.p.button(glyph + "-" + key, icon(glyph, "Move " + name + " " + glyph), action, "tool")
            else:
                out += '<span class="spacer"></span>'
        return out

    def page(self):
        page = self.s.page
        if page == "resource":
            return playful.detail(self, icon)
        b = self.p.button
        if page == "widgets":
            return self.widgets()
        if page == "icons":
            item = self.p.lib.get(self.p.current)
            html = "<h1>Project icon</h1><p>" + escape(item["name"]) + '</p><div class="icons">'
            for value, title in ICONS.items():
                label = app_icon(item["plan"].kind, value) + title
                html += b("icon-" + value, label, partial(self.choose_icon, value),
                          "active" if value == item["icon"] else "")
            return html + "</div>"
        if page == "order":
            items = self.p.lib.items()
            html = "<h1>Project order</h1><p>Move projects up or down. Folders and favourites follow this order.</p>"
            for i, item in enumerate(items):
                key = item["id"]
                html += (f'<div id="row-{key}" class="row data"><strong>{escape(item["name"])}</strong>'
                         '<div class="tools">' + self.arrows(key, item["name"], i, len(items)) + "</div></div>")
            return html if items else html + "<p>Import a project to get started.</p>"
        if page == "dissolve":
            name = next((f["name"] for f in self.org.folders() if f["id"]==self.edit_folder),None)
            if not name:
                raise ValueError("Folder no longer exists.")
            return ("<h1>Delete "+escape(name)+"?</h1><p>Only the folder is removed. Its projects stay in All projects with their files and settings intact.</p>"
                    + b("keep", "Keep folder", self.back, "primary") + b("remove-folder", "Delete folder", self.dissolve, "secondary"))
        assign = page == "assign"
        html = "<h1>" + ("Move to folder" if assign else "Folders") + "</h1>"
        html += b("new-folder", icon("plus") + "New folder", partial(self.folder_form, assign=assign), "secondary")
        if assign:
            html += b("ungroup", "No folder", partial(self.assign, None), "option")
        for row in self.org.folders():
            fid, name = row["id"], escape(row["name"])
            callback = partial(self.assign, fid) if assign else partial(self.select, "all", fid)
            count = "1 project" if row["total"] == 1 else f'{row["total"]} projects'
            label = icon("folder") + f'<span>{name}<small>{count}</small></span>'
            html += '<div class="row data">' + b(f"choose-{fid}", label, callback, "foldername")
            if not assign:
                html += '<div class="tools">' + b(f"rename-{fid}", "Rename", partial(self.folder_form, fid), "compact")
                html += b(f"remove-{fid}", "Remove", partial(self.remove, fid), "compact") + "</div>"
            html += "</div>"
        return html

    def inspect_widget(self, key):
        if key=="connect":
            return self.s.local_connect()
        if key == "terminals":
            terminals = self.p.terminals
            active = [item for item in terminals.items if not item.closed.is_set()]
            terminals.hub("dashboard")
            if len(active)==1:
                terminals.display(active[0])
        elif key == "linux":
            self.p.distros.open()
        elif key == "timers":
            self.p.automation.open()
            self.p.automation.schedules.hub("dashboard")
        elif key == "running":
            self.select("all")
        elif key == "runtime":
            self.p.tools.open("runtimes")
        else:
            def done(result):
                self.inspected = result
                self.p.show("resource")
            self.p.job("Reading device data…", partial(self.monitor.inspect, key), done)

    def refresh(self):
        return self.monitor.sample(tuple(self.dashboard_keys), force=True)

    def refreshed(self, reading):
        self.reading = reading
        self.p.show("dashboard")

    def dashboard(self):
        b = self.p.button
        widgets, seconds = self.org.dashboard()
        if getattr(self.s,"browser",False) or getattr(self.s,"safe_mode",False):
            widgets = [w for w in widgets if w["kind"]!="connect"]
        active = [w for w in widgets if w["enabled"]]
        self.dashboard_keys = [w["kind"] for w in active]
        keys = self.dashboard_keys if self.manual else [k for k in self.dashboard_keys if k != "battery"]
        data = self.reading or self.monitor.sample(keys, force=self.manual)
        self.reading = None
        self.manual = False
        tools = b("terminals", icon("terminal","Terminal"),partial(self.p.terminals.hub,"dashboard"),"tool tty-open")
        tools += b("services", icon("pulse","Services"),partial(self.p.services.hub,"dashboard"),"tool svc-open")
        tools += b("customize", icon("settings", "Edit dashboard"), partial(self.nav, "widgets"), "tool sun-edit")
        header = self.app_bar("My space", tools)
        cadence = f"Every {seconds}s" if seconds else "Manual"
        html = f'<div class="row cadence-row"><small>{icon("clock")}<time id="stamp">{data["time"]}</time> · <span id="cadence" data-active="{cadence}">Manual</span></small>'
        html += self.p.link("refresh", icon("refresh") + "Refresh") + "</div>"
        from .update_ui import banner
        html += banner(self.p)
        html += self.p.automation.dashboard()
        if not active and not self.p.automation.watch:
            return header, html + "<p>Add a widget with Edit to see project and device information.</p>"
        self.p.actions["pulse"] = lambda: None
        cached = self.monitor.last_battery
        initial = "battery" in self.dashboard_keys and (not cached or time.monotonic()-cached[0] >= 60)
        html += f'<div id="board" class="board" data-initial="{int(initial)}" data-seconds="{seconds}" data-pulse="{self.s.prefix}pulse">'
        for w in active:
            key = w["kind"]
            cached = self.monitor.last_battery if key == "battery" else None
            value = data["values"].get(key, cached[1] if cached else ("", "Refresh for a reading", None))
            html += playful.card(self, key, value, w["wide"], icon)
        return header, html + '</div><details class="refresh-info"><summary>How readings update</summary><small>Auto-refresh uses JavaScript while this screen is visible. Battery updates at most once a minute unless refreshed manually.</small></details>'

    def widgets(self):
        b = self.p.button
        widgets, seconds = self.org.dashboard()
        html = "<h1>Edit dashboard</h1><h2>Refresh interval</h2><div class=\"group cadence\">"
        for n in INTERVALS:
            html += b("interval-" + str(n), f"{n}s" if n else "Off", partial(self.org.interval, n),
                      "active" if n == seconds else "")
        html += "</div>" + b("personal-widgets",icon("dash")+"Project and command widgets"+icon("out"),self.p.automation.personal,"option")
        html += "<h2>Visible widgets</h2>"
        active = [w for w in widgets if w["enabled"]]
        for i, w in enumerate(active):
            key = w["kind"]
            name = WIDGETS[key]
            size = "shrink" if w["wide"] else "expand"
            html += f'<div id="row-{key}" class="row data"><span>{name}<small>{"Full" if w["wide"] else "Half"} width</small></span>'
            html += '<div class="tools">' + self.arrows(key, name, i, len(active), True)
            html += b("size-" + key, icon(size, size.title() + " " + name), partial(self.edit, key, "wide"), "tool")
            html += b("hide-" + key, icon("close", "Hide " + name), partial(self.edit, key, "enabled"), "tool") + "</div></div>"
        if len(active) < len(widgets):
            html += "<section><h2>Available widgets</h2>"
            for key in WIDGETS:
                if key not in [w["kind"] for w in active]:
                    html += b("add-" + key, icon("plus") + WIDGETS[key], partial(self.edit, key, "enabled"), "option")
            html += "</section>"
        return html + b("done", "Done", self.back, "primary")
