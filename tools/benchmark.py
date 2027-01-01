"""Measure warmed Home renders and encoded WebView payloads for disposable projects."""
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from selrotiux import __version__, storage, screens
from selrotiux.session import Session
from selrotiux.render import render, asset


def main():
    with TemporaryDirectory() as tmp:
        db = storage.open_store(Path(tmp))
        try:
            session = Session(db)
            session.update(mode="strict")
            session.tab("home")
            library = session.projects.lib
            for size in (12, 240):
                with library.db() as connection:
                    connection.executemany(
                        "INSERT OR IGNORE INTO projects(id,name,plan,position) VALUES (?,?,?,?)",
                        [(f"{i:024x}", f"Mountain notes {i}", json.dumps({"kind":"Static"}), i)
                         for i in range(size)])
                timings = []
                for _ in range(13):
                    start = perf_counter()
                    data = render(session, False, encoded=True)
                    timings.append(1000 * (perf_counter() - start))
                print(f"{__version__} · {size} projects · full document · {median(timings[2:]):.2f} ms · {len(data):,} bytes")
                display = screens.Display()
                timings, sizes = [], []
                for n in range(14):
                    if n:
                        display.event("selrotiux:mounted:"+display.frame.token)
                        session.apply("star-"+f"{0:024x}")
                    start = perf_counter()
                    update = display.deliver(render(session,False,frame=True),asset)
                    if n>=2:
                        timings.append(1000 * (perf_counter() - start))
                        sizes.append(len(update.encode()))
                print(f"  Favourite · {median(timings):.2f} ms · {min(sizes)}–{max(sizes)} bytes")
        finally:
            db.close()


if __name__ == "__main__":
    main()
