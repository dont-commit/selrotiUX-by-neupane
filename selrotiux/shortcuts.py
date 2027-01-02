"""Fixed launch destinations for Termux:Widget. Never use project text as shell code."""
from pathlib import Path
import os
from shlex import quote
import stat

TARGETS = {
    "dashboard": ("SelrotiUX", "My space", "dash", "peach"),
    "files": ("SelrotiUX Files", "Files", "folder", "butter"),
    "home": ("SelrotiUX Projects", "Projects", "grid", "lilac"),
    "terminal": ("SelrotiUX Terminal", "Terminal sessions", "terminal", "mint"),
    "commands": ("SelrotiUX Commands", "Command library", "book", "lilac"),
    "rescue": ("SelrotiUX Recovery", "Recovery menu", "refresh", "sky"),
    "basic": ("SelrotiUX Basic", "Basic mode", "shield", "sky"),
}
ROOT = Path(__file__).resolve().parents[1]
if ROOT.parent.name=="slots" and ROOT.parents[1].name==".updates":
    ROOT = ROOT.parents[2]


def launcher(root, prefix, target="dashboard", legacy=False):
    if target=="rescue":
        return f"""#!{prefix}/bin/bash
umask 077
cd {quote(str(root))} || exit 1
exec 9>"$HOME/.local/share/selrotiux/shortcut.lock"
flock -n 9 || {{ echo 'Close selrotiUX before recovery.'; exit 1; }}
exec {quote(str(prefix / "bin/python"))} -I tools/boot.py --recovery
""".encode()
    flags = {"dashboard":"", "basic":" --no-js", "home":" --open home", "files":" --open files",
             "terminal":" --open terminal", "commands":" --open commands", "command":' "$@"'}[target]
    program = ".venv/bin/python -u -m selrotiux"
    if target=="command" and not legacy:
        program = quote(str(prefix / "bin/python"))+" -I -u tools/boot.py"
    return f"""#!{prefix}/bin/bash
# Selroti UX launcher
umask 077
export PATH={quote(str(prefix / "bin"))}:$PATH
cd {quote(str(root))} || exit 1
mkdir -p "$HOME/.local/share/selrotiux" || exit 1
exec 9>"$HOME/.local/share/selrotiux/shortcut.lock"
flock -n 9 || {{ termux-toast "Selroti UX is open. Use Recents."; exit 0; }}
exec {program}{flags}
""".encode()


def paths(home, target):
    name = TARGETS[target][0]
    return (home / (".shortcuts" if target=="rescue" else ".shortcuts/tasks") / name, home / ".termux/widget/dynamic_shortcuts" / name)


def state(path, body):
    if any(parent.is_symlink() for parent in path.parents):
        return "conflict"
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "missing"
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != len(body)
            or path.read_bytes() != body):
        return "conflict"
    return "ready" if stat.S_IMODE(info.st_mode) == 0o700 else "permissions"


def status(home, root, prefix, target):
    body = launcher(root, prefix, target)
    states = [state(path,body) for path in paths(home,target)]
    if "conflict" in states:
        return "conflict"
    if states == ["ready", "ready"]:
        return "ready"
    return "missing" if states == ["missing","missing"] else "repair"


def put(path, body):
    current = state(path,body)
    if current == "conflict":
        raise ValueError(f"Existing file or link left untouched at {path}")
    if current == "missing":
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(body)
    if current != "ready":
        path.chmod(0o700)


def install_icon(home, image=None):
    """Only supply a missing icon. Never replace a custom file or follow links."""
    path = home / ".shortcuts/icons/SelrotiUX.png"
    try:
        if any(p.is_symlink() for p in path.parents) or path.is_symlink() or path.exists():
            return
        if image is None:
            image = Path(__file__).with_name("web").joinpath("selroti.png").read_bytes()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            stream.write(image)
    except OSError:
        # Artwork is optional on read-only installations.
        return


def apply(home, root, prefix, target, expected):
    if not (root / ".venv/bin/python").is_file():
        raise ValueError("The launcher environment is missing. Run the installer with --repair.")
    if status(home,root,prefix,target) != expected or expected not in ("ready","repair","missing"):
        raise ValueError("Shortcuts changed or a custom file is present. Review them again.")
    body = launcher(root,prefix,target)
    for path in paths(home,target):
        if expected == "ready":
            if state(path,body) != "ready":
                raise ValueError("Shortcut changed. Review again.")
            path.unlink()
        else:
            put(path,body)
    if target == 'dashboard' and expected != 'ready':
        install_icon(home)


def configure(target="dashboard"):
    home, prefix = Path.home(), Path(os.environ["PREFIX"])
    current = status(home, ROOT, prefix, target)
    if current != "ready":
        apply(home, ROOT, prefix, target, current)
    return paths(home,target)
