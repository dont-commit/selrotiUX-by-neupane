"""Files options and reviewed operations shared by detail and selection views."""
from datetime import datetime
import shutil
import stat
import subprocess
from pathlib import Path
from functools import partial
from html import escape
from . import file_ops, visibility
from .launcher import icon


class FileMenu:
    def toggle_filter(self, key):
        self.sorted_rows = None
        self.parked = None
        self.visible = visibility.toggle(self.p.session.db, key)
        self.p.studio.tabs.clear()
        self.recent.clear()
        # Drop cached results so Back cannot reveal a disabled class.
        folder = next((state for state in reversed(self.stack) if state[0] in ("folder","reload","rescan")), None)
        self.stack.clear()
        if folder:
            path, query, category = folder[1][:3]
            base = max((r for r in self.access.locations.values() if path.is_relative_to(r)), key=lambda r: len(r.parts))
            current = base
            for part in path.relative_to(base).parts:
                with self.access.directory(current) as fd:
                    kind = visibility.classify(part,True,fd)
                if kind and kind not in self.visible:
                    break
                current /= part
            path = current
            self.stack.append(("home",None,0))
            self.stack.append(("reload",(path,query,category),0))
        elif not self.origin:
            self.stack.append(("home",None,0))

    def begin(self,path=None,info=None):
        self.selection = {}
        if path is not None:
            self.pick(path,info)

    def pick(self,path,info):
        if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ValueError("Links and special files cannot be selected.")
        if path in self.selection:
            del self.selection[path]
        else:
            self.selection[path] = info
        from .files import PAGE
        _, data, offset = self.state
        for index,(item,_) in enumerate(data[3][offset:offset+PAGE]):
            if item==path:
                self.p.launcher.focus = "pick-"+str(index)
                break

    def all_items(self,rows):
        return {path:info for path,info in rows if stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)}

    def toggle_all(self,rows,full):
        self.selection = {} if full else self.all_items(rows)

    def selection_bar(self,rows):
        from .files import size, FolderRows
        count = rows.selectable if isinstance(rows,FolderRows) else len(self.all_items(rows))
        full = count > 0 and len(self.selection)==count
        total = sum(info.st_size for info in self.selection.values() if stat.S_ISREG(info.st_mode))
        folders = sum(stat.S_ISDIR(info.st_mode) for info in self.selection.values())
        note = size(total) if len(self.selection)>folders else ""
        if folders:
            note += (" + " if note else "") + str(folders)+(" folder" if folders==1 else " folders")
        html = f'<div class="pick-summary"><h1>{len(self.selection)} selected</h1><small>{note or "Tap items to select"}</small></div>'
        html += '<div class="row selection-tools">'+self.p.button("pick-all",("Deselect all" if full else f"All · {count}"),
                partial(self.toggle_all,rows,full),"check-all")
        html += self.p.button("permissions",icon("shield")+("Write access" if self.access.level else "Read only"),
                              partial(self.go,"access"),"lock")+"</div>"
        return html+(self.selection_actions() if self.selection else "")

    def selection_actions(self):
        b = self.p.button
        items = tuple(self.selection.items())
        html = '<div class="pick-dock">'
        for key,label,glyph in (("move","Move","move-file"),("copy","Copy","copy-file"),("recycle","Recycle","bin-file")):
            html += b(key,icon(glyph)+label,partial(self.write_action,key,items),"pick-command")
        html += '<details class="pick-more"><summary>'+icon("dots-file")+'More</summary><div class="pick-sheet">'
        html += b("details",icon("list")+"Details",partial(self.go,"details",items))
        html += b("copy-path",icon("copy-file")+("Copy path" if len(items)==1 else "Copy paths"),partial(self.copy_paths,items))
        if len(items)==1:
            path,info = items[0]
            folder = stat.S_ISDIR(info.st_mode)
            html += b("open-selected",icon("out")+("Open folder" if folder else "Open file"),partial(self.open_selected,path,folder))
            if not folder and path.suffix.lower() in (".sh",".bash"):
                html += b("run-script",icon("play")+"Run in terminal",partial(self.p.terminals.review_script,path))
            html += b("rename",icon("edit-file")+"Rename",partial(self.write_action,"rename",items))
            html += b("terminal-selected",icon("terminal")+"Terminal here",partial(self.p.terminals.review,path if folder else path.parent,"files"))
        fav = self.favourites()
        remove = all(str(path) in fav for path,_ in items)
        html += b("favourite-files",icon("star",filled=remove)+("Remove from favourites" if remove else "Add to favourites"),
                  partial(self.favourite,items,remove))
        return html+"</div></details></div>"

    def write_action(self,action,items):
        if any(self.access.required(path)>2 for path,_ in items):
            raise ValueError("Managed app data stays read only.")
        if any(self.access.level<self.access.required(path) for path,_ in items):
            self.go("access")
            self.p.error = "Review write access, then go back and choose the action again."
            return
        for path,_ in items:
            file_ops.guard(self.access,path)
        if action=="rename":
            self.named("Rename",items[0][0].parent,items)
        elif action=="recycle":
            self.review_op("Recycle",items,None)
        else:
            self.clipboard(action.title(),items)

    def open_selected(self,path,folder):
        self.selection = None
        (self.browse if folder else self.select)(path)

    def copy_paths(self,items):
        paths = "\n".join(str(path) for path,_ in items)
        def task():
            tool = shutil.which("termux-clipboard-set")
            if not tool:
                raise ValueError("Copy path requires Termux:API.")
            subprocess.run([tool],input=paths.encode(),capture_output=True,timeout=8,check=True)
        self.p.job("Copying paths…",task,lambda _:self.p.window.conn.toast("Copied to clipboard",False))

    def favourites(self):
        db = self.p.session.db
        return [row[0] for row in db.execute("SELECT path FROM favourite_files ORDER BY rowid DESC")]

    def favourite(self,items,remove):
        db = self.p.session.db
        with db:
            sql = "DELETE FROM favourite_files WHERE path=?" if remove else "INSERT OR IGNORE INTO favourite_files VALUES(?)"
            db.executemany(sql,[(str(path),) for path,_ in items])
            if db.execute("SELECT count(*) FROM favourite_files").fetchone()[0]>64:
                raise ValueError("Choose up to 64 favourites.")
        self.selection = None
        self.p.window.conn.toast("Removed from favourites" if remove else "Added to favourites",False)

    def favourite_page(self):
        html = "<h1>Favourites</h1>"
        for i,raw in enumerate(self.favourites()):
            path = Path(raw)
            try:
                base = self.access.root(path)
                parts = path.relative_to(base).parts
                if not parts:
                    raise ValueError("Invalid favourite")
                for part in parts:
                    with self.access.directory(base) as parent:
                        info = file_ops.inspect(parent,part)
                        folder = stat.S_ISDIR(info.st_mode)
                        kind = visibility.classify(part,folder,parent)
                        if kind and kind not in self.visible:
                            raise ValueError("Filtered")
                    base /= part
            except (OSError,ValueError):
                label = "<small>Missing or filtered favourite</small>"
            else:
                label = self.p.button(f"fav-{i}",icon("folder" if folder else "book")+"<span>"+escape(path.name)+
                         "<small>"+escape(str(path.parent))+"</small></span>",partial(self.open_selected,path,folder),"file-row")
            html += '<div class="row">'+label+self.p.button(f"unfav-{i}",icon("star","Remove favourite",True),
                    partial(self.favourite,((path,None),),True),"tool")+"</div>"
        return html+"<p>Select files or folders, then choose More → Add to favourites.</p>"

    def details(self,items):
        from .files import size
        html = "<h1>Details</h1>"
        for path,info in items[:64]:
            mode = stat.filemode(info.st_mode)
            count = "Folder" if stat.S_ISDIR(info.st_mode) else size(info.st_size)
            modified = datetime.fromtimestamp(info.st_mtime).strftime("%d %b %Y · %H:%M")
            html += f"<h2>{escape(path.name)}</h2><small>{count} · {modified}</small><pre>{escape(str(path))}\n{mode}</pre>"
        return html+("<p>Showing the first 64 entries.</p>" if len(items)>64 else "")


    def operations(self, selected):
        b = self.p.button
        items = tuple(selected.items())
        html = '<div class="ops">'
        for action in ("Copy","Move"):
            html += b(action.lower(),action,partial(self.clipboard,action,items))
        if len(items) == 1:
            html += b("rename","Rename",partial(self.named,"Rename",items[0][0].parent,items))
        return html + b("recycle","Recycle",partial(self.review_op,"Recycle",items,None)) + "</div>"

    def clipboard(self, action, items):
        self.selection = None
        self.clip = (action,items)
        if self.state[0] == "file":
            self.back()

    def paste_bar(self, folder, searching):
        action, items = self.clip
        html = f'<div class="file-tools"><b>{action} · {len(items)}</b>'
        if not searching:
            html += self.p.button("paste","Paste here",partial(self.review_op,action,items,folder))
        return html + self.p.button("cancel-clip","Cancel",partial(setattr,self,"clip",None)) + "</div>"

    def named(self, action, parent, items=()):
        value = self.p.window.prompt(action,[("name","New name")])
        if value:
            name = file_ops.check_name(value["name"])
            self.review_op(action,items,parent / file_ops.check_name(name))

    def review_op(self, action, items, dest):
        self.selection = None
        self.go("confirm-op",(action,items,dest))

    def finish_op(self, result):
        self.parked = None
        self.clip = None
        self.recent.clear()
        if self.state[0] == "bin-item":
            self.back()
            self.state = ("bin",None,0)
            self.stack = [("home",None,0)]
            return
        folder = next((s for s in reversed(self.stack) if s[0] == "folder"),None)
        self.reset()
        if folder:
            self.browse(*folder[1][:3])

    def perform(self, action, items, dest):
        def task():
            try:
                file_ops.apply(self.access,action,items,dest)
            except (OSError,ValueError) as e:
                return str(e)
        def done(error):
            if error:
                self.clip = None
                self.reset()
                self.p.error = error + " Check the folder. Earlier items may have completed."
            else:
                self.finish_op(None)
        self.p.job(action + "…",task,done)

    def menu_page(self,view,data,offset):
        b = self.p.button
        if view == "menu":
            html = "<h1>Files</h1>"
            if self.stack and self.stack[-1][0] == "folder":
                base = self.stack[-1][1][0]
                html += b("analyze-folder",icon("dash")+"Analyze this folder"+icon("out"),
                          partial(self.analysis.scan,base),"option")
            html += b("analyzer",icon("layers")+"Storage analyzer"+icon("out"),partial(self.go,"analyzer"),"option")
            html += b("permissions",icon("shield")+"File write access"+icon("out"),partial(self.go,"access"),"option")
            html += b("bin",icon("refresh")+"Recycle bin"+icon("out"),partial(self.go,"bin"),"option")
            html += "<h2>Show in Files</h2><p>These filters change listings and search results only. Each item uses one category.</p>"
            for key,(name,description) in visibility.FILTERS.items():
                active = key in self.visible
                label = f'<span>{name}<small>{description}</small></span>'
                label += '<b class="switch on">On</b>' if active else '<b class="switch">Off</b>'
                html += b("filter-"+key,label,partial(self.toggle_filter,key),"option")
            return html
        if view == "confirm-op":
            action,items,dest = data
            html = "<h1>" + action + "?</h1>"
            if items:
                html += "<pre>" + escape("\n".join(str(path) for path,_ in items)) + "</pre>"
            if dest:
                html += "<h2>Destination</h2><pre>" + escape(str(dest)) + "</pre>"
            html += "<p>Folders include all contents, even filtered files. Existing names won’t be replaced.</p>"
            if action == "Recycle":
                html += "<p>Restore later from the recycle bin. Shared files remain on shared storage.</p>"
            return (html + b("confirm-op",action,partial(self.perform,*data),"primary")
                    + b("cancel-op","Cancel",self.back,"secondary"))
        if view == "bin":
            rows = file_ops.records(self.access)
            html = "<h1>Recycle bin</h1><p>Items stay here until restored or permanently deleted.</p>"
            if not rows:
                return html + "<h2>Your bin is empty</h2>"
            for i,record in enumerate(rows[offset:offset+30]):
                _,path,at,_,_ = record
                label = escape(path.name) + "<small>" + datetime.fromtimestamp(at).strftime("%d %b %Y · %H:%M") + "</small>"
                html += b(f"bin-{i}","<span>"+label+"</span>"+icon("out"),partial(self.go,"bin-item",(record,False)),"option")
            for start,title in ((offset-30,"Previous"),(offset+30,"Next")):
                if 0 <= start < len(rows):
                    html += b("bin-"+title,title,partial(setattr,self,"state",("bin",None,start)),"secondary")
            return html
        record,erase = data
        html = "<h1>" + ("Delete forever?" if erase else escape(record[1].name)) + "</h1><pre>" + escape(str(record[1])) + "</pre>"
        if self.access.level < self.access.required(record[1]):
            return html + b("permissions","Review write access",partial(self.go,"access"),"secondary")
        job = partial(self.p.job,"Updating bin…",partial(file_ops.recover,self.access,record,erase),self.finish_op)
        if erase:
            return html + "<p>This removes all contents permanently, including filtered files.</p>" + b("erase","Delete forever",job,"primary")
        return (html + "<p>Restore to the original folder. Existing names are never overwritten.</p>"
                + b("restore","Restore",job,"primary")
                + b("delete-bin","Delete permanently…",partial(self.go,"bin-item",(record,True)),"secondary"))
