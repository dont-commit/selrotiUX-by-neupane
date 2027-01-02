"""Publisher only. Ed25519 key protected by Windows DPAPI or supplied outside the repo."""
import base64
import json
import os
from pathlib import Path
import subprocess
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "selrotiux/release.pub"


def key(create=False):
    supplied = os.getenv("SELROTI_SIGNING_KEY")
    if supplied:
        path = Path(supplied).resolve()
        if path.is_relative_to(ROOT):
            raise ValueError("Keep the signing key outside this checkout.")
        raw = path.read_bytes()
    else:
        path = Path(os.environ["LOCALAPPDATA"]) / "selrotiUX-publisher/stable.dpapi"
        def protect(op, data):
            script = ("Add-Type -AssemblyName System.Security; "
                      "$d=[Convert]::FromBase64String([Console]::ReadLine());"
                      f"$v=[Security.Cryptography.ProtectedData]::{op}($d,$null,'CurrentUser');"
                      "[Console]::Write([Convert]::ToBase64String($v))")
            result = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],
                                    input=base64.b64encode(data)+b"\n",stdout=subprocess.PIPE,check=True)
            return base64.b64decode(result.stdout,validate=True)
        if create and not path.exists() and not PUBLIC.exists():
            path.parent.mkdir(exist_ok=True)
            encrypted = protect("Protect",os.urandom(32))
            with path.open("xb") as stream:
                stream.write(encrypted)
        raw = protect("Unprotect",path.read_bytes())
    signer = Ed25519PrivateKey.from_private_bytes(raw)
    pub = signer.public_key().public_bytes(Encoding.PEM,PublicFormat.SubjectPublicKeyInfo)
    if create and not PUBLIC.exists():
        PUBLIC.write_bytes(pub)
    if PUBLIC.read_bytes()!=pub:
        raise ValueError("Publisher key does not match the installed trust anchor.")
    return signer


def sign(fields, signer):
    message = json.dumps(fields,sort_keys=True,separators=(",",":")).encode()
    return json.dumps({"release":fields,"signature":base64.b64encode(signer.sign(message)).decode()},
                      separators=(",",":")).encode()
