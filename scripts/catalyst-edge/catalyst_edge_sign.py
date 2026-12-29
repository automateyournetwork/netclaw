#!/usr/bin/env python3
"""Sign the NetClaw Edge app as an IOx package for a Catalyst 9300 with `app-hosting signed-verification` on.

Stdlib + the `openssl` binary only.  Reads no .env, touches no device.

    python3 scripts/catalyst-edge/catalyst_edge_sign.py --in build/catalyst-edge/netclaw-edge.tar --out build/catalyst-edge/netclaw-edge-signed.tar

What it produces (see docs/EDGE-APP-SIGNING.md for what is verified from Cisco documentation and what is a guess):

    <out>                  IOx package.tar: package.yaml, <payload> (our image tarball), package.mf, package.cert
    <dir>/trustanchorv1.tar.gz   the trust-anchor bundle (ca-chain.cert.pem + info.txt) to import on the device

The signing material lives in ~/.local/share/netclaw/edge-signing/ (directory 0700, private keys 0600) and is
generated on first use.  Pass --key/--cert to use your own application key and certificate instead.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

DEFAULT_DIR = Path.home() / ".local/share/netclaw/edge-signing"
# UNVERIFIED: the member name ioxclient gives the docker image inside a docker-type package.  Override with --payload-name.
PAYLOAD_NAME = "rootfs.tar"
DIGESTS = {"sha256": hashlib.sha256, "sha1": hashlib.sha1}


# ---------------------------------------------------------------- pure parts
def file_digest(data: bytes, digest: str = "sha256") -> str:
    return DIGESTS[digest](data).hexdigest()


def build_manifest(members: dict[str, bytes], digest: str = "sha256") -> bytes:
    """package.mf: one `DIGEST(name)= hex` line per file (OVF .mf style, which Cisco says package.mf is based on)."""
    label = digest.upper()
    lines = [f"{label}({name})= {file_digest(members[name], digest)}" for name in sorted(members)]
    return ("\n".join(lines) + "\n").encode()


def build_package_yaml(appid: str, version: str, payload_name: str, cpu: int = 1000, memory: int = 1024, disk: int = 2048) -> bytes:
    """Minimal docker-type descriptor.  Resources/vnics are overridden by the switch's `app-hosting appid` config."""
    return (
        'descriptor-schema-version: "2.7"\n'
        "info:\n"
        f"  name: {appid}\n"
        '  description: "NetClaw Edge Border"\n'
        f'  version: "{version}"\n'
        "app:\n"
        "  type: docker\n"
        "  cpuarch: x86_64\n"
        "  resources:\n"
        "    profile: custom\n"
        f"    cpu: {cpu}\n"
        f"    memory: {memory}\n"
        f"    disk: {disk}\n"
        "    network:\n"
        "      - interface-name: eth0\n"
        "  startup:\n"
        f"    rootfs: {payload_name}\n"
    ).encode()


def build_package_cert(signature_hex: str, cert_pem: str, digest: str = "sha256") -> bytes:
    """package.cert: `DIGEST(package.mf)= <signature>` line, then the developer certificate PEM (per DevNet 'Package Format')."""
    if not cert_pem.lstrip().startswith("-----BEGIN CERTIFICATE-----"):
        raise ValueError("certificate must be PEM")
    return f"{digest.upper()}(package.mf)= {signature_hex}\n{cert_pem.strip()}\n".encode()


def build_trust_anchor_info(version: int = 1) -> bytes:
    return f"iox app root ca v{version}\n".encode()


