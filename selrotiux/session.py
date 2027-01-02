"""State transitions shared by the Android UI and host tests."""
from dataclasses import replace
import secrets

from . import storage
from .projects import Projects
from .terminal import PAGES
from .packages import PAGES as PACKAGE_PAGES
from .services import PAGES as SERVICE_PAGES
from .git_ui import PAGES as GIT_PAGES
from .automation_ui import PAGES as AUTO_PAGES
from .distros import PAGES as DISTRO_PAGES
from .doctor_ui import PAGES as DOCTOR_PAGES
from .ai_ui import PAGES as AI_PAGES

from .navigation import TABS


class Session:
    def __init__(self, db):
        self.db = db
        self.prefs = storage.read(db)
        self.page = "welcome" if self.prefs.mode == "unset" else "home"
        self.pending_mode = None
        self.javascript = True
        self.display_salt = secrets.token_bytes(16)
        self.projects = Projects(self)
        self.renew()

    def renew(self):
        self.prefix = "selroti://app/" + secrets.token_hex(16) + "/"

    def actions(self):
        return self.basic_actions() | set(self.projects.actions)

    def basic_actions(self):
        if self.page == "welcome":
            return {"setup"}
        if self.page == "setup":
            return {"strict", "standard", "back"}
        if self.page == "sample":
            return {"include", "skip", "back"}
        if self.page == "home":
            return {"grid", "list", "open" if self.prefs.sample == "yes" else "add"}
        if self.page == "rang":
            return {"back", *storage.CHOICES["palette"]}
        if self.page == "settings":
            return {"strict", "standard", "add", "hide", *storage.CHOICES["theme"],
                    *storage.CHOICES["text_size"], *storage.CHOICES["motion"]}
        if self.page == "confirm":
            return {"approve", "back"}
        return {"refresh"} if self.page == "dashboard" else set()

    def decode(self, url):
        if isinstance(url, str) and len(url) <= 128 and url.startswith(self.prefix):
            action = url[len(self.prefix):]
            if action in self.actions():
                return action
        return None

    def update(self, **changes):
        new = replace(self.prefs, **changes)
        storage.save(self.db, self.prefs, new)
        self.prefs = new

    def local_connect(self):
        if getattr(self,"browser",False) or getattr(self,"safe_mode",False):
            raise ValueError("Open Local Connect on the phone.")
        if not getattr(self, "connect", None):
            from .connect_ui import Connect
            self.connect = Connect(self)
        self.connect.open()

    def back(self):
        if self.page=="connect" and getattr(self,"connect",None):
            if self.connect.pending_visit:
                self.connect.pending_visit = None
            elif self.connect.manage:
                self.connect.manage = False
            elif self.connect.resetting:
                self.connect.resetting = False
            else:
                self.page = self.connect.origin
            return
        if self.page in AI_PAGES:
            return self.projects.ai.back()
        if self.page in DISTRO_PAGES:
            return self.projects.distros.back()
        self.projects.error = ""
        if self.page in AUTO_PAGES:
            self.projects.automation.back()
            return
        if self.page in DOCTOR_PAGES:
            self.projects.doctor.back()
            return
        if self.page in GIT_PAGES:
            self.projects.git.back()
            return
        if self.page in PAGES:
            self.projects.terminals.back()
            return
        if self.page in ("studio","draft"):
            self.projects.studio.back()
            return
        if self.page == "dashboard":
            live = any(not item.closed.is_set() for item in self.projects.terminals.items)
            self.page = "exit-terminals" if live else "exit"
            return
        if self.page == "files" and self.projects.files.back():
            return
        ui = self.projects.launcher
        if (self.page in ("drawer", "order", "assign", "folders", "dissolve", "widgets", "icons", "resource")
                or (self.page == "home" and (ui.filter != "all" or ui.collection or ui.query or ui.offset))):
            ui.back()
            return
        if self.page in SERVICE_PAGES or self.page in PACKAGE_PAGES or self.page in self.projects.tools.parents or self.page in ("review", "logs", "authorize", "remove", "trust", "manage", "import"):
            self.projects.back()
            return
        self.page = {"setup": "welcome", "sample": "setup", "confirm": "settings",
                     "welcome": "exit", "home": "dashboard", "files": "dashboard",
                     "settings": "dashboard", "connect": "settings", "navigation-guide": "settings"}.get(self.page, "home")

    def destination(self, name):
        if name == self.page:
            if name == "home":
                self.projects.launcher.select("all")
            elif name == "files":
                self.projects.files.reset()
            self.projects.launcher.focus = "top"
        self.tab(name)

    def tab(self, name):
        if name in TABS and self.prefs.mode != "unset":
            if self.page=="files" and name!="files":
                self.projects.files.restore_browser()
            self.projects.error = ""
            self.page = name

    def apply(self, action):
        if action not in self.actions():
            raise ValueError("Action unavailable")
        if action in self.projects.actions:
            self.projects.error = ""
            self.projects.actions[action]()
        elif action == "back":
            self.back()
        elif action == "setup":
            self.page = "setup"
        elif action in ("strict", "standard"):
            if self.page == "setup":
                self.pending_mode = action
                self.page = "sample"
            elif action == "standard" and self.prefs.mode == "strict":
                self.page = "confirm"
            else:
                self.update(mode=action)
        elif action == "approve":
            self.update(mode="standard")
            self.page = "settings"
        elif action in ("include", "skip"):
            self.update(mode=self.pending_mode, sample="yes" if action == "include" else "no")
            self.page = "home"
        elif action in ("grid", "list"):
            self.update(layout=action)
        elif action in ("add", "hide"):
            self.update(sample="yes" if action == "add" else "no")
        elif action == "open":
            self.page = "rang"
        elif action == "refresh":
            ui = self.projects.launcher
            if hasattr(self.projects, "window"):
                self.projects.job("Refreshing dashboard…", ui.refresh, ui.refreshed)
            else:
                ui.manual = True
        elif action in storage.CHOICES["palette"]:
            self.update(palette=action)
        elif action in storage.CHOICES["theme"]:
            self.update(theme=action)
        elif action in storage.CHOICES["text_size"]:
            self.update(text_size=action)
        elif action in storage.CHOICES["motion"]:
            self.update(motion=action)
