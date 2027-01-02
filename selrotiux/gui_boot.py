"""Termux:GUI startup. Leave socket ownership and protocol checks to the binding."""
from contextlib import contextmanager
from threading import Lock

_opening = Lock()
_broadcast = ["termux-am", "broadcast", "-n", "com.termux.gui/.GUIReceiver"]


def connect(tg):
    # Binding 0.1.6 ignores the broadcast exit status and waits five seconds
    # for sockets even when the TermuxAm server explicitly refused the call.
    # Scope this adapter to its constructor, never subprocess.run or PATH.
    module = getattr(tg, "connection", None)
    with _opening:
        run = getattr(module, "run", None)
        if run is None:
            return tg.Connection()

        def broadcast(argv, **options):
            if argv[:4] != _broadcast:
                return run(argv, **options)
            try:
                result = run(argv, **options)
            except FileNotFoundError:
                pass
            else:
                if result.returncode == 0:
                    return result
            return run(["am", *argv[1:]], **options)

        module.run = broadcast
        try:
            return tg.Connection()
        finally:
            module.run = run


def _prepare(javascript):
    from . import android, storage, recovery
    from .session import Session
    from .render import warm_assets
    warm_assets(javascript)


@contextmanager
def startup(javascript):
    # Only immutable application code and bundled assets cross the thread
    # boundary. All SQLite handles and GUI objects stay on the main thread.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as pool:
        modules = pool.submit(_prepare, javascript)
        import termuxgui as tg
        conn = connect(tg)
    with conn as connection:
        modules.result()
        yield tg, connection
