"""Independent on-device transport test. No network or storage required."""
from urllib.parse import quote

import termuxgui as tg


def page(view, content):
    view.setdata(quote(
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<style>body{background:#fff8ec;color:#25221f;font:20px sans-serif;'
        'padding:12vh 7vw}a{display:block;padding:20px;background:#963329;'
        'color:white;border-radius:30px;text-align:center}</style>'
        '<b>selrotiUX</b>' + content, safe=""))


with tg.Connection() as connection:
    activity = tg.Activity(connection)
    view = tg.WebView(activity)
    view.allownavigation(False)
    view.allowcontenturi(False)
    page(view, '<h2>WebView check</h2><a href="selroti://probe/ping">Send to Python</a>')
    for event in connection.events():
        if event.type == tg.Event.webviewNavigation:
            if event.value.get("url") == "selroti://probe/ping":
                print("PASS: received ping", flush=True)
                page(view, "<h2>Python replied</h2><p>Press Back to close.</p>")
        if event.type == tg.Event.webviewProgress:
            print("Progress", event.value.get("progress"), flush=True)
        if event.type in (tg.Event.webviewDestroyed, tg.Event.webviewError):
            raise RuntimeError(event.type)
        if event.type == tg.Event.destroy and event.value.get("finishing"):
            print("Closed", flush=True)
            break
