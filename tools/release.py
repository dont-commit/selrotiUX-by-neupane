"""Prepare a stable release. Publishing always requires an explicit flag and a reviewed commit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REPO = "dont-commit/selrotiUX-by-neupane"


def run(*args):
    return subprocess.check_output(args,text=True,encoding="utf8").strip()


def audit():
    files = run("git","ls-files","-z").strip("\0").split("\0")
    issues = []
    for name in files:
        path = Path(name)
        if path.is_symlink() or not path.is_file() or re.search(
                r"(^|/)(\.env[^/]*|\.venv|dist|\.ssh)(/|$)|\.(db|sqlite3|key|pem|dpapi|log|apk|jpg|mp4|zip|whl)$",name,re.I):
            issues.append(name)
            continue
        if name == "selrotiux/web/selroti.png":
            # Only the reviewed, metadata-free launcher artwork is binary.
            if hashlib.sha256(path.read_bytes()).hexdigest() != "36b28b7c25b0b8b48d1d13712f0cb318385d0f9b229037651c5dedca458b5424":  # pragma: allowlist secret
                issues.append(name)
            continue
        text = path.read_text("utf8")
        for number,line in enumerate(text.splitlines(),1):
            if name == "selrotiux/connect/platform.py":
                line = line.replace("192.168." + "0.0/16", "")  # RFC 1918 network constant
            if re.search(r"(?i)\b(?:u0_a\d+|192\.168\.\d+\.\d+|[a-z]:[\\/]Users[\\/]|[\w.+-]+@(?:gmail|outlook|hotmail)\.com|(?:ghp_|github_pat_|nvapi-)[a-z0-9_-]{16,})",line):
                issues.append(f"{name}:{number}")
    scan = json.loads(run(sys.executable,"-m","detect_secrets","scan","--no-verify","--all-files",*files))
    for path,hits in scan["results"].items():
        for hit in hits:
            n = hit["line_number"]
            line = Path(path).read_text("utf8").splitlines()[n-1]
            if Path(path).as_posix()=="selrotiux/android.py" and line.strip().endswith(':"textPassword"}.get(key, "textEmailAddress")'):
                continue
            if re.fullmatch(r'(WHEEL_SHA = "[a-f0-9]{64}"|    local expected=[a-f0-9]{64})',line):
                continue
            issues.append(f"{path}:{n}")
    if issues:
        raise SystemExit("Review before release · "+", ".join(issues))
    print("Checked",len(files),"tracked files")


def check_payload():
    import runpy
    entries = runpy.run_path("tools/package.py")["FILES"]
    tracked = set(run("git","ls-files","-z").strip("\0").split("\0"))
    missing = {p for p in tracked if p.startswith("selrotiux/") or p.startswith("tests/test_connect")} - set(entries)
    unknown = set(entries) - tracked
    if missing or unknown or len(entries) != len(set(entries)):
        raise SystemExit(f"Check release contents. Missing {sorted(missing)}, untracked {sorted(unknown)} or duplicates.")
    if any(b"\r\n" in Path(name).read_bytes() for name in entries if name != "selrotiux/web/selroti.png"):
        raise SystemExit("Normalize source line endings before signing.")


def update_version(v):
    init = Path("selrotiux/__init__.py")
    old = re.search(r'__version__ = "([^"]+)"',init.read_text()).group(1)
    if old!=v:
        for path in (init,Path("README.md"),Path("ARCHITECTURE.md"),Path("INSTALLATION.md"),Path("install.sh")):
            path.write_bytes(path.read_bytes().replace(old.encode(),v.encode()))


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--wheel",type=Path,default=ROOT/".venv/termuxgui-0.1.6-py3-none-any.whl")
    parser.add_argument("--publish",action="store_true")
    opts = parser.parse_args()
    v = opts.version
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}",v):
        raise SystemExit("Use a stable version such as 1.2.3.")
    notes = Path("CHANGELOG.md").read_text("utf8").split("## ",2)[1]
    if not notes.startswith(v+" "):
        raise SystemExit("Add a changelog entry for this version first.")
    if opts.publish and (run("git","status","--porcelain") or run("git","branch","--show-current")!="main"
                         or run("git","remote","get-url","--push","origin")!="https://github.com/"+REPO+".git"):
        raise SystemExit("Publish from the clean, reviewed public main branch.")
    if opts.publish:
        subprocess.run(["git","fetch","origin","main"],check=True)
        subprocess.run(["git","merge-base","--is-ancestor","origin/main","HEAD"],check=True)
    check_payload()
    update_version(v)
    audit()
    subprocess.run([sys.executable,"-m","unittest","discover","-s","tests"],check=True)
    for path in Path("selrotiux/web").glob("*.js"):
        subprocess.run(["node","--check",path],check=True)
    subprocess.run([sys.executable,"tools/distribute.py","--wheel",opts.wheel],check=True)
    dist = ROOT/"dist"
    files = [dist/("selrotiux-"+v+s) for s in ("-install.sh","-install.sh.sha256",".zip",".zip.sha256",".sux")]
    files.append(dist/"stable.json")
    hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    if opts.publish and os.environ.get("SELROTI_TESTED_SHA256"):
        if hashes[files[4].name] != os.environ["SELROTI_TESTED_SHA256"]:
            raise SystemExit("The signed update differs from the device-tested build.")
    wrapper = Path("install.sh")
    updated,n = re.subn(rb"local expected=[a-f0-9]{64}",b"local expected="+hashes[files[0].name].encode(),wrapper.read_bytes())
    if n!=1:
        raise SystemExit("Installer checksum field not found.")
    wrapper.write_bytes(updated)
    if not opts.publish:
        print("Ready for device tests. Review and commit the version and installer pin before --publish.")
        return
    if run("git","status","--porcelain"):
        raise SystemExit("Build changed. Verify and commit the new checksum first.")
    tag = "v"+v
    head = run("git","rev-parse","HEAD")
    subprocess.run(["git","push","origin","HEAD:refs/tags/"+tag],check=True)
    subprocess.run(["gh","release","create",tag,*files,"--repo",REPO,"--draft","--verify-tag",
                    "--title","selrotiUX "+v+" · Stable","--notes",notes.partition("\n")[2].strip()+
                    "\n\n[Installation and recovery](https://github.com/"+REPO+"/blob/"+tag+"/INSTALLATION.md) · Built with AI."],check=True)
    assets = json.loads(run("gh","release","view",tag,"--repo",REPO,"--json","assets"))["assets"]
    if {x["name"]:x["digest"] for x in assets}!={n:"sha256:"+d for n,d in hashes.items()}:
        raise SystemExit("Draft asset verification failed.")
    subprocess.run(["gh","release","edit",tag,"--repo",REPO,"--draft=false","--latest"],check=True)
    subprocess.run(["git","push","origin",head+":refs/heads/main"],check=True)


if __name__=="__main__":
    main()
