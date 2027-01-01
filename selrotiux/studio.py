"""Local viewers and a staged UTF-8 editor. Only native review actions write files."""
import base64
import csv
from html import escape
import io
import json
import re
import sqlite3
import zipfile
from functools import partial

from .launcher import icon

LIMIT = 128 * 1024
SPECIAL = {".db":"SQLite", ".sqlite":"SQLite", ".sqlite3":"SQLite", ".zip":"ZIP",
           ".png":"PNG", ".jpg":"JPEG", ".jpeg":"JPEG", ".webp":"WebP"}
FORMATS = {".json":"JSON", ".md":"Markdown", ".markdown":"Markdown", ".csv":"CSV",
           ".py":"Python", ".js":"JavaScript", ".mjs":"JavaScript", ".cjs":"JavaScript",
           ".css":"CSS", ".html":"HTML", ".sh":"Shell", ".log":"Log"}


def markdown(text):
    html = []
    code = False
    for line in text.splitlines()[:1500]:
        if line.startswith("\x60\x60\x60"):
            html.append("</pre>" if code else "<pre>")
            code = not code
            continue
        if code:
            html.append(escape(line) + "\n")
            continue
        tag = "p"
        match = re.match(r"^(#{1,4})\s+(.+)",line)
        if match:
            tag,line = "h"+str(len(match[1])),match[2]
        elif line.startswith(("- ","* ")):
            line = "• " + line[2:]
        elif line.startswith("> "):
            tag,line = "blockquote",line[2:]
        line = re.sub(r"\*\*([^*\n]+)\*\*",r"<strong>\1</strong>",escape(line))
        line = re.sub(r"\x60([^\x60]+)\x60",r"<code>\1</code>",line)
        html.append(f"<{tag}>{line}</{tag}>")
    return "".join(html) + ("</pre>" if code else "")


def table(rows):
    result = '<div class="sheet"><table>'
    for i,row in enumerate(rows):
        if i > 50:
            break
        cell = "td" if i else "th"
        result += "<tr>" + "".join(f"<{cell}>{escape(str(v)[:120])}</{cell}>" for v in row[:12]) + "</tr>"
    return result + "</table></div><small>Preview · up to 51 rows and 12 columns</small>"


def database(data):
    if not data.startswith(b"SQLite format 3\0") or not hasattr(sqlite3.Connection,"deserialize"):
        raise ValueError("SQLite snapshot unavailable on this runtime.")
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(data)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 262144)
        steps = iter(range(2000))
        db.set_progress_handler(lambda: next(steps,None) is None,1000)
        html = "<p>Read-only copy · saved tables only. Pending WAL changes may be missing.</p>"
        for schema,name,kind,*_ in db.execute("PRAGMA table_list").fetchall()[:50]:
            if schema != "main" or kind != "table" or name.startswith("sqlite_"):
                continue
            cursor = db.execute('SELECT * FROM "' + name.replace('"','""') + '" LIMIT 10')
            rows = [[c[0] for c in cursor.description]]
            for row in cursor:
                rows.append(["Binary" if isinstance(v,bytes) else str(v)[:80] for v in row[:12]])
            html += "<details><summary>" + escape(name) + "</summary>" + table(rows) + "</details>"
            if len(html)>120000:
                break
        return html
    finally:
        db.close()


def preview(kind,data):
    if kind == "SQLite":
        return database(data)
    if kind == "ZIP":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            rows = [[i.filename,i.file_size] for i in z.infolist()[:50]]
            return f"<p>{len(z.filelist)} entries · no extraction</p>" + table([["Entry","Bytes"],*rows])
    if kind in ("PNG","JPEG","WebP"):
        encoded = base64.b64encode(data).decode("ascii")
        return f'<img alt="Local image" src="data:image/{kind.lower()};base64,{encoded}">'
    text = data.decode("utf-8-sig")
    if "\0" in text:
        raise ValueError("Choose a UTF-8 text file.")
    if kind == "Markdown":
        return '<article class="markdown">'+markdown(text)+"</article>"
    if kind == "CSV":
        return table(csv.reader(io.StringIO(text)))
    if kind == "JSON":
        obj = json.loads(text)
        text = json.dumps(obj,ensure_ascii=True,indent=2)
    return '<pre class="reader">'+escape(text[:LIMIT])+"</pre>"


