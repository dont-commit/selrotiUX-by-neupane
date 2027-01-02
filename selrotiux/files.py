"""Files tab. Navigation tokens never contain paths or command text."""
from collections import deque
from datetime import datetime
from functools import partial
from html import escape
import os
from pathlib import Path
import stat

from .file_access import Access
from . import visibility, file_ops
from .file_menu import FileMenu
from .storage_ui import StorageUI, VIEWS
from .launcher import icon
from .playful import art
from .progress import step

GROUPS = {
    "Projects": ("folder", "peach", ()),
    "Scripts": ("static", "butter", (".py", ".js", ".mjs", ".cjs", ".sh", ".bash", ".html", ".htm")),
    "Archives": ("layers", "peach", (".zip", ".gz", ".tar", ".xz", ".7z", ".bz2")),
    "Configs": ("settings", "lilac", (".json", ".toml", ".yml", ".yaml", ".ini", ".conf")),
    "Databases": ("port", "sky", (".db", ".sqlite", ".sqlite3", ".sql")),
    "Logs": ("list", "mint", (".log", ".out")),
}
RUNNABLE = (".py", ".js", ".mjs", ".cjs", ".html", ".htm")
LEVELS = ("Read only", "Normal writes", "Protected writes")
PAGE = 32
HISTORY_ROWS = 4096
FILE_BADGES = {ext: (shape, colour) for shape, colour, extensions in GROUPS.values()
               for ext in extensions}


def size(n):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return f"{n:.0f} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def badge(shape, colour):
    return f'<span class="badge {colour}">{icon(shape)}</span>'


class FolderRows:
    """Keep the parent shared. Only build full paths for a visible page or selection."""
    def __init__(self):
        self.entries = []
        self.selectable = 0

    def __len__(self):
        return len(self.entries)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [(parent / name, info) for parent, name, info in self.entries[index]]
        parent, name, info = self.entries[index]
        return parent / name, info

    def append(self, parent, name, info):
        self.entries.append((parent, name, info))
        if stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode):
            self.selectable += 1

    def sort_by(self, mode):
        order = (lambda r:r[1].casefold(),lambda r:-r[2].st_mtime,lambda r:-r[2].st_size)[mode]
        self.entries.sort(key=lambda r:(not stat.S_ISDIR(r[2].st_mode),order(r)))


def scan(access, base, hidden, query="", category="", *, compact=False):
    """Bound recursive work and never traverse symlinks, even in search."""
    allowed = ({"hidden"} if hidden else set()) if isinstance(hidden, bool) else hidden
    needle = query.casefold()
    suffixes = GROUPS[category][2] if category else ()
    recursive = bool(query or category)
    queue = deque([base])
    found = FolderRows() if compact else []
    visited = skipped = 0
    while queue:
        folder = queue.popleft()
        try:
            with access.directory(folder) as fd, os.scandir(fd) as entries:
                is_project = None
                for entry in entries:
                    visited += 1
                    if visited%128==0:
                        step(f"Checked {visited:,} entries · {len(found):,} matches")
                    if visited > 20000 or len(found) >= 4000:
                        return found, "Partial results. Open a smaller folder to narrow the search."
                    name = entry.name
                    lower = name.casefold()
                    if lower == file_ops.BIN or (name == "selrotiux-connect" and folder / name == access.connect_keys):
                        continue
                    if not name.isprintable():
                        skipped += 1
                        continue
                    try:
                        directory = entry.is_dir(follow_symlinks=False)
                        # Unmatched files need neither classification nor metadata.
                        # Directories still need the visibility check before descent.
                        match = (not needle or needle in lower) and (
                            not category or not directory and lower.endswith(suffixes))
                        if not directory and not match:
                            continue
                        if directory and name in visibility.BUILD and is_project is None:
                            is_project = visibility.project(fd)
                        kind = visibility.classify(name, directory, fd, lower=lower, is_project=is_project)
                        if kind and kind not in allowed:
                            continue
                        if directory and recursive:
                            queue.append(folder / name)
                        if not match:
                            continue
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        skipped += 1
                        continue
                    if category and not stat.S_ISREG(info.st_mode):
                        continue
                    if compact:
                        found.append(folder, name, info)
                    else:
                        found.append((folder / name, info))
        except OSError:
            if folder == base:
                raise
            skipped += 1
    return found, f"{skipped} unavailable entries skipped." if skipped else ""


