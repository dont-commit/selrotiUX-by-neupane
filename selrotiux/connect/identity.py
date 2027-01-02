"""An ephemeral issuer pre-signs overlapping certificates for one server in a child process."""
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from ipaddress import IPv4Address
from pathlib import Path
import os
import re
import ssl
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import NamedTuple


class Identity(NamedTuple):
    ip: str
    digest: str
    expires: str
    name: str = ""
    leaf: str = "server.pem"
    until: float = float("inf")


LEAVES = ("server.pem", "next1.pem", "next2.pem", "next3.pem")


def openssl(*args, data=b""):
    return subprocess.run(["openssl", *args], input=data, capture_output=True,
                          check=True, timeout=6).stdout


def generate(root, ip):
    params = ("-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256")
    name = "selroti-" + os.urandom(5).hex() + ".local"
    dated = b"-not_before" in subprocess.run(["openssl","x509","-help"], capture_output=True).stderr
    private = openssl("genpkey", *params)
    issuer = openssl("req", "-new", "-x509", "-key", "/dev/stdin", "-sha256", "-days", "361" if dated else "91",
                     "-subj", "/CN=selrotiUX Local Connect " + os.urandom(6).hex(),
                     "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                     "-addext", "keyUsage=critical,keyCertSign", data=private)
    (root / "trust.cer").write_bytes(ssl.PEM_cert_to_DER_cert(issuer.decode()))
    key = root / "server.key"
    openssl("genpkey", *params, "-out", key)
    with TemporaryDirectory(dir=root) as tmp:
        ca = Path(tmp) / "issuer.pem"
        ca.write_bytes(issuer)
        csr = Path(tmp) / "leaf.csr"
        openssl("req", "-new", "-key", key, "-subj", "/CN=Local Connect", "-out", csr)
        extensions = Path(tmp) / "tls.cnf"
        extensions.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                              f"extendedKeyUsage=serverAuth\nsubjectAltName=DNS:{name},IP:{IPv4Address(ip)}\n")
        now = datetime.now(timezone.utc)
        for index, leaf in enumerate(LEAVES if dated else LEAVES[:1]):
            start = now + timedelta(days=index*89)
            dates = ("-not_before",start.strftime("%Y%m%d%H%M%SZ"),"-not_after",
                     (start+timedelta(days=90)).strftime("%Y%m%d%H%M%SZ")) if dated else ("-days","90")
            openssl("x509", "-req", "-in", csr, "-CA", ca, "-CAkey", "/dev/stdin", *dates,
                    "-sha256", "-extfile", extensions, "-out", root / leaf, data=private)
        openssl("verify", "-CAfile", ca, "-verify_ip", ip, "-purpose", "sslserver", root / "server.pem")


def issue(root, ip):
    if root.exists():
        raise FileExistsError
    root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with TemporaryDirectory(dir=root.parent) as tmp:
        target = Path(tmp) / "keys"
        target.mkdir(mode=0o700)
        subprocess.run([sys.executable, "-I", __file__, target, str(IPv4Address(ip))],
                       check=True, capture_output=True, timeout=20)
        target.rename(root)


def check_files(root):
    """Only use private, owned identity state inside the Termux home."""
    if os.name != "posix":
        return
    directory = root.lstat()
    if (not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.getuid()
            or directory.st_mode & 0o077):
        raise ValueError("Local Connect needs a private identity directory.")
    for name in ("server.key", "trust.cer", *LEAVES):
        try:
            info = (root / name).lstat()
        except FileNotFoundError:
            if name in ("server.key", "trust.cer"):
                raise ValueError("Missing Local Connect identity.") from None
            continue
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise ValueError("Local Connect identity permissions changed. Check the phone before sharing.")


def inspect(root):
    check_files(root)
    now = datetime.now(timezone.utc)
    pem = latest = None
    for leaf in LEAVES:
        candidate = root / leaf
        if not candidate.is_file():
            continue
        dates = openssl("x509","-in",candidate,"-noout","-dates").decode().splitlines()
        start,end = [datetime.fromtimestamp(ssl.cert_time_to_seconds(line.split("=",1)[1]),timezone.utc)
                     for line in dates]
        if start <= now < end:
            pem, expiry = candidate, end
        latest = end
    if not latest or not pem:
        raise ValueError("Check the phone clock or reset expired trust.")
    san = openssl("x509", "-in", pem, "-noout", "-ext", "subjectAltName").decode()
    ip = str(IPv4Address(san.split("IP Address:")[-1].strip()))
    name = re.search(r"DNS:(selroti-[0-9a-f]{10}\.local),", san)
    return Identity(ip, sha256((root / "trust.cer").read_bytes()).hexdigest(), str(latest.date()),
                    name[1] if name else "", pem.name, expiry.timestamp())


if __name__ == "__main__":
    os.umask(0o077)
    generate(Path(sys.argv[1]), sys.argv[2])