class Studio:
    def __init__(self, projects):
        self.p = projects
        self.chunks = []
        self.editable = False
        self.tabs = []

    def options(self,path,info):
        suffix = path.suffix.lower()
        kind = SPECIAL.get(suffix,FORMATS.get(suffix,"Text"))
        b = self.p.button
        html = ""
        if suffix in SPECIAL or (suffix in (".md",".markdown",".csv",".json") and info.st_size):
            limit = 1048576 if kind in ("PNG","JPEG","WebP") else 8388608 if suffix in SPECIAL else LIMIT
            if info.st_size <= limit:
                html += b("preview-file",icon("book")+"View "+kind,partial(self.view,path,kind,limit),"secondary")
            else:
                html += f"<small>{kind} preview limit · {limit//1024} KiB</small>"
        if suffix not in SPECIAL:
            if info.st_size <= LIMIT:
                html += b("open-code",icon("static")+"Open editor",partial(self.open,path),"secondary")
            else:
                html += "<small>Editor limit · 128 KiB</small>"
        return html

    def view(self,path,kind,limit):
        def task():
            raw,_ = self.p.files.access.read(path,limit)
            return preview(kind,raw)
        def done(html):
            self.path,self.kind,self.html = path,kind,html
            self.editable = False
            self.p.show("studio")
        self.p.job("Opening "+kind+"…",task,done)

    def open(self,path):
        access = self.p.files.access
        raw,info = access.read(path,LIMIT)
        if b"\0" in raw:
            raise ValueError("Choose a UTF-8 text file.")
        text = raw.decode("utf-8-sig")
        self.bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
        self.newline = "\r\n" if "\r\n" in text else "\n"
        self.original = self.text = text.replace("\r\n","\n").replace("\r","\n")
        self.path,self.info = path,info
        self.tabs = ([path] + [p for p in self.tabs if p != path])[:6]
        self.kind = FORMATS.get(path.suffix.lower(),"Text")
        self.editable = access.level >= access.required(path) and self.p.session.javascript
        self.html = ""
        self.linked = None
        with self.p.lib.db() as db:
            links = db.execute("SELECT project,path FROM linked_roots JOIN projects ON id=project WHERE archived=0")
            matches = [(len(root),key) for key,root in links if path.is_relative_to(root)]
            if matches:
                self.linked = max(matches)[1]
        self.p.show("studio")

    def back(self):
        self.chunks.clear()
        if self.p.session.page == "draft":
            self.p.show("studio")
        else:
            self.p.show("files")

    def receive(self,message):
        """Receive only sequential, bounded draft fragments. No filesystem operations."""
        if not self.editable or self.p.session.page != "studio":
            raise ValueError("Editor locked.")
        match = re.fullmatch(r"([0-9]{1,3})-([01])-([A-Za-z0-9_=-]{0,4096})",message)
        if not match or int(match[1]) != len(self.chunks) or len(self.chunks)>=44:
            raise ValueError("Draft transfer interrupted.")
        self.chunks.append(match[3])
        if match[2] == "0":
            return False
        raw = base64.b64decode("".join(self.chunks),altchars=b"-_",validate=True)
        self.chunks.clear()
        if len(raw)>LIMIT or b"\0" in raw:
            raise ValueError("Use UTF-8 up to 128 KiB.")
        self.text = raw.decode()
        self.p.show("draft")
        return True

    def save(self,run=False):
        data = self.bom + self.text.replace("\n",self.newline).encode()
        access = self.p.files.access
        if not self.editable:
            raise PermissionError("Editor locked.")
        if self.text != self.original:
            access.save(self.path,data,self.info)
        self.open(self.path)
        if run and self.linked:
            self.p.open(self.linked)

    def page(self,page):
        b = self.p.button
        if page == "draft":
            html = "<h1>Review changes</h1><small>"+escape(str(self.path))+"</small>"
            html += b("save-code","Save",self.save,"primary")
            if self.linked:
                html += b("save-run","Save and open project",partial(self.save,True),"secondary")
            return html + "<h2>New contents</h2><pre>"+escape(self.text or "(empty)")+"</pre>"
        self.chunks.clear()
        name = escape(self.path.name)
        html = f'<div class="doc-title"><span>{escape(self.kind)}</span><strong>{name}</strong></div>'
        if self.html:
            return html+self.html
        changed = int(self.text != self.original)
        if len(self.tabs)>1:
            html += '<div class="open-tabs">'
            for i,tab in enumerate(self.tabs):
                if tab != self.path:
                    html += b(f"doc-{i}",escape(tab.name),partial(self.open,tab))
            html += '</div>'
        html += f'<div id="codepad" data-prefix="{self.p.session.prefix}" data-changed="{changed}">'
        html += '<div class="padtools"><button id="find">Find</button>'
        if self.editable:
            html += '<button id="undo">Undo</button><button id="redo">Redo</button><button id="indent">Tab</button><button id="review">Review</button>'
        else:
            html += '<small>Read only · enable writes and JavaScript to edit</small>'
        html += '</div><div id="lookup" hidden><input placeholder="Find" id="term"><button id="next">Next</button>'
        if self.editable:
            html += '<input placeholder="Replace with" id="sub"><button id="replace">Replace</button>'
        html += '<input placeholder="Line number" type="number" min="1" id="line"><button id="jump">Go to</button>'
        html += '</div><div class="canvas"><pre id="numbers"></pre><pre id="paint" aria-hidden="true"></pre>'
        html += '<textarea aria-label="Source" wrap="off" id="source" spellcheck="false" autocorrect="off" autocapitalize="off" readonly>'
        html += "\n"+escape(self.text)+'</textarea></div><small id="position">Text preview</small>'
        return html + '<div id="leave" hidden><strong>Discard unsaved changes?</strong><button id="stay">Keep editing</button><button id="discard">Discard</button></div></div>'
