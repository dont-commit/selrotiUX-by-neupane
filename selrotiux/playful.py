"""Illustrated telemetry. Geometry comes only from bounded numeric readings."""
from html import escape
from .organize import WIDGETS

FOLDER = '<g transform="rotate(-8 72 55)"><path fill="#952f28" d="M10 24Q10 13 22 13H56L70 26H124Q136 26 136 39V97H10Z"/><rect x="27" y="12" width="87" height="70" rx="7" fill="#ffcd4e" transform="rotate(13 70 40)"/><rect x="32" y="23" width="92" height="65" rx="6" fill="#fff8df" transform="rotate(6 70 40)"/><path fill="#ff563a" d="M8 44H65L77 37H137L133 91Q132 102 121 102H21Q10 102 10 91Z"/><path d="M56 60V68M86 60V68M61 78Q71 87 81 78" stroke="#361e1c" fill="none" stroke-width="5" stroke-linecap="round"/></g>'
GLYPHS = {"connect":"connect","running":"folder","battery":"battery","ram":"chip","storage":"layers",
          "cpu":"pulse","runtime":"static","activity":"clock","linux":"layers","terminals":"terminal","timers":"clock"}


def chart(key, level=None, detail="", trace=()):
    fill = 0 if level is None else min(100, max(0, level))
    if key=="connect":
        size = "144 90"
        body = ('<g stroke="#183e51" stroke-width="4" stroke-linejoin="round"><rect x="23" y="9" width="109" height="66" rx="9" fill="#e9fbff"/>'
                '<path d="M12 74h128l-8 8H20Z" fill="#64b8d2"/><rect x="6" y="26" width="35" height="60" rx="8" fill="#ffb17c" transform="rotate(-9 24 55)"/>'
                '<path d="M61 38q22-20 44 0M69 47q14-13 28 0" fill="none" stroke-width="6" stroke-linecap="round"/>'
                '<circle cx="83" cy="56" r="3"/><path d="M21 78l9-1" stroke-linecap="round"/></g>')
    elif key=="terminals":
        size = "144 70"
        body = '<rect x="13" y="4" width="118" height="62" rx="15" fill="#213c3b"/><path d="M31 26l12 10-12 10m21 0h19" fill="none" stroke="#a2ffcd" stroke-width="5" stroke-linecap="round"/><circle cx="110" cy="21" r="5" fill="#ffc35e"/>'
    elif key=="linux":
        size = "144 70"
        body = ''.join(f'<path d="M24 {y}l48 -17 48 17-48 18Z" fill="{color}"/>' for y,color in [(50,"#1a4b87"),(35,"#4486d1"),(20,"#f3faff")])
    elif key == "running":
        size, body = "145 111", FOLDER
    elif key == "battery":
        width = 124 * fill / 100
        bolt = int(detail.lower() == "charging")
        size = "160 81"
        body = f'<g transform="rotate(-6 80 40)"><rect x="142" y="29" width="12" height="25" rx="6" fill="#7b3f12"/><rect x="6" y="12" width="136" height="58" rx="16" fill="#fff5db" stroke="#713807" stroke-width="4"/><rect x="12" y="18" class="charge" width="{width}" height="46" rx="11" fill="#ff911c"/><path class="bolt" opacity="{bolt}" d="M68 5L38 46H58L52 77L89 33H66Z" fill="#fff6da" stroke="#713807" stroke-width="3" stroke-linejoin="round"/></g>'
    elif key == "ram":
        size = "146 91"
        body = "".join(f'<rect x="{i%5*29+2}" y="{i//5*23+1}" width="25" height="19" rx="6" '
                       f'fill="{color}"/>' for i in range(20)
                       for color in [("#6939be" if i < 8 else "#915ce6") if i < round(fill/5) else "#f7f2ff"])
    elif key == "storage":
        size = "148 92"
        w = 146*(100-fill)/100
        body = (f'<rect class="used" width="{w}" height="92" rx="11" fill="#147653"/>'
                f'<rect class="free" x="{w+2}" width="{146-w}" height="92" rx="11" fill="#63cd92"/>'
                f'<g class="drive" opacity="{int(w>29)}" transform="translate({w/2} 46)" '
                'fill="none" stroke="#d6ffe0" stroke-width="2.5" stroke-linejoin="round">'
                '<path d="M-11 0L-8 -8H8L11 0V8H-11ZM-11 0H11M5 4H7"/></g>')
    elif key == "cpu":
        size = "160 66"
        body = ('<path d="M0 12H160M0 34H160M0 56H160" stroke="#accfed"/>'
                f'<polyline fill="none" stroke="#2467b0" stroke-width="4" stroke-linejoin="round" '
                f'stroke-linecap="round" points="{points(trace)}"/>')
    else:
        return ""
    return f'<svg class="picture" aria-hidden="true" viewBox="0 0 {size}">{body}</svg>'


