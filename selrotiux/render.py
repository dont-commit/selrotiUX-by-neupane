"""English view templates. Only packaged assets and escaped values enter the document."""
from functools import lru_cache, partial
from html import escape
import json
from pathlib import Path
import secrets
from urllib.parse import quote

from . import __version__, navigation, playful, screens
from .launcher import icon

WEB = Path(__file__).with_name("web")
PALETTES = {
    "valley": ("#F8DFBE", "#EF7440", "#AD5850", "#853D3C", "#482C35"),
    "himal": ("#EAF1EE", "#F5C36B", "#87ACAF", "#41646D", "#203642"),
    "terai": ("#F4E5B8", "#E7A236", "#A1A455", "#50683D", "#203E31"),
}
MARK = """<svg viewBox="0 0 40 40" aria-hidden="true" fill="none" stroke="currentColor">
<path stroke-width="6" stroke-linecap="round" d="M29 8C16-2 1 11 5 25S30 40 35 24C38 15 30 8 23 9S9 19 16 25Q21 29 26 23"/>
<circle cx="23" cy="17" r="2.4" fill="currentColor"/></svg>"""


@lru_cache(maxsize=24)
def asset(name):
    return (WEB / name).read_text(encoding="utf-8")


@lru_cache(maxsize=32)
def packaged(name, encoded):
    text = asset(name)
    return quote(text, safe="") if encoded else text


def warm_assets(javascript):
    for name in ("style.css", "workspace.css", "components.css", "sheets.css",
                 "surfaces.css", "motion.css"):
        packaged(name, True)
    if javascript:
        for name in ("sheets.js", "navigation.js", "gestures.js", "studio.js",
                     "motion.js", "shell.js"):
            packaged(name, True)