class Files(FileMenu):
    def __init__(self, projects):
        self.p = projects
        self.access = Access(projects.lib.base)
        self.state = ("home", None, 0)
        self.stack = []
        self.parked = None
        self.visible = visibility.enabled(projects.session.db)
        self.grid = False
        self.selection = None
        self.clip = None
        self.sort = 0
        self.sorted_rows = None
        self.origin = None
        self.recent = []
        self.analysis = StorageUI(self)

    def go(self, view, data=None):
        self.stack.append(self.state)
        self.state = (view, data, 0)
        if view == "folder":
            self.sorted_rows = None
            budget = HISTORY_ROWS
            for i in range(len(self.stack)-1, -1, -1):
                kind, previous, offset = self.stack[i]
                if kind == "folder":
                    count = len(previous[3])
                    if count <= budget:
                        budget -= count
                    else:
                        self.stack[i] = ("rescan", previous[:3], offset)

    def back(self):
        if self.state[0]=="folder" and self.selection is not None:
            self.selection = None
            return True
        if self.stack:
            self.state = self.stack.pop()
            self.sorted_rows = None
            if self.state[0] == "rescan":
                _, params, offset = self.state
                # Keep a valid retry target even if the directory disappeared.
                self.state = ("folder", (*params, [], ""), offset)
                self.browse(*params, replace=True)
            elif self.state[0] == "reload":
                path,query,category = self.state[1]
                self.state = self.stack.pop()
                self.browse(path,query,category)
        elif self.origin:
            self.p.show(self.origin)
            self.origin = None
            self.state = ("home", None, 0)
            self.restore_browser()
        else:
            return False
        return True

    def reset(self):
        self.parked = None
        self.sorted_rows = None
        self.selection = None
        self.stack.clear()
        self.origin = None
        self.state = ("home", None, 0)

    def utility(self,origin,view):
        # A Settings/Storage detour must not replace a live folder or selection.
        if not self.origin and self.state[0] in ("folder","file","home","favourites","projects"):
            self.parked = self.stack,self.state,self.selection
        self.stack = []
        self.selection = None
        self.origin = origin
        self.state = (view,None,0)
        self.p.show("files")

    def restore_browser(self):
        if self.parked is not None:
            self.stack,self.state,self.selection = self.parked
            self.parked = self.origin = None

    def settings(self):
        self.utility("settings","menu")

    def project(self, key):
        self.reset()
        self.origin = "manage"
        self.p.show("files", key)
        self.browse(self.p.lib.source_root(key))

    def start_link(self):
        self.reset()
        self.origin = "import"
        self.p.show("files")

    def link(self, path):
        answer = self.p.window.prompt("Link folder", [("entry","Entry file · blank to detect")])
        if answer is not None:
            self.p.job("Checking project…",partial(self.p.lib.stage_link,path,answer["entry"]),self.p.review)

    def header(self):
        b = self.p.button
        view, data, _ = self.state
        root = view == "home" and not self.origin
        right = ""
        if view in ("home", "folder"):
            base = self.access.home if view == "home" else data[0]
            right = b("find", icon("search", "Search"), partial(self.search, base), "tool")
        if view=="folder" and self.selection is not None:
            return '<strong>Files</strong>'+b("cancel-select",icon("close")+"Cancel",self.back)
        if view in ("home","folder","file","projects") or view in VIEWS:
            label = LEVELS[self.access.level]
            right += b("permissions", icon("shield") + f"<span>{label}</span>", partial(self.go, "access"), "lock")
        if view in ("home","folder","file","projects"):
            right += b("more", icon("dots-file", "Files menu"), partial(self.go,"menu"), "tool more")
        if root:
            return self.p.launcher.app_bar("Files", right)
        left = b("f-back", icon("back", "Back") + "Files", self.p.session.back, "up-link")
        return left + '<div class="tools">' + right + "</div>"

    def home(self):
        b = self.p.button
        html = '<div class="categories">'
        for i, (label, (shape, colour, _)) in enumerate(GROUPS.items()):
            action = partial(self.go, "projects") if not i else partial(self.browse, self.access.home, "", label)
            html += b(f"category-{i}", badge(shape, colour) + label, action)
        html += '</div>' + self.analysis.shortcut()
        html += '<h2 class="file-heading">Locations</h2><div class="locations">'
        for i, (name, path) in enumerate(self.access.locations.items()):
            symbol = art("folder") if not i else badge(("folder","grid","port","down","shield")[i],
                                                        ("butter","peach","sky","mint","lilac")[i])
            html += b(f"location-{i}", symbol + "<span>" + name + "</span>" + icon("out"),
                      partial(self.browse, path), "file-row")
        html += '</div><small>Search and categories use Termux Home. Open any location to search inside it.</small>'
        if self.favourites():
            html += b("favourites",badge("star","butter")+"Favourites"+icon("out"),partial(self.go,"favourites"),"file-row")
        html += b("bin", badge("refresh","mint") + "Recycle bin", partial(self.go,"bin"), "file-row")
        if self.recent:
            html += '<h2 class="file-heading">Recently opened</h2>'
            for i, path in enumerate(self.recent):
                html += b(f"recent-file-{i}", icon("clock") + escape(path.name), partial(self.select, path), "file-row")
        if self.origin == "import":
            html = "<p>Open the project directory and choose Link folder.</p>" + html
        return html

    def browse(self, path, query="", category="", replace=False):
        def ready(result):
            if replace:
                last = max(0,len(result[0])-1)//PAGE*PAGE
                self.state = ("folder", (path, query, category, *result), min(self.state[2],last))
            else:
                self.go("folder", (path, query, category, *result))
        self.p.job("Searching…" if query or category else "Opening folder…",
                   partial(scan, self.access, path, self.visible, query, category, compact=True), ready)

    def search(self, path):
        answer = self.p.window.prompt("Search this folder and subfolders", [("query", "Name contains")])
        if answer and answer["query"]:
            self.browse(path, answer["query"])

    def change(self, key, value):
        setattr(self, key, value)
        self.state = (*self.state[:2], 0)

    def refresh(self):
        self.browse(*self.state[1][:3], replace=True)

    def folder(self, data, offset):
        path, query, category, rows, note = data
        b = self.p.button
        html = '<div class="crumbs">' + b("f-home", icon("grid", "Files"), self.reset)
        base = max((r for r in self.access.locations.values() if path.is_relative_to(r)), key=lambda r: len(r.parts))
        label = next(k for k, v in self.access.locations.items() if v == base)
        chain = [base]
        for part in path.relative_to(base).parts:
            chain.append(chain[-1] / part)
        for i, part in enumerate(chain):
            html += " › " + b(f"crumb-{i}", escape(part.name if i else label), partial(self.browse, part))
        html += "</div>"
        if category or query:
            html += "<h2>" + escape(category or f'Find “{query}”') + "</h2>"
        html += '<div class="file-tools">'
        html += b("sort-files", icon("sort") + ("Name","Newest","Size")[self.sort],
                  partial(self.go, "sort"))
        html += b("filters", "Filters", partial(self.go, "menu"))
        html += b("layout", icon("list" if self.grid else "grid", "Change view"), partial(self.change,"grid",not self.grid))
        html += b("reload-files", icon("refresh","Refresh"), self.refresh)
        html += "</div>"
        if note:
            html += "<small>" + note + "</small>"
        if not (query or category):
            html += '<div class="auto-actions">'+b("shell-here",icon("terminal")+"Terminal here",partial(self.p.terminals.review,path,"files"),"secondary")
            html += b("commands",icon("book")+"Commands",partial(self.p.automation.open,"files",path),"secondary")+"</div>"
        if not (query or category) and path not in self.access.locations.values() and self.access.required(path)==1:
            html += b("link-folder",icon("folder")+"Link folder",partial(self.link,path),"secondary")
        if self.access.level >= self.access.required(path) and not (query or category):
            html += b("new-file", icon("plus") + "New text file", partial(self.edit, path, True))
            html += b("mkdir", icon("folder") + "New folder", partial(self.named, "New folder", path),"mkdir")
        if self.selection is not None:
            html = self.selection_bar(rows)+'<div class="crumbs selection-path">'+escape(str(path))+'</div>'
        elif self.clip:
            html += self.paste_bar(path, query or category)
        elif rows:
            html += b("select-items",icon("select-file")+"Select items",self.begin,"select-start")
        if not rows:
            html += "<p>No matching entries.</p>"
        if self.sorted_rows is not rows or self.sorted_by!=self.sort:
            if isinstance(rows, FolderRows):
                rows.sort_by(self.sort)
            else:
                order = (lambda r:r[0].name.casefold(),lambda r:-r[1].st_mtime,lambda r:-r[1].st_size)[self.sort]
                rows.sort(key=lambda r:(not stat.S_ISDIR(r[1].st_mode),order(r)))
            self.sorted_rows,self.sorted_by = rows,self.sort
        html += '<div class="file-grid">' if self.grid else '<div class="file-list">'
        for i, (item, info) in enumerate(rows[offset:offset+PAGE]):
            directory = stat.S_ISDIR(info.st_mode)
            linked = stat.S_ISLNK(info.st_mode)
            shape, colour = FILE_BADGES.get(item.suffix.lower(), ("book","sky"))
            symbol = ('<span class="folder-shape"></span>' if directory else
                      badge("out", "lilac") if linked else badge(shape, colour))
            date = datetime.fromtimestamp(info.st_mtime).strftime("%d %b %Y · %H:%M")
            caption = str(item.parent.relative_to(path)) if (query or category) and item.parent != path else date
            detail = "Link" if linked else "" if directory else size(info.st_size)
            style = "file-row dot" if item.name.startswith(".") else "file-row"
            action = partial(self.browse if directory else self.select, item)
            pickable = directory or stat.S_ISREG(info.st_mode)
            hold = ""
            if self.selection is not None:
                action = partial(self.pick,item,info)
                checked = item in self.selection
                mark = "✓" if checked else "" if pickable else "–"
                symbol = '<i class="pick-circle">'+mark+'</i>'+symbol
                style += " choosing"+(" chosen" if checked else "")
            elif pickable and not self.clip:
                hold = ' data-select="'+self.p.session.prefix+f'pick-{i}"'
                self.p.actions[f"pick-{i}"] = partial(self.begin,item,info)
            pin = format(hash(item),"x")
            html += f'<div id="row-pick-{i}" data-pin="{pin}" class="file-entry"{hold}>'+b(f"item-{i}", symbol + "<span>" + escape(item.name) + "<small>" + escape(caption)
                      + "</small></span><small>" + detail + "</small>",
                      action, style)+"</div>"
        html += '</div><div class="row">'
        for title, start in (("Previous", offset-PAGE), ("Next", offset+PAGE)):
            if 0 <= start < len(rows):
                html += b("page-"+title, title, partial(setattr,self,"state",("folder",data,start)))
        return html + f"<small>{len(rows)} entries</small></div>"

    def select(self, path):
        with self.access.directory(path.parent) as fd:
            info = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Links and special files cannot be opened.")
        self.recent = ([path] + [x for x in self.recent if x != path])[:5]
        self.go("file", (path, info))

    def stage(self, path):
        def copy():
            return self.p.lib.stage_file(path.name, self.access.read(path)[0])
        self.p.job("Preparing a private copy…", copy, self.p.review)

    def file(self, path, info):
        b = self.p.button
        html = "<h1>" + escape(path.name) + "</h1><small>" + size(info.st_size) + "</small><pre>" + escape(str(path)) + "</pre>"
        if path.suffix.lower() in (".sh", ".bash"):
            html += b("run-script", icon("terminal") + "Run in terminal",
                      partial(self.p.terminals.review_script, path), "primary")
            html += "<small>Review a Bash launch in this folder. No import or executable flag needed.</small>"
        if path.suffix.lower() in RUNNABLE and info.st_size <= 262144:
            html += b("add-project", icon("plus") + "Add to Projects", partial(self.stage, path), "primary")
            html += "<p>Review a private copy of this file only. Sibling files and dependencies stay behind. Launch after installation.</p>"
        html += self.p.studio.options(path,info)
        html += b("ai-help",icon("chat")+"Ask about this file type",partial(self.p.ai.file,path,info),"secondary")
        required = self.access.required(path)
        if self.access.level >= required:
            html += self.operations({path: info})
        if required == 3:
            html += "<p>Managed app data stays read only.</p>"
        elif self.access.level >= required and info.st_size <= 16384:
            html += b("edit-text", "Simple text editor", partial(self.edit, path), "secondary")
        else:
            html += "<small>" + ("Protected location" if required == 2 else "Normal file") + "</small>"
        return html

    def edit(self, path, new=False, view=False):
        fields, old, initial = [], None, ""
        if new:
            fields.append(("name","File name"))
        else:
            raw, old = self.access.read(path, 16384)
            if b"\0" in raw:
                raise ValueError("Choose a UTF-8 text file.")
            initial = raw.decode("utf-8")
            if view:
                self.go("text", initial)
                return
        answer = self.p.window.prompt("New text file" if new else "Edit text", fields + [("content","UTF-8 · 16 KiB max")], initial)
        if answer is None:
            return
        if new:
            name = answer["name"]
            if not name or not name.isprintable() or Path(name).name != name or name in (".",".."):
                raise ValueError("Choose a file name without a path.")
            path = path / name
        if self.access.required(path) > self.access.level:
            raise PermissionError("Protected location. Review write access first.")
        self.go("save", (path, answer["content"], old))

    def save(self, path, content, old):
        self.access.save(path, content.encode(), old)
        self.back()
        if old:
            self.back()
        if self.state[0] == "folder":
            self.refresh()
        else:
            self.select(path)

    def grant(self, level):
        if level == 2 and self.access.level != 1:
            raise PermissionError("Enable normal writes first.")
        self.access.level = level
        self.back()

    def page(self):
        view, data, offset = self.state
        if view=="sort":
            def choose(index):
                self.back()
                self.change("sort",index)
            html = "<h1>Sort files</h1><p>Folders appear first.</p>"
            for i,(label,glyph) in enumerate((("Name","list"),("Newest first","clock"),("Largest first","layers"))):
                mark = icon("select-file","Selected") if self.sort==i else ""
                html += self.p.button(f"sort-{i}",icon(glyph)+"<span>"+label+"</span>"+mark,
                                      partial(choose,i),"option")
            return html
        if view in ("menu","bin","confirm-op","bin-item"):
            return self.menu_page(view,data,offset)
        if view in VIEWS:
            return self.analysis.page(view, data, offset)
        b = self.p.button
        if view == "home":
            return self.home()
        if view == "details":
            return self.details(data)
        if view == "favourites":
            return self.favourite_page()
        if view == "folder":
            return self.folder(data, offset)
        if view == "projects":
            html = "<h1>Workspace projects</h1>"
            for i, row in enumerate(self.p.lib.items()):
                html += b(f"project-{i}", badge("folder","peach") + escape(row["name"]),
                          partial(self.open_project,row["id"]), "file-row")
            return html + b("all-projects", "Open Projects", partial(self.p.show, "home"), "secondary")
        if view == "file":
            return self.file(*data)
        if view == "text":
            return "<h1>Text preview</h1><pre>" + escape(data) + "</pre>"
        if view == "save":
            path, content, old = data
            title = "Replace text?" if old else "Create file?"
            if self.access.required(path) == 2:
                title = "Write to protected location?"
            return ("<h1>" + title + "</h1><pre>" + escape(str(path)) + "</pre><h2>New contents</h2><pre>"
                    + escape(content or "(empty)") + "</pre>" + b("commit-file", "Replace file" if old else "Create file",
                    partial(self.save,*data), "primary") + b("cancel-save","Cancel",self.back,"secondary"))
        if view == "unlock":
            warning = ("Editing Termux system files or hidden configuration can break your installation."
                       if data == 2 else "Allow edits, moves and recycle bin operations in normal locations.")
            return ("<h1>" + LEVELS[data] + "?</h1><p>" + warning + " Review each save. Access resets on app restart.</p>"
                    + b("grant", "Allow for this session", partial(self.grant,data), "primary")
                    + b("cancel-grant","Cancel",self.back,"secondary"))
        level = self.access.level
        html = ("<h1>File write access</h1><p>Files starts read only. These controls apply to the file manager. "
                "Launched code still has Termux permissions.</p>")
        for i, label in enumerate(("Normal files", "Protected system locations"),1):
            on = level >= i
            text = badge("shield", "mint" if on else "butter") + label + (" · On" if on else " · Off")
            if level < i-1:
                html += '<div class="file-row">' + text + "</div><small>Enable normal writes first.</small>"
            else:
                action = partial(setattr,self.access,"level",i-1) if on else partial(self.go,"unlock",i)
                html += b(f"level-{i}", text, action, "file-row")
        return html + "<p>System, hidden and Android folders need both permissions. Managed app data stays read only. Links are blocked.</p>"

    def open_project(self, key):
        self.browse(self.p.lib.source_root(key))
