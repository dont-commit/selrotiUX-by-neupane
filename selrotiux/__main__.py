import argparse
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

# Preserve existing Termux:Widget scripts and direct python -m launches.
if __name__ == "__main__" and (Path(__file__).resolve().parents[1]/".updates/state.json").is_file():
    import runpy
    runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/boot.py"),run_name="__main__")
    raise SystemExit

from .gui_boot import startup
from .shortcuts import TARGETS


def destination(session, page):
    if session.prefs.mode == "unset":
        return
    if page == "terminal":
        session.projects.terminals.hub("dashboard")
    elif page == "commands":
        session.projects.automation.open("dashboard")
    else:
        session.tab(page)


def main():
    if os.name != "posix":
        sys.exit("Run the app in Termux on Android. See TESTING.md for host tests.")
    os.umask(0o077)
    path = Path.home() / ".local" / "share" / "selrotiux"
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--list-backups", action="store_true")
    options.add_argument("--restore", metavar="CHECKPOINT")
    options.add_argument("--no-js", action="store_true", help="Skip the launcher JavaScript permission request on this run")
    parser.add_argument("--safe-mode", action="store_true")
    parser.add_argument("--open", choices=[k for k in TARGETS if k not in ("basic","rescue")], default="dashboard")
    args = parser.parse_args()
    try:
        if args.list_backups or args.restore:
            from . import recovery
        if args.list_backups:
            print("\n".join(recovery.snapshots(path)) or "No complete checkpoints.")
            return
        if args.restore:
            print("Close selrotiUX first. Current databases will be retained. Trust and stop rules reset.")
            if input("Type RESTORE to continue > ") == "RESTORE":
                print("Previous files retained in", recovery.restore(path, args.restore))
            return
        with startup(not args.no_js and not args.safe_mode) as (tg, connection):
            from . import android, storage, recovery
            from .session import Session
            with closing(storage.open_store(path)) as db:
                session = Session(db)
                session.safe_mode = args.safe_mode
                session.javascript = not args.no_js and not args.safe_mode
                destination(session, "settings" if args.safe_mode else args.open)
                try:
                    recovery.backup(path, auto=True)
                except (sqlite3.Error, ValueError, OSError) as exc:
                    session.projects.error = f"Checkpoint unavailable. {exc}"
                try:
                    android.run(session, tg, connection)
                finally:
                    session.projects.lib.close_projects()
                if getattr(session,"restart",False):
                    raise SystemExit(75)
    except (sqlite3.Error, ValueError) as exc:
        sys.exit(f"Check the databases in {path}. Run with --list-backups then --restore CHECKPOINT. {exc}")
    except (OSError, RuntimeError, ImportError, EOFError) as exc:
        sys.exit(f"Could not run selrotiUX. Check the virtual environment and Termux:GUI. {exc}")


if __name__ == "__main__":
    main()