def render(session, dark, *, encoded=False, frame=False):
    session.renew()
    prefs, page = session.prefs, session.page
    projects = session.projects
    projects.actions.clear()

    if page == "busy":
        # Avoid reparsing the entire launcher and gesture script for transient work.
        now,log,elapsed,pause = projects.progress.snapshot()
        content = f"""<h1>{escape(projects.message)}</h1>
        <div class="track"></div><p id="work-now">{escape(now)}</p>
        <small id="work-time">{elapsed}</small>
        <div id="work-log" {'' if log else 'hidden'}>{escape(log)}</div>
        <a id="work-pause" draggable="false" href="{session.prefix}pause-job" {'' if pause else 'hidden'}>{pause}</a>"""
        if projects.progress.approval:
            content += """<section id="command-review" hidden>
            <h2>Run this command?</h2><pre dir="ltr"></pre>
            <p>Runs in Termux Home. It can change or delete files. Recent output goes to your AI provider.</p>
            <a draggable="false">Approve once</a></section>"""
        terminal = projects.progress.terminal()
        if terminal:
            content += ('<section id="work-basic"><b>This is what’s happening</b>'
                        '<pre style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:.8rem">'
                        +escape("\n".join(terminal["lines"][-8:]))+'</pre>'
                        +f'<small>{terminal["idle"]}s since the last update</small></section>')
        view = screens.Frame(page,session.prefix,"","Working",theme(session,dark),"",("busy.css",),content)
        return view if frame else document(view,False,encoded)

    def link(action, label, style="", selected=False):
        if action not in projects.actions and action not in session.basic_actions():
            raise ValueError("Template references unavailable action")
        current = ' aria-current="true"' if selected or style in ("selected", "active") else ""
        return f'<a draggable="false" href="{session.prefix}{action}" class="{style}"{current}>{label}</a>'

    def option(action, name, description):
        return link(action, f'<span>{name}<small>{description}</small></span>'
                    + icon("next"), "option")

    def choices(values, current, attr=""):
        links = "".join(link(key, key.title(), "active" if current == key else "", current == key)
                        for key in values)
        return f'<div class="group" {attr}>{links}</div>'

    def artwork(colors=None):
        style = ""
        if colors:
            names = ("sky", "sun", "middle", "near", "front")
            style = ";".join(f"--{name}:{color}" for name, color in zip(names, colors))
            style += f";--far:{colors[2]}"
        return f'<div class="art" style="{style}">{asset("hills.svg")}</div>'

    def tile():
        stripes = "".join(f'<i style="background:{color}"></i>' for color in PALETTES[prefs.palette])
        return f'<span class="tile" aria-hidden="true">{stripes}</span>'

    projects.link = link
    ui = projects.launcher
    header = f'<span class="brand">{MARK}selrotiUX</span><span class="by">Android</span>'
    if page == "welcome":
        body = artwork() + """
        <h1>Your projects, on your phone.</h1>
        <p>Set up a private workspace in Termux. Start with a small colour tool that works offline.</p>"""
        body += link("setup", "Get started  →", "primary")
        body += '<section><small>Stable · GitHub and ZIP import</small></section>'
    elif page == "setup":
        header = link("back", icon("back") + "Welcome", "up-link") + '<small>1 of 2</small>'
        body = """<h1>Choose a security mode</h1>
        <p>Termux:GUI, Python and local storage are working. No shared file access is needed.</p>
        <p>Projects can access your Termux files. Only install and run code you trust.</p>"""
        body += option("strict", "Strict", "Ask before every install script and custom command.")
        body += option("standard", "Standard", "Automate routine steps and ask about sensitive actions.")
    elif page == "sample":
        header = link("back", icon("back") + "Security", "up-link") + '<small>2 of 2</small>'
        body = artwork(PALETTES["himal"]) + """
        <h1>Try Rang</h1><p>Explore three palettes inspired by Nepal. Choose a landscape to see its colours and save your choice.</p>"""
        body += link("include", "Add Rang to Home", "primary") + link("skip", "Start empty", "secondary")
    elif page == "home":
        header, body = ui.home(artwork, tile)
    elif page == "drawer":
        header = f'<span class="brand">{MARK}selrotiUX</span>' + projects.button("close", icon("close","Close menu"), ui.back, "tool")
        body = ui.drawer(artwork) + link("close", '<span class="sr">Dismiss menu</span>', "scrim")
    elif page in ("folders", "order", "widgets", "assign", "dissolve", "icons", "resource"):
        header = navigation.up(session)
        body = ui.page()
    elif page == "rang":
        header = link("back", icon("back") + "Projects", "up-link") + "<strong>Rang</strong>"
        colors = PALETTES[prefs.palette]
        body = artwork(colors) + '<h2>Landscape palette</h2>'
        body += choices(PALETTES, prefs.palette, "data-palette")
        body += """<div id="editor" hidden>
        <div class="row"><label for="light">Brightness <output id="level" for="light">0%</output></label>
        <button type="button" id="reset">Reset</button></div>
        <input type="range" min="-50" max="50" value="0" id="light">
        </div>"""
        body += "".join(f'<div class="row feature"><div class="swatch" style="background:{color}"></div>'
                        f'<code>{color}</code></div>' for color in colors)
        body += '<small id="hint">Your last palette is saved on this device.</small>'
    elif page == "dashboard":
        header, body = ui.dashboard()
    elif page == "files":
        header = projects.files.header()
        body = projects.files.page()
    elif page == "connect":
        header = navigation.up(session)
        body = session.connect.page()
    elif page == "settings":
        header = ui.app_bar("Settings", projects.button("navigation-guide",
                            icon("help", "Navigation and gestures"), partial(projects.show, "navigation-guide"), "tool"))
        body = ('<label class="find settings-find" hidden>'+icon("search")+
                '<input type="search" placeholder="Search settings" aria-label="Search settings" autocomplete="off" maxlength="80"></label>'
                '<p id="settings-empty" role="status" hidden>No matching settings. Try a shorter name.</p>')
        if getattr(session,"safe_mode",False):
            body += '<p role="status">Safe mode · JavaScript, background update checks and automatic installation are paused for this session.</p>'
        if not getattr(session, "safe_mode", False) and not getattr(session,"browser",False):
            body += projects.button("connect", "<span>Local Connect<small>View this phone in a Windows browser</small></span>" + icon("next"), session.local_connect, "option")
        body += playful.settings(prefs, choices)
        body += projects.tools.settings()
        if prefs.sample == "yes":
            body += option("hide", "Hide Rang", "Keep your saved palette.")
        else:
            body += option("add", "Show Rang", "Add the built-in sample to Home.")
        body += '<section class="web-info"><h2>WebView</h2><p id="js">JavaScript inactive. Use the palette buttons or reopen the app to retry.</p></section>'
        body += f"<section><small>selrotiUX {__version__}</small></section>"
    elif page in ("project-actions","rang-actions"):
        header = navigation.up(session)
        body = ui.project_actions()
    elif page == "navigation-guide":
        header = navigation.up(session)
        body = navigation.guide()
    elif page == "confirm":
        header = navigation.up(session)
        body = """<h1>Switch to Standard?</h1><p>Trusted projects may run without another launch prompt. Dependency installs still require approval.</p>"""
        body += link("back", "Keep Strict", "primary") + link("approve", "Use Standard", "secondary")
    elif page == "unavailable":
        body = "<h1>Page unavailable</h1><p>Return to Projects or check your workspace in Settings.</p>"
        if prefs.mode != "unset":
            body += projects.button("home", "Return to Projects", partial(ui.select, "all"), "primary")
            body += projects.button("settings", "Open Settings", partial(projects.show, "settings"), "secondary")
        else:
            body += projects.button("welcome", "Return to setup", partial(projects.show, "welcome"), "primary")
    else:
        header = navigation.up(session)
        body = projects.page()
    if page in playful.BADGES:
        body = body.replace("<h1>", '<h1 class="page-title">' + playful.badge(page, icon) + "<span>", 1)
        body = body.replace("</h1>", "</span></h1>", 1)
    connect = getattr(session, "connect", None)
    if connect and connect.server and page != "connect":
        space = connect.server.pair.workspace
        status = "Review change" if space and space.pending else "Sharing"
        if connect.server.pair.remote:
            status = "Terminal request"
        body = projects.button("connect-status", status + " · Local Connect", session.local_connect, "primary") + body
    if projects.error:
        body = '<p role="alert">' + escape(projects.error) + '</p>' + body

    focus, ui.focus = ui.focus or "", None
    title = {"home": "Projects", "dashboard": "My space", "rules": "Resources", "versions": "Updates and export",
             "manage": "Manage project", "busy": "Working", "drawer": "Menu"}.get(page, page.title())
    styles = tuple(name for name,enabled in (
        ("updates.css",page=="updates"), ("files.css",page=="files"), ("ai.css",page in ("ai","connect") or page.startswith("ai-")),
        ("git.css",page.startswith("git")),
        ("automation.css",page in ("dashboard","commands","routine","files") or page.startswith("schedule")),
        ("doctor.css",page.startswith("doctor") or page=="diagnostics"),
        ("services.css",page.startswith("service")), ("studio.css",page in ("studio","draft")),
        ("xterm.css",page=="console"),("terminal.css",page=="console")) if enabled)
    if (page in ("ai-destination","ai-providers","ai-permission","ai-levels","project-actions","assign","icons","confirm","end-console",
                 "exit-terminals","dissolve","shell-review","sessions","delete-project","rang-actions")
            or page=="files" and projects.files.state[0] in ("menu","sort","access","details","confirm-op")):
        close = projects.button("f-back" if page=="files" else "return",icon("close","Close"),session.back,"tool")
        markup = ('<section class="panel" role="dialog" aria-modal="true" aria-label="'+escape(title)+'">'
                  '<div class="grip">'+close+'</div><div class="panel-content">'+body+'</div></section>')
    else:
        markup = '<header class="app-bar">'+header+"</header>"+body+navigation.dock(session)
    view = screens.Frame(page,session.prefix,screens.key(session),title,theme(session,dark),focus,styles,markup)
    return view if frame else document(view,session.javascript,encoded)


