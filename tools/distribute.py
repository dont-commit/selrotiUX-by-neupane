"""Build a deterministic source ZIP and a single offline Termux installer."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import argparse
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import install
import package


def literal(data):
    text = b64encode(data).decode("ascii")
    return "(\n" + "".join(f'    "{text[i:i+100]}"\n' for i in range(0,len(text),100)) + ")"


def build(archive, wheel, version, manifest):
    if install.digest(wheel) != install.WHEEL_SHA:
        raise ValueError("Use the unchanged pinned Termux:GUI wheel.")
    header = """#!/data/data/com.termux/files/usr/bin/bash
# SelrotiUX offline installer. Run with bash inside Termux.
set -eu
if ! command -v python >/dev/null 2>&1; then
    echo 'Install Python first: pkg install python python-pip termux-am util-linux'
    exit 1
fi
exec python -I - "$@" <<'SELROTI_SETUP_PY'
"""
    script = Path(install.__file__).read_text(encoding="utf-8")
    body = (header + script + "\nmain(" + literal(archive) + ", '" + install.digest(archive)
            + "', " + literal(wheel) + ", '" + version + "', " + literal(manifest) + ")\nSELROTI_SETUP_PY\n")
    return body.encode("utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel",type=Path,default=package.ROOT / ".venv" / install.WHEEL)
    args = parser.parse_args()
    package.main()
    name = "selrotiux-" + package.VERSION
    archive = package.ROOT / "dist" / (name + ".zip")
    installer = archive.with_name(name+"-install.sh")
    import signing
    data = archive.read_bytes()
    notes = (package.ROOT/"CHANGELOG.md").read_text(encoding="utf-8").split("## ",2)[1].split("\n",1)[1].strip()
    fields = dict(product="selrotiUX",format=1,profile=1,binding="0.1.6",version=package.VERSION,
                  sha256=install.digest(data),size=len(data),notes=notes[:2000])
    manifest = signing.sign(fields,signing.key())
    (archive.parent/"stable.json").write_bytes(manifest)
    archive.with_suffix(".sux").write_bytes(manifest+b"\n"+data)
    payload = build(data,args.wheel.read_bytes(),package.VERSION,manifest)
    installer.write_bytes(payload)
    checksum = sha256(payload).hexdigest()
    installer.with_suffix(".sh.sha256").write_text(f"{checksum}  {installer.name}\n",encoding="ascii")
    print(installer, checksum)


if __name__ == "__main__":
    main()
