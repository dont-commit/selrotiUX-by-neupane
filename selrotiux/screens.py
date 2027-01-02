"""Per-window display state. No saved HTML, capabilities or inputs on disk."""
from collections import OrderedDict
from dataclasses import dataclass, field
from hashlib import blake2s
import json
import re
import secrets
import time


def key(session):
    """Only browsing contexts can be restored. An approval always starts at the top."""
    p, page = session.projects, session.page
    if page == "home":
        ui = p.launcher
        context = ui.collection, ui.filter, ui.query, ui.offset
    elif page == "files":
        f = p.files
        view, data, offset = f.state
        if view == "folder":
            context = (view, *data[:3], offset, f.sort, f.grid, sorted(f.visible))
        elif view == "file":
            context = view, data[0]
        elif view in ("menu","home","projects","bin","favourites","largest","usage","analyzer","cleaner"):
            context = view, offset, f.origin
        else:
            return ""
    elif page=="studio" and not p.studio.html:
        context = p.studio.path, p.studio.editable
    elif page in ("packages","dependencies"):
        pkg = p.packages
        context = pkg.query, pkg.filter, pkg.offset, p.current if page=="dependencies" else None
    elif page == "services":
        context = p.services.offset
    elif page in ("manage","logs","versions","rules","git","commits","diagnostics"):
        context = p.current
    elif page == "ai-mini":
        context = p.ai.apps.key, id(p.ai.apps.spec)
    elif page == "ai-builder":
        context = p.ai.library.build_id
    elif page in ("dashboard","settings","widgets","order","folders","commands","sessions",
                  "distros","ai-apps","ai-memory","ai-tasks","ai","ai-settings","ai-setup","schedules"):
        context = ()
    else:
        return ""
    return blake2s(repr((page,context)).encode("utf-8","surrogatepass"),
                   key=session.display_salt,digest_size=10).hexdigest()


@dataclass
class Frame:
    page: str
    prefix: str
    key: str
    title: str
    theme: str
    focus: str
    styles: tuple
    markup: str
    token: str = field(default_factory=lambda:secrets.token_hex(10))

    def metadata(self, y=0):
        return dict(page=self.page, key=self.key, title=self.title, theme=self.theme,
                    focus=self.focus, token=self.token, prefix=self.prefix, y=y)


def splice(old,new):
    """One contiguous edit. JS indexes UTF-16 code units, including emoji pairs."""
    size = min(len(old),len(new))
    start = 0
    while start+64<=size and old[start:start+64]==new[start:start+64]:
        start += 64
    end = 0
    while start+end+64<=size and old[len(old)-end-64:len(old)-end]==new[len(new)-end-64:len(new)-end]:
        end += 64
    if start+end<128:
        return new
    def units(text):
        return len(text.encode("utf-16-le"))//2
    return [units(new[:start]),units(new[len(new)-end:]),new[start:len(new)-end]]


class Display:
    """Acknowledge a mounted frame before sending deltas to its document."""
    def __init__(self):
        self.positions = OrderedDict()
        self.reset()

    def reset(self):
        self.frame = self.deadline = None
        self.sent_styles = set()
        self.searching = self.overlay = self.ready = self.delta = self.sheets = False

    def event(self,msg):
        if not self.frame or not isinstance(msg,str):
            return False
        if msg=="selrotiux:sheets:"+self.frame.token:
            self.sheets = True
            return True
        if msg=="selrotiux:mounted:"+self.frame.token:
            self.ready = True
            self.deadline = None
            return True
        if msg in ("selrotiux:overlay:0:"+self.frame.token, "selrotiux:overlay:1:"+self.frame.token):
            self.overlay = msg.startswith("selrotiux:overlay:1:")
            return True
        if self.frame.page in ("home","settings") and msg in ("selrotiux:search:0","selrotiux:search:1"):
            self.searching = msg.endswith("1")
            return True
        match = re.fullmatch(r"selrotiux:offset:([a-f0-9]{20}):([0-9]{1,7})",msg)
        if match:
            # Only a small scroll coordinate for a previously rendered screen.
            if match[1] in self.positions:
                self.positions[match[1]] = int(match[2])
            return True
        return False

    def deliver(self,frame,asset):
        previous = self.frame
        self.frame = frame
        self.searching = self.overlay = self.sheets = False
        if frame.key:
            if frame.focus == "top":
                self.positions.pop(frame.key, None)
            self.positions[frame.key] = self.positions.pop(frame.key,0)
            if len(self.positions)>48:
                self.positions.popitem(last=False)
        # Rapid successive paints share WebView's ordered queue. Each update
        # requires its predecessor's token, so a missing one triggers recovery.
        if not previous or (not self.ready and self.deadline is None):
            self.ready = self.delta = False
            self.deadline = None
            return None
        data = frame.metadata(self.positions.get(frame.key,0))
        data["from"] = previous.token
        if previous.styles!=frame.styles:
            # Only static packaged styles, never page markup or action URLs.
            if frame.styles:
                data["styleKey"] = " ".join(frame.styles)
            if not frame.styles or frame.styles not in self.sent_styles:
                data["css"] = "".join(asset(name) for name in frame.styles)
                self.sent_styles.add(frame.styles)
        data["body"] = frame.markup
        if self.delta and frame.key and previous.key==frame.key:
            data["body"] = splice(previous.markup.replace(previous.prefix,frame.prefix), frame.markup)
        self.ready = False
        self.delta = True
        self.deadline = time.monotonic()+1.5
        # Only packaged code runs. The entire screen is a JSON argument.
        return "window.selrotiPaint?.("+json.dumps(data,ensure_ascii=True,separators=(",",":"))+")"
