"""Bounded, read-only HTML snapshot for WebViews that reject cleartext loopback."""
from base64 import b64encode
from html import escape
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException
import re
import time
from urllib.parse import urljoin, urlsplit

HEAD = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<style>html,body{max-width:100%!important;box-sizing:border-box;overflow-wrap:anywhere}
img{max-width:100%!important;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>"""
SAFE = set(("body main header footer section aside div article nav span p a h1 h2 h3 h4 h5 h6 ul ol li "
            "b i em strong cite blockquote br hr img figure figcaption pre code table tbody th td tr thead "
            "sub sup small dl dt dd time details summary address label button mark style").split())


class Snapshot(HTMLParser):
    def __init__(self, url):
        super().__init__()
        if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}/", url):
            raise ValueError("Expected a project loopback URL.")
        self.root = url
        self.port = urlsplit(url).port
        self.remaining = 512 * 1024
        self.requests = 10
        self.deadline = time.monotonic() + 4
        self.parts = [HEAD]
        self.block = None
        self.style = False
        self.visible = False

    def fetch(self, path):
        if not path or len(path) > 2048 or not self.requests or time.monotonic() >= self.deadline:
            return "", b""
        target = urljoin(self.root, path)
        if not target.startswith(self.root):
            return "", b""
        self.requests -= 1
        conn = HTTPConnection("127.0.0.1", self.port, timeout=1.5)
        try:
            conn.request("GET", target[len(self.root)-1:].split("#", 1)[0])
            with conn.getresponse() as response:
                if response.status != 200:
                    return "", b""
                data = response.read(self.remaining + 1)
                if len(data) > self.remaining:
                    return "", b""
                self.remaining -= len(data)
                return response.headers.get_content_type(), data
        finally:
            conn.close()

    def handle_starttag(self, tag, attrs):
        if self.block:
            return
        if tag in ("script", "title", "iframe", "object", "template"):
            self.block = tag
            return
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "stylesheet":
            mime, data = self.fetch(attrs.get("href"))
            if mime == "text/css":
                self.parts.append("<style>" + data.decode(errors="replace").replace("<", " ") + "</style>")
            return
        if tag not in SAFE:
            return
        self.style = tag == "style"
        extra = ""
        if tag == "img":
            mime, data = self.fetch(attrs.get("src"))
            if mime in ("image/jpeg", "image/png", "image/webp", "image/gif"):
                extra = f' src="data:{mime};base64,{b64encode(data).decode()}"'
                self.visible = True
        for k in ("id", "class", "style", "alt", "dir", "lang", "width", "height"):
            if attrs.get(k):
                extra += f' {k}="{escape(attrs[k])}"'
        self.parts.append(f"<{tag}{extra}>")

    def handle_endtag(self, tag):
        if self.block:
            if tag == self.block:
                self.block = None
            return
        if tag in SAFE:
            self.parts.append(f"</{tag}>")
        self.style = False

    def handle_data(self, data):
        if self.block:
            return
        if self.style:
            self.parts.append(data.replace("<", " "))
        else:
            self.visible |= bool(data.strip())
            self.parts.append(escape(data))


def snapshot(url):
    view = Snapshot(url)
    try:
        mime, data = view.fetch("/")
        if mime == "text/html":
            view.feed(data.decode(errors="replace"))
            view.close()
            if view.visible:
                return "".join(view.parts)
        elif data and mime in ("text/plain", "application/json"):
            return HEAD + "<pre>" + escape(data.decode(errors="replace")) + "</pre>"
    except (ValueError, OSError, HTTPException, UnicodeError):
        pass
    return HEAD + "<h2>Open in Browser</h2><p>This page needs a live browser or is still starting. Try Refresh or Browser below.</p>"