def theme(session,dark):
    return ("dark" if dark else "light")+" "+session.prefs.text_size+" "+session.prefs.motion


def document(view,javascript,encoded=False,y=0):
    page = view.page
    nonce = secrets.token_hex(16)
    def part(text):
        return quote(text, safe="") if encoded else text

    if page=="busy":
        return part(f"""<!doctype html><html lang="en" class="{view.theme}">
        <head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
        <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
        <title>Working · selrotiUX</title><style>{asset("busy.css")}</style></head>
        <body class="page-busy"><main role="status">{view.markup}</main></body></html>""")
    script = ""
    if javascript:
        if page=="console":
            code = packaged("xterm.js",encoded)+part("\n;")+packaged("terminal.js",encoded)
        elif page=="studio" and not view.key:
            code = ""
        else:
            meta = json.dumps(view.metadata(y)).replace("<","\\u003c")
            code = (packaged("sheets.js",encoded)+part("\n;")+packaged("navigation.js",encoded)+part("\n;")+packaged("gestures.js",encoded)
                    +part("\n;")+packaged("studio.js",encoded)
                    +part("\n;")+packaged("motion.js",encoded)+part("\n;")+packaged("shell.js",encoded)
                    +part("\n;startSelroti("+meta+");"))
        script = part(f'<script nonce="{nonce}">')+code+part("</script>")
    images = "img-src data:;" if page == "studio" and not view.key else ""
    head = f"""<!doctype html><html lang="en" class="{view.theme}">
    <head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; {images} style-src 'unsafe-inline'; script-src 'nonce-{nonce}'; base-uri 'none'; form-action 'none'">
    <title>{escape(view.title)} · selrotiUX</title><style id="base-style">"""
    content = f"""</style></head>
    <body class="page-{page}" data-focus="{escape(view.focus)}"><main>{view.markup}</main>"""
    return "".join((part(head), packaged("style.css", encoded), packaged("workspace.css", encoded),
                    packaged("components.css", encoded), packaged("sheets.css", encoded),
                    packaged("surfaces.css", encoded),packaged("motion.css", encoded),
                    part('</style><style id="screen-style">'),*(packaged(name,encoded) for name in view.styles),
                    part(content), script, part("</body></html>")))
