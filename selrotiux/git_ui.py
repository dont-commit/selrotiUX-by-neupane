"""Per-project Git navigation. Only numbered action IDs cross the WebView boundary."""
from functools import partial
from html import escape

from . import git_tools as git, playful
from .launcher import icon

PAGES = {"git", "git-review", "git-access"}
TABS = ("Changes", "History", "Branches")
VERBS = {"init": "Initialize repository", "create": "Create branch", "switch": "Switch branch",
         "commit": "Commit staged changes"}
STATES = {"A":"Added", "D":"Deleted", "M":"Modified", "T":"Type changed", "?":"Untracked"}


class Git:
    def __init__(self, projects):
        self.p = projects
        self.tab = self.offset = 0
        self.note = ""

    def open(self):
        self.tab = self.offset = 0
        self.refresh()

    def refresh(self):
        self.p.job("Reading Git status…", lambda: git.inspect(self.p.lib.source_root(self.p.current)), self.loaded)

    def loaded(self, repo, note=""):
        self.repo, self.note = repo, note
        self.offset = 0
        self.p.show("git")

    def select(self, tab, offset=0):
        self.tab, self.offset, self.note = tab, offset, ""
        self.p.show("git")

    def back(self):
        self.p.show("manage" if self.p.session.page == "git" else "git")

    def review(self, action, *args):
        self.action, self.args = action, args
        self.p.show("git-review")

    def diff(self, change):
        def read():
            root = self.p.lib.source_root(self.p.current)
            if git.inspect(root) != self.repo:
                raise ValueError(git.CHANGED)
            return git.read_change(root, self.repo, change)
        self.p.job("Reading changes…", read, partial(self.review, "file", change))

    def details(self, position):
        self.p.job("Reading commit…",
                   lambda: git.commit_details(self.p.lib.source_root(self.p.current), self.repo, position),
                   partial(self.review, "history"))

    def prompt(self, action):
        fields = ([("message", "Commit summary"), ("name", "Author name"), ("email", "Author email")]
                  if action == "commit" else [("branch", "New branch name")])
        values = self.p.window.prompt(VERBS[action], fields)
        if values is not None:
            args = (values["name"], values["email"], values["message"]) if action == "commit" else (values["branch"],)
            self.review(action, *args)

    def apply(self):
        p, key = self.p, self.p.current
        def work():
            if p.files.access.level != 2:
                raise PermissionError("Enable both write permissions.")
            if p.lib.status(key).get("pid"):
                raise ValueError("Stop the project before changing Git.")
            root = p.lib.source_root(key)
            if self.action == "switch":
                p.lib.update(key, trusted=False)
            git.apply(root, self.repo, self.action, self.args, level=p.files.access.level)
            return git.inspect(root)
        self.tab = 0
        p.job("Updating local repository…", work, lambda repo: self.loaded(repo, "Local repository updated."))

    def permit(self, level):
        access = self.p.files.access
        if access.level + 1 != level or level not in (1, 2):
            raise PermissionError("Review Files permissions again.")
        access.level = level
        if level == 2:
            self.p.show("git")

    def page(self, page):
        p, b, repo = self.p, self.p.button, self.repo
        level = p.files.access.level
        running = p.lib.status(p.current).get("pid")
        writable = level == 2 and not running
        if page == "git-access":
            details = ("Allow normal file operations in Files." if level == 0 else
                       "Allow edits in hidden and system locations, including Git metadata. System edits can break Termux.")
            return ("<h1>" + ("Normal writes?" if level == 0 else "Protected writes?") + "</h1><p>" + details
                    + " This changes Files access across the app until restart. You can turn it off from the Files shield.</p>"
                    + b("grant", "Allow for this session", partial(self.permit, level + 1), "primary")
                    + b("cancel", "Cancel", self.back, "secondary"))
        if page == "git-review":
            return self.review_page(writable)
        item = p.lib.get(p.current)
        html = ('<div class="row"><h1>Git</h1>' + b("reload", icon("refresh") + "Refresh", self.refresh) + '</div>')
        new = not repo.index
        title = "No repository" if new else repo.branch or "Detached HEAD"
        html += ('<div class="git-head">' + playful.art("branch") + '<div><small>' + escape(item["name"])
                 + '</small><strong>' + escape(title) + '</strong><small>'
                 + ("Local project" if new else (repo.head[:9] or "No commits yet")) + '</small></div></div>')
        if self.note:
            html += '<p role="status">' + escape(self.note) + '</p>'
        if running:
            html += "<p>Stop the project to make Git changes.</p>"
        elif not new and not repo.branch:
            html += "<p>Detached HEAD is read only. Select a local branch in Terminal.</p>"
        elif level < 2:
            html += b("access", icon("shield") + "Read only · Review write access", partial(p.show,"git-access"), "secondary")
        if new:
            html += "<section><h2>Start tracking changes</h2><p>Create a local main branch. Choose individual files to stage after initialization.</p></section>"
            return html + (b("init", "Set up Git", partial(self.review, "init"), "primary") if writable else "")
        html += '<div class="group">' + "".join(b(f"tab-{i}", label, partial(self.select,i),
                  "active" if self.tab == i else "") for i,label in enumerate(TABS)) + "</div>"
        if self.tab == 0:
            rows = sorted(repo.changes, key=lambda row: not row.staged)
            staged = sum(c.staged for c in rows)
            html += f'<h2>{staged} staged · {len(rows)-staged} unstaged</h2>'
            if staged and writable and repo.branch:
                html += b("commit", "Review commit", partial(self.prompt,"commit"), "primary")
            if not rows:
                html += '<p class="git-clean">Working tree clean</p>'
            for i, row in enumerate(rows[self.offset:self.offset+24]):
                state = STATES.get(row.state, "Changed")
                label = ('<span class="badge ' + ("mint" if row.staged else "butter") + '">' + escape(row.state)
                         + '</span><span>' + escape(row.path) + '<small>' + state
                         + (" · Staged" if row.staged else " · Unstaged") + '</small></span>' + icon("out"))
                html += b(f"diff-{i}", label, partial(self.diff,row), "option shortcut")
            if self.offset:
                html += b("prev", "Previous", partial(self.select,0,self.offset-24), "secondary")
            if len(rows) > self.offset + 24:
                html += b("more", "More files", partial(self.select,0,self.offset+24), "secondary")
        elif self.tab == 1:
            html += "<h2>Recent commits</h2><small>Up to 25 from local history</small>"
            for i, row in enumerate(repo.history):
                sha, _, rest = row.partition(" ")
                date, _, summary = rest.partition(" ")
                label = '<span class="git-log"><small>' + escape(sha + " · " + date) + "</small>" + escape(summary) + "</span>"
                html += b(f"history-{i}", label + icon("out"), partial(self.details, i), "option")
            if not repo.history:
                html += "<p>No commits yet.</p>"
        else:
            can_switch = writable and repo.branch and repo.head and not repo.changes
            if repo.changes or not repo.head:
                html += "<p>Commit all changes before creating or switching branches.</p>"
            elif can_switch:
                html += b("create", icon("plus") + "New branch", partial(self.prompt,"create"), "primary")
            for i,(branch,sha) in enumerate(repo.branches[:80]):
                label = escape(branch) + "<small>" + sha[:9] + "</small>"
                if can_switch and branch != repo.branch:
                    html += b(f"branch-{i}", "<span>" + label + "</span>Switch", partial(self.review,"switch",branch), "option")
                else:
                    html += '<div class="git-log">' + label + ("Current" if branch == repo.branch else "") + "</div>"
            if len(repo.branches) > 80:
                html += "<small>Showing the first 80 branches.</small>"
        if item["source"].lower().startswith("https://"):
            html += b("versions", "GitHub updates and export", partial(p.show,"versions"), "secondary")
        return html

    def review_page(self, writable):
        b = self.p.button
        action, args = self.action, self.args
        title = VERBS.get(action)
        if action in ("file", "history"):
            if action == "history":
                title, text = "Commit details", args[0]
                body = "<small>First 500 lines, up to 32 KiB</small>"
                writable = False
            else:
                row, (text, _, _) = args
                title = "Unstage file" if row.staged else "Stage file"
                body = ("<h2>" + escape(row.path) + "</h2><small>" + STATES.get(row.state, "Changed")
                        + " · First 500 lines, up to 32 KiB. Applies to the whole file.</small>")
            lines = []
            for line in text.splitlines()[:500]:
                kind = "plus" if line.startswith("+") else "minus" if line.startswith("-") else ""
                lines.append(f'<span class="{kind}">{escape(line)}</span>')
            body += '<pre class="git-diff">' + "\n".join(lines) + "</pre>"
        elif action == "commit":
            name, email, message = args
            body = ("<h2>" + escape(message) + "</h2><p>" + escape(f"{name} <{email}>") + "</p><h2>Staged files</h2><pre>"
                    + escape("\n".join(c.path for c in self.repo.changes if c.staged))
                    + "</pre><p>Records this identity in local history. Check for secrets. No hooks, signing or push.</p>")
        elif action == "init":
            body = ("<p>Create .git in the project folder. No files will be staged. Local exclusions keep these paths out of Git by default.</p>"
                    + "<pre>" + escape("\n".join(git.EXCLUDES)) + "</pre>")
        else:
            body = "<h2>" + escape(self.repo.branch + " → " + args[0]) + "</h2>"
            body += ("<p>Replace tracked files with this local branch and clear project trust. Review the entry point and dependencies before launching.</p>"
                     if action == "switch" else "<p>Create and switch to a local branch at the current commit.</p>")
        html = '<small>Local Git</small><h1>' + title + "</h1>" + body
        if writable and (self.repo.branch or action == "init"):
            html += b("apply", title, self.apply, "primary")
        return html + b("cancel", "Back to Git", self.back, "secondary")
