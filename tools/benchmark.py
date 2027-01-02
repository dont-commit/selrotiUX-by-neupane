"""Measure warmed renders and payloads. Pass --extended on Termux for tab and file workloads."""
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


def extended(session, root):
    import gc
    import os
    import tracemalloc
    from selrotiux.files import scan, PAGE

    display = screens.Display()
    totals = []
    for rotation in range(6):
        total = 0
        for tab in ("dashboard", "files", "home", "settings"):
            session.tab(tab)
            frame = render(session, False, frame=True)
            command = display.deliver(frame, asset)
            display.event("selrotiux:mounted:"+frame.token)
            if command:
                total += len(command.encode())
        if rotation:
            totals.append(total)
    print(f"  Four tabs · {median(totals):,} bytes per warm rotation (Python to WebView)")
    if os.scandir not in os.supports_fd:
        print("  File workload needs directory descriptor support. Run on Termux.")
        return

    folder = root / "sample"
    folder.mkdir()
    for i in range(3200):
        (folder / (str(i) + (".py" if i % 10 == 1 else ".txt"))).touch()
    browser = session.projects.files
    browser.access.home = root
    def listing(query=""):
        rows, note = scan(browser.access, folder, set(), query, compact=True)
        if note:
            raise RuntimeError(note)
        rows.sort_by(0)
        return rows

    for name, query in (("First page", ""), ("No matches", "nomatch")):
        times = []
        for _ in range(7):
            start = perf_counter()
            listing(query)[:PAGE]
            times.append(1000 * (perf_counter() - start))
        print(f"  {name} · 3,200 files · {median(times[2:]):.2f} ms (scan, sort, paths)")
    tracemalloc.start()
    try:
        for _ in range(6):
            browser.go("folder", (folder, "", "", listing(), ""))
        gc.collect()
        retained = tracemalloc.get_traced_memory()[0]
        print(f"  Six folder visits · {retained / 1048576:.2f} MiB retained Python allocations")
    finally:
        tracemalloc.stop()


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
            if "--extended" in sys.argv:
                extended(session, Path(tmp))
        finally:
            db.close()


if __name__ == "__main__":
    main()