def points(trace):
    peak = max([1, *trace])
    return " ".join(f"{4+152*i/max(1,len(trace)-1):.1f},{60-max(0,v)*54/peak:.1f}"
                    for i, v in enumerate(trace))


def display(key, value, detail, level):
    if key == "running":
        running, _, total = value.partition(" of ")
        value = total + (" project" if total == "1" else " projects")
        detail = running + " running" + (" · " + detail if running != "0" or "unknown" in detail else "")
    return value, detail, level


def card(ui, key, reading, wide, icon):
    value, detail, level = display(key, *reading)
    title = "Workspace" if key == "running" else WIDGETS[key]
    picture = chart(key, level, detail, ui.monitor.trace)
    title = f'<span class="topic">{icon(GLYPHS[key])}{title}{icon("out")}</span>'
    flag = " data-unavailable" if value in ("Unavailable", "Measuring") else ""
    text = f'<span class="reading"><strong{flag}>{escape(value)}</strong><small>{escape(detail)}</small></span>'
    body = title + (picture + text if key == "battery" else text + picture)
    callback = lambda: ui.inspect_widget(key)
    return (f'<section id="w-{key}" class="widget {key} {"wide" if wide else ""}">'
            + ui.p.button("view-" + key, body, callback, "module") + "</section>")


def detail(ui, icon):
    key, reading, rows = ui.inspected
    value, subtitle, level = reading
    html = (f'<h1>{WIDGETS[key]}</h1><section class="feature-art {key}">'
            + chart(key, level, subtitle, ui.monitor.trace)
            + f'<strong>{escape(value)}</strong><span>{escape(subtitle)}</span></section>')
    if key == "storage" and level is not None:
        html += '<div class="row legend"><span>Used and reserved</span><span>Available</span></div>'
    if key == "cpu":
        html += "<p>Recent samples, scaled to the highest reading or 1%.</p>"
    for name, content in rows:
        html += f'<div class="row data"><span>{escape(name)}</span><b>{escape(content)}</b></div>'
    if key == "storage":
        html += ui.p.button("analyzer", icon("layers")+"Storage analyzer", ui.p.files.analysis.dashboard, "primary")
    return html + ui.p.button("measure-again", icon("refresh")+"Refresh", lambda: ui.inspect_widget(key), "secondary")

# Inline artwork is bundled with the launcher. No external SVG requests.
ART = {
    "branch": """<path d="M30 21V81M30 66C30 44 78 59 78 29" fill="none" stroke="#38265a" stroke-width="10" stroke-linecap="round"/>
        <g stroke="#38265a" stroke-width="5"><circle cx="30" cy="19" r="13" fill="#fff6e0"/>
        <circle cx="78" cy="22" r="13" fill="#ff915f"/><circle cx="30" cy="80" r="13" fill="#ffdc61"/></g>
        <path d="M67 68h23m-11-11v23" stroke="#7c52bf" stroke-width="6" stroke-linecap="round"/>""",
    "archive": """<g transform="rotate(7 56 50)"><path fill="#b14c20" d="M20 92V19Q20 9 30 9H81Q91 9 91 19V92Z"/>
        <rect x="14" y="16" width="72" height="79" rx="10" fill="#ff8b48"/>
        <path d="M47 16V57" stroke="#782f22" stroke-width="14"/>
        <path d="M42 19H49M46 26H53M42 33H49M46 40H53M42 47H49" stroke="#fff5cc" stroke-width="4"/>
        <path d="M40 56H54L59 79H35Z" stroke="#782f22" stroke-width="4" fill="#fff0ae" stroke-linejoin="round"/>
        <path d="M44 72H50" stroke="#782f22" stroke-width="4" stroke-linecap="round"/></g>""",
    "day": """<circle cx="48" cy="49" r="28" fill="#ff863b"/>
        <path d="M48 5v8m0 72v8M4 49h8m72 0h8M17 18l6 6m50 50 6 6M17 80l6-6m50-50 6-6" stroke="#a34521" stroke-width="5" stroke-linecap="round"/>
        <path d="M48 85Q35 68 55 61Q62 39 83 51Q94 52 94 63Q112 65 102 85Z" fill="#fff8dc"/>""",
    "shield": """<path d="M54 7Q73 20 92 20V43Q92 77 54 94Q16 77 16 43V20Q35 20 54 7" fill="#197952"/>
        <path d="M54 7Q73 20 92 20V43Q92 77 54 94" fill="#30aa73"/>
        <path d="M36 46L49 59L73 34" fill="none" stroke="#fff8d8" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>""",
    "motion": """<g stroke="#265792" stroke-width="6" stroke-linecap="round"><path d="M6 48H28M20 31H40M14 65H34"/>
        <circle cx="68" cy="48" r="29" fill="#5eaaf5"/></g><path d="M62 35L80 48L62 61Z" fill="#fff9de"/>""",
}


