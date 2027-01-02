"""Launcher chrome. Destinations use the same short-lived actions as page content."""
from functools import partial

from .launcher import icon

DESTINATIONS = {
    "dashboard": ("My space", "space"),
    "home": ("Projects", "grid"),
    "files": ("Files", "folder"),
    "settings": ("Settings", "cog"),
}
TABS = tuple(DESTINATIONS)


def up(session):
    """The label describes the current area. Both Back controls share routing."""
    p, page = session.projects, session.page
    area = "Projects"
    if page=="connect" and session.connect.origin=="dashboard":
        area = "My space"
    elif page=="ai":
        area = {"drawer":"Menu","settings":"Settings","home":"Projects","files":"Files"}.get(p.ai.origin,"My space")
    elif page.startswith("ai"):
        area = "Selroti AI"
    elif page.startswith(("service", "distro", "doctor", "schedule", "routine")) or page in (
            "resource", "commands", "widgets", "sessions", "exit-terminals", "personal-widgets"):
        area = "My space"
    elif page in ("studio", "draft"):
        area = "Files"
    elif page in ("console", "end-console", "script-review", "shell-review"):
        area = "Terminal"
    elif page in ("packages", "package", "changes"):
        area = "Software"
    elif page in ("connect", "confirm", "navigation-guide", "recover", "shortcut", "transaction", "logfile") or p.tools.parents.get(page) == "settings":
        area = "Settings"
    elif page in ("order", "folders"):
        area = DESTINATIONS.get(p.launcher.origin, DESTINATIONS["home"])[0]
    return p.button("return", icon("back", "Back") + area, session.back, "up-link")


def guide():
    tips = (
        ("space", "peach", "Return to the top", "Tap the current tab again to return to its start. In Files this takes you out of the folder."),
        ("back", "sky", "Go back one step", "Android Back closes the keyboard, a menu or a selection first. From a main tab it returns to My space."),
        ("grid", "lilac", "Jump between tabs", "Swipe along the bottom bar. Hold a tab to see shortcuts, like Terminal under My space."),
        ("refresh", "butter", "Refresh a view", "Pull down at the top of My space or an open folder, then release."),
        ("select-file", "mint", "Select files", "Hold a file or folder, then tap more items to select them. Tap Cancel to finish."),
        ("folder", "peach", "Browse projects", "Hold a project for actions or a folder to delete it. Swipe across the list to change filters or left in the side menu to close it."),
    )
    rows = "".join(f'<div class="option shortcut"><span class="badge {tone}">{icon(glyph)}</span>'
                   f'<span><strong>{title}</strong><small>{description}</small></span></div>'
                   for glyph, tone, title, description in tips)
    return ('<h1>Getting around</h1>' + rows +
            '<p>Gestures need JavaScript. You can also use the on-screen buttons in Basic mode.</p>')


def visible(session):
    if session.page != "files":
        return session.page in TABS
    files = session.projects.files
    return (not files.origin and files.selection is None and
            files.state[0] in ("home", "folder", "file", "projects", "favourites"))


def shortcuts(session):
    p = session.projects
    return {
        "dashboard": (("terminal", "Terminal", partial(p.terminals.hub, "dashboard")),
                      ("pulse", "Services", partial(p.services.hub, "dashboard"))),
        "home": (("plus", "Import project", partial(p.launcher.nav, "import")),
                 ("star", "Favourites", partial(p.launcher.select, "starred"))),
        "files": (("folder", "Termux Home", partial(p.files.browse, p.files.access.home)),
                  ("star", "Favourites", partial(p.files.go, "favourites"))),
        "settings": (("shield", "File access", p.files.settings),
                     ("layers", "Packages", partial(p.packages.open, "settings"))),
    }


def dock(session):
    if not visible(session):
        return ""
    p = session.projects

    def open_shortcut(tab, callback):
        session.tab(tab)
        if tab == "files":
            p.files.reset()
        callback()

    links, panels = [], []
    options = shortcuts(session) if session.javascript else {}
    for tab, (title, symbol) in DESTINATIONS.items():
        active = tab == session.page
        name = "nav-" + tab
        p.actions[name] = partial(session.destination, tab)
        current = ' aria-current="page"' if active else ""
        links.append(f'<a draggable="false" href="{session.prefix}{name}" class="destination {tab}"{current}>'
                     f'<span>{icon(symbol)}</span>{title}</a>')
        if tab in options:
            items = "".join(p.button(f"quick-{tab}-{i}", icon(glyph) + label,
                                     partial(open_shortcut, tab, cb))
                            for i, (glyph, label, cb) in enumerate(options[tab]))
            panels.append(f'<div class="quick {tab}" role="group" aria-label="{title} shortcuts" hidden>'
                          f'<strong>{title}</strong>{items}</div>')
    return ('<div class="dock-space"><nav class="dock" aria-label="Main">' +
            "".join(links) + '</nav>' + "".join(panels) + '</div>')
