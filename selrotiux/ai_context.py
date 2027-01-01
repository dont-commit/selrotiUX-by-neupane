"""Local context builders export fixed facts, never raw files, prompts or log lines."""
import os
import platform
import re
import shutil
from . import dashboard, distros, doctor, guest, metrics


PUBLIC_DISTROS = {"ubuntu","debian","alpine","fedora","archlinux"}


def linux(name):
    if not distros.identity(name):
        raise ValueError("Container unavailable. Refresh Linux distros.")
    root = distros.root()/name/"rootfs"
    label = name if name in PUBLIC_DISTROS else "custom container"
    rows = ["PRoot-Distro · "+label, "Phone architecture · "+platform.machine()]
    # Check only well-known binary names, never run code or load configuration.
    dirs = ("usr/bin","usr/local/bin","bin","root/.cargo/bin")
    for tool in ("apt-get","apk","dnf","python3","node","npm","rustc","cargo","ffmpeg","git"):
        found = any(os.path.lexists(root/d/tool) for d in dirs)
        rows.append(tool+(" · Detected" if found else " · Not found in common locations"))
    return "\n".join(rows)


def device():
    memory = []
    dashboard.memory(memory)
    rows = [("Platform","Android · Termux · "+platform.machine())]
    rows.extend((k+" memory",v) for k,v in memory)
    rows.extend(metrics.snapshot())
    for name,exe in (("Node.js","node"),("npm","npm"),("Rust","rustc"),("Cargo","cargo"),("FFmpeg","ffmpeg")):
        rows = [r for r in rows if r[0]!=name]
        rows.append((name,"Available" if shutil.which(exe) else "Not found in Termux"))
    names = guest.choices()
    public = sorted(PUBLIC_DISTROS.intersection(names))
    rows.append(("Linux containers",str(len(names))+(" · "+", ".join(public) if public else "")))
    return "\n".join(f"{label} · {value}" for label,value in rows)


def diagnostic(report):
    # Report details can contain private paths, module names or process output.
    lines = []
    for check in report.checks:
        title = "Linux runtime" if check.title.startswith("Linux · ") else check.title
        lines.append(doctor.LEVELS[check.level]+" · "+title)
    return "\n".join(lines[:36])


def project(plan):
    kind = plan.kind if plan.kind in ("Python","Python web","Node.js","Static") else "Unknown"
    target = "Termux"
    if plan.distro:
        target = plan.distro if plan.distro in PUBLIC_DISTROS else "Linux container"
    known = {"requirements.txt","pyproject.toml","package.json","package-lock.json","Pipfile",
             "Cargo.toml","Dockerfile","docker-compose.yml","go.mod","pom.xml","setup.py","binding.gyp"}
    files = ", ".join(sorted(set(plan.manifests) & known)) or "None recognized"
    note = f"Project type · {kind}\nEnvironment · {target}\nManifests · {files}"
    if plan.distro and kind!="Unknown":
        try:
            missing = guest.missing(plan)
            note += "\nLinux runtime · "+("Check "+", ".join(missing) if missing else "Detected")
        except (OSError, ValueError):
            note += "\nContainer unavailable"
    return note


def terminal(item):
    raw = item.snapshot()[1][-12000:].decode(errors="replace")
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",raw)
    issue = doctor.explain(text)
    label = issue.title if issue else "No recognized error"
    state = "Ended" if item.closed.is_set() else "Active"
    return f"Session · {state}\nTerminal check · {label}"


def file(path, info):
    kind = {".py":"Python",".sh":"Shell",".bash":"Bash",".js":"JavaScript",".mjs":"JavaScript",
            ".json":"JSON",".html":"HTML",".css":"CSS",".md":"Markdown",".zip":"ZIP archive",
            ".txt":"Text",".csv":"CSV",".sqlite3":"SQLite",".toml":"TOML"}.get(path.suffix.lower(),"Other")
    return f"File type · {kind}\nFile size · {info.st_size} bytes\nContents not inspected."
