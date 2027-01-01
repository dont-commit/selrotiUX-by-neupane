"""Small loopback-only server for the public portion of a static project."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
import os
from pathlib import Path
import shutil
import sys
from urllib.parse import unquote, urlsplit

LIVE = b"\n<script>\n" + (Path(__file__).with_name("web") / "live.js").read_bytes() + b"\n</script>"


class Static(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        if self.command != "HEAD":
            super().log_request(code, size)

    def do_GET(self):
        self.serve(True)

    def do_HEAD(self):
        self.serve(False)

    def serve(self, body):
        if self.headers.get("Host") != "127.0.0.1:" + str(self.server.server_port):
            return self.send_error(403)
        root = Path.cwd()
        path = root
        try:
            for part in unquote(urlsplit(self.path).path).split("/"):
                if not part:
                    continue
                if part.startswith(".") or part in ("node_modules", "__pycache__") or "\\" in part or ":" in part:
                    return self.send_error(403)
                path /= part
                if path.is_symlink():
                    return self.send_error(403)
            if path.is_dir():
                path /= "index.html" if (path / "index.html").is_file() else "index.htm"
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                return self.send_error(404)
            with path.open("rb") as src:
                info = os.fstat(src.fileno())
                mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                extra = LIVE if mime == "text/html" and urlsplit(self.path).query == "selroti-live" else b""
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(info.st_size + len(extra)))
                self.send_header("ETag", f'W/"{info.st_mtime_ns:x}-{info.st_size:x}-{info.st_ino:x}"')
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                if body:
                    shutil.copyfileobj(src, self.wfile)
                    if extra:
                        self.wfile.write(extra)
        except (ValueError, OSError):
            self.send_error(404)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Static) as server:
        server.serve_forever()