def workspace_art():
    return ('<svg class="library-art" viewBox="0 0 312 154" aria-hidden="true">'
            '<g transform="translate(30 32) rotate(-14 48 48)"><rect width="91" height="90" rx="27" fill="#24594f"/>'
            '<path d="m21 31 17 15-17 15m23 0h22" fill="none" stroke="#acffcd" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>'
            '<circle cx="68" cy="21" r="5" fill="#ffe16e"/></g>'
            '<g transform="translate(200 28) rotate(13 40 40)"><rect width="84" height="84" rx="25" fill="#9362db"/>'
            '<path d="M42 23v38M23 42h38" stroke="#fff7d9" stroke-width="9" stroke-linecap="round"/></g>'
            '<g transform="translate(81 19) rotate(7 72 55) scale(1.05)">'+FOLDER+'</g>'
            '<path d="M117 5v18m-9-9h18M211 126v14m-7-7h14" stroke="#512e76" stroke-width="4" stroke-linecap="round"/>'
            '<circle cx="20" cy="121" r="6" fill="#ff7848"/><circle cx="285" cy="21" r="7" fill="#ffb31a"/></svg>')


def art(name):
    content = FOLDER if name == "folder" else ART[name]
    size = "145 111" if name == "folder" else "110 100"
    return f'<svg class="sticker" aria-hidden="true" viewBox="0 0 {size}">{content}</svg>'


def settings(prefs, choices):
    return (
        '<div class="prefs">'
        '<section class="slab butter"><div class="row"><h2>Appearance</h2>' + art("day") + '</div>'
        + choices(("system", "light", "dark"), prefs.theme) + '</section>'
        '<section class="slab lilac"><div class="row"><h2>Text size</h2><b aria-hidden="true">Aa</b></div>'
        + choices(("regular", "large"), prefs.text_size) + '</section>'
        '<section class="slab sky"><div class="row"><h2>Motion</h2>' + art("motion") + '</div>'
        + choices(("automatic", "reduced"), prefs.motion) + '</section>'
        '<section class="slab mint"><div class="row"><h2>Security mode</h2>' + art("shield") + '</div>'
        + choices(("strict", "standard"), prefs.mode)
        + ('<p>Ask before each code launch and installation.</p>' if prefs.mode=="strict" else
           '<p>Remember trusted projects. One tap can approve verified Linux package updates.</p>')
        + '</section></div>'
    )


BADGES = {
    "connect":("connect","sky"),
    "import": ("plus","peach"), "navigation-guide": ("compass","sky"),
    "distro": ("layers","sky"), "distro-review": ("shield","butter"),
    "ai-setup": ("layers","sky"), "ai-install": ("layers","sky"),
    "ai-tasks": ("clock","mint"), "ai-memory": ("star","butter"), "ai-apps": ("grid","lilac"),
    "schedules": ("clock","mint"), "routine": ("terminal","lilac"),
    "file-access": ("folder","mint"), "ai-settings": ("chat","lilac"),
    "distros": ("layers","sky"), "commands": ("terminal","lilac"),
    "shortcuts": ("out","butter"), "doctor": ("doctor","mint"),
    "runtimes": ("static","lilac"), "transaction": ("static","lilac"),
    "packages": ("layers","sky"), "package": ("layers","sky"),
    "services": ("pulse","sky"), "service": ("pulse","mint"),
    "service-stop": ("stop","peach"), "service-start": ("shield","butter"), "service-log": ("list","lilac"),
    "changes": ("shield","butter"), "dependencies": ("layers","mint"),
    "integrations": ("grid","sky"), "updates": ("versions","sky"),
    "recovery": ("refresh","mint"), "recover": ("refresh","mint"),
    "history": ("clock","peach"), "rules": ("dash","sky"),
    "versions": ("versions","mint"), "rollback": ("refresh","butter"),
    "logs": ("list","lilac"), "widgets": ("settings","butter"),
    "order": ("sort","peach"), "icons": ("grid","lilac"),
    "folders": ("folder","peach"), "assign": ("folder","peach"),
    "exported": ("versions","mint"), "logfile": ("versions","mint"),
    "review": ("list","mint"), "trust": ("shield","butter"),
    "authorize": ("shield","butter"), "confirm": ("shield","butter"),
    "remove": ("close","peach"), "erase": ("close","peach"),
    "dissolve": ("close","peach"), "setup": ("shield","mint"),
}


def badge(page, icon):
    glyph, tone = BADGES[page]
    return f'<span class="badge {tone}">{icon(glyph)}</span>'
