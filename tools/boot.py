"""Stable supervisor. Uses only the standard library, outside the selected app slot."""
from pathlib import Path
import os
import runpy
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
core = runpy.run_path(str(ROOT/"selrotiux/updater.py"))
Manager = core["Manager"]
notify = core["notify"]
ERRORS = (ValueError,OSError,sqlite3.Error,subprocess.SubprocessError,KeyError,IndexError)
ENTRY = """import sys,runpy
sys.path.insert(0,sys.argv.pop(1))
sys.argv[0]='selrotiux'
runpy.run_module('selrotiux',run_name='__main__',alter_sys=True)
"""


def scheduled():
    manager = Manager()
    record = manager.load()
    if record.get("trial"):
        return
    slot = manager.slot(record["versions"][0])
    subprocess.run([sys.executable,"-I","-c",
        "import sys;sys.path.insert(0,sys.argv[1]);from selrotiux.scheduler import dispatch;dispatch()",
        str(slot)],check=True)


def recovery(manager):
    while True:
        state = manager.load()
        print("\nselrotiUX Recovery · "+state["versions"][0]["version"])
        for row in state["events"][:3]:
            print(row["message"])
        print("1  Safe mode\n2  Restore previous version\n3  Repair app files\n4  Check updates\n5  Open app\n0  Exit")
        result = {"1":["--safe-mode"],"2":["--rollback"],"3":["--repair"],"4":["--update"],"5":[],"0":None}
        choice = input("Choose > ").strip()
        if choice in result:
            return result[choice]


def child(manager,entry,args):
    slot = manager.slot(entry)
    if not (slot/"selrotiux/__main__.py").is_file():
        return 1
    return subprocess.call([str(manager.root/".venv/bin/python"),"-I","-u","-c",ENTRY,str(slot),*args],
                           cwd=slot)


def launch(manager,args):
    state = manager.load()
    command = args[0] if args else ""
    if command=="--recovery":
        args = recovery(manager)
        if args is None:
            return 0
        command = args[0] if args else ""
    if command=="--rollback":
        versions = state["versions"][1:]
        if not versions:
            print("No older versions saved yet.")
            return 1
        target = args[1] if len(args)>1 else versions[0]["version"]
        manager.switch(target,rollback=True)
        args = []
    elif command=="--repair":
        manager.repair()
        return 0
    elif command=="--update":
        if len(args)>1:
            path = Path(args[1]).expanduser()
            if not path.is_file() or path.stat().st_size>core["LIMIT"]+core["MANIFEST"]+1:
                raise ValueError("Choose a signed .sux update.")
            v = manager.stage(path.read_bytes())
        else:
            meta = manager.check()
            if "legacy" not in state["versions"][0] and core["version"](meta["version"])<=core["version"](state["versions"][0]["version"]):
                print("Already up to date.")
                return 0
            print(meta["notes"])
            v = manager.download(meta)
        if input("Install "+v+" now? [y/N] ").strip().lower() not in ("y","yes"):
            return 0
        manager.switch(v)
        args = []
    elif command=="--safe-mode":
        args = ["--no-js"] if "legacy" in state["versions"][0] else ["--no-js","--safe-mode"]
    elif command=="--versions":
        for row in state["versions"]:
            print(row["version"])
        return 0
    elif command in ("--help","-h"):
        print("System updates: --update [FILE.sux], --versions, --rollback [VERSION], --safe-mode, --repair, --recovery")
        return child(manager,state["versions"][0],args)
    elif command in ("--restore","--list-backups"):
        return child(manager,state["versions"][0],args)

    basic = ["--no-js"] if "--no-js" in args else []
    for _ in range(3):
        entry = manager.load()["versions"][0] if command=="--safe-mode" else manager.startup()
        # A child only asks for restart after a reviewed UI action. Android kills,
        # permission waits and clean exits never count as failed installations.
        result = child(manager,entry,args)
        if result==75:
            args = basic
            command = ""
            continue
        if command!="--safe-mode" and result==1 and manager.recover():
            notify("Startup failed. Restored the previous selrotiUX version.")
            args = basic
            continue
        return result
    raise ValueError("Restart stopped. Run selrotiux --recovery.")


if __name__=="__main__":
    os.umask(0o077)
    try:
        sys.exit(launch(Manager(),sys.argv[1:]))
    except ERRORS as exc:
        print("Recovery ·",exc,file=sys.stderr)
        notify("Open selrotiUX Recovery or run selrotiux --recovery")
        sys.exit(1)