def make_tar(members: dict[str, bytes]) -> bytes:
    """Deterministic, flat, uid 0 tar (plain, not gzip: IOx packages are package.tar)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for name in members:
            ti = tarfile.TarInfo(name)
            ti.size, ti.mode, ti.mtime = len(members[name]), 0o644, 0
            t.addfile(ti, io.BytesIO(members[name]))
    return buf.getvalue()


def make_tar_gz(members: dict[str, bytes]) -> bytes:
    import gzip
    return gzip.compress(make_tar(members), mtime=0)


# ---------------------------------------------------------------- openssl side
def _ssl(*args: str, data: bytes | None = None) -> bytes:
    r = subprocess.run(["openssl", *args], input=data, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"openssl {args[0]} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def _private_dir(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)


def _write_private(p: Path, data: bytes | str, mode: int = 0o600) -> None:
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    os.chmod(p, mode)


def ensure_lab_pki(d: Path) -> dict[str, Path]:
    """Create (if absent) a lab CA and a leaf app certificate signed by it. Never overwrites existing files."""
    _private_dir(d)
    p = {k: d / v for k, v in dict(ca_key="ca-key.pem", ca_cert="ca-cert.pem", key="app-key.pem", cert="app-cert.pem").items()}
    if not p["ca_key"].exists():
        _write_private(p["ca_key"], _ssl("genrsa", "2048"))
    if not p["ca_cert"].exists():
        _write_private(p["ca_cert"], _ssl("req", "-x509", "-new", "-key", str(p["ca_key"]), "-sha256", "-days", "3650",
                                          "-subj", "/C=CA/O=NetClaw Lab/OU=Edge/CN=NetClaw Edge App Root CA",
                                          "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign"), 0o644)
    if not p["key"].exists():
        _write_private(p["key"], _ssl("genrsa", "2048"))
    if not p["cert"].exists():
        csr = _ssl("req", "-new", "-key", str(p["key"]), "-subj", "/C=CA/O=NetClaw Lab/OU=Edge/CN=netclaw_edge app signing")
        ext = d / ".leaf.ext"
        # No extendedKeyUsage on purpose: a Go verifier defaults to serverAuth and would reject a codeSigning-only leaf.
        _write_private(ext, "basicConstraints=CA:FALSE\nkeyUsage=digitalSignature\n")
        _write_private(p["cert"], _ssl("x509", "-req", "-CA", str(p["ca_cert"]), "-CAkey", str(p["ca_key"]), "-CAcreateserial",
                                       "-sha256", "-days", "1825", "-extfile", str(ext), data=csr), 0o644)
        ext.unlink()
    return p


def sign_bytes(key: Path, data: bytes, digest: str) -> str:
    return _ssl("dgst", f"-{digest}", "-sign", str(key), "-hex", data=data).decode().split("= ", 1)[-1].strip()


def verify_bytes(cert: Path, data: bytes, signature_hex: str, digest: str, tmp: Path) -> bool:
    pub = _ssl("x509", "-in", str(cert), "-pubkey", "-noout")
    pubf, sigf = tmp / "pub.pem", tmp / "sig.bin"
    pubf.write_bytes(pub); sigf.write_bytes(bytes.fromhex(signature_hex))
    r = subprocess.run(["openssl", "dgst", f"-{digest}", "-verify", str(pubf), "-signature", str(sigf)], input=data, capture_output=True)
    return r.returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="src", required=True, help="image tarball (docker/OCI archive)")
    ap.add_argument("--out", required=True, help="signed IOx package to write")
    ap.add_argument("--key", help="application private key PEM (default: lab key)")
    ap.add_argument("--cert", help="application certificate PEM (default: lab leaf)")
    ap.add_argument("--ca-cert", help="CA chain PEM for the trust anchor (default: lab CA)")
    ap.add_argument("--dir", type=Path, default=DEFAULT_DIR, help=f"signing material directory (default {DEFAULT_DIR})")
    ap.add_argument("--appid", default="netclaw_edge")
    ap.add_argument("--version", default="1.0")
    ap.add_argument("--digest", choices=sorted(DIGESTS), default="sha256")
    ap.add_argument("--payload-name", default=PAYLOAD_NAME, help="member name of the image inside the package (UNVERIFIED default rootfs.tar)")
    a = ap.parse_args()

    src, out = Path(a.src), Path(a.out)
    if not src.is_file():
        sys.exit(f"input not found: {src}")
    pki = ensure_lab_pki(a.dir) if not (a.key and a.cert and a.ca_cert) else {}
    key, cert = Path(a.key) if a.key else pki["key"], Path(a.cert) if a.cert else pki["cert"]
    ca = Path(a.ca_cert) if a.ca_cert else pki["ca_cert"]

    # the leaf must chain to the CA we are about to export as the trust anchor
    _ssl("verify", "-CAfile", str(ca), str(cert))

    members = {
        "package.yaml": build_package_yaml(a.appid, a.version, a.payload_name),
        a.payload_name: src.read_bytes(),
    }
    mf = build_manifest(members, a.digest)
    sig = sign_bytes(key, mf, a.digest)
    pkg = dict(members, **{"package.mf": mf, "package.cert": build_package_cert(sig, cert.read_text(), a.digest)})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(make_tar({n: pkg[n] for n in ("package.yaml", a.payload_name, "package.mf", "package.cert")}))

    _private_dir(a.dir)
    ta = a.dir / "trustanchorv1.tar.gz"
    ta.write_bytes(make_tar_gz({"ca-chain.cert.pem": ca.read_bytes(), "info.txt": build_trust_anchor_info()}))

    import tempfile
    with tempfile.TemporaryDirectory() as t:
        ok = verify_bytes(cert, mf, sig, a.digest, Path(t))
    print(f"signed package : {out} ({out.stat().st_size} bytes)  local self-check: {'OK' if ok else 'FAILED'}")
    print(f"trust anchor   : {ta}")
    print(f"signing dir    : {a.dir}")
    print("NOTE: package layout and package.cert encoding follow Cisco IOx docs but are UNVERIFIED against a real switch; see docs/EDGE-APP-SIGNING.md")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
