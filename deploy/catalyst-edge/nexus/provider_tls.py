"""Generate one private provider identity and four narrowly scoped clients.

Run on the management host. Transfer only the individual client directories.
The signing key is ephemeral. Re-issue the set together before expiry.
"""

import argparse
from datetime import datetime, timedelta, timezone
import ipaddress
import os
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from specialties import SPECIALTIES, name_for


def generate(path, host, device):
    os.umask(0o077)
    name_for(device)
    ip = ipaddress.IPv4Address(host)
    if not ip.is_private or ip.is_multicast or ip.is_unspecified:
        raise ValueError("Private relay IP required")
    path.mkdir(mode=0o700)
    now = datetime.now(timezone.utc)

    def issue(name, authority=None, key=None, server=False):
        own = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        draft = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(authority.subject if authority else subject)
            .public_key(own.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=180))
            .add_extension(
                x509.BasicConstraints(ca=not authority, path_length=0 if not authority else None),
                critical=True,
            )
        )
        if authority:
            usage = ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH
            draft = draft.add_extension(x509.ExtendedKeyUsage([usage]), critical=True)
        if server:
            draft = draft.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), critical=False)
        return draft.sign(key or own, hashes.SHA256()), own

    ca, issuer = issue(device + " private Risk CA")
    for name in ["provider", *SPECIALTIES]:
        root = path / name
        root.mkdir(mode=0o700)
        is_server = name == "provider"
        cert, key = issue(device + "." + name, ca, issuer, is_server)
        stem = "server" if is_server else "member"
        (root / "ca.pem").write_bytes(ca.public_bytes(serialization.Encoding.PEM))
        (root / (stem + ".pem")).write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        (root / (stem + ".key")).write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("path", type=Path)
    p.add_argument("host")
    p.add_argument("device")
    generate(**vars(p.parse_args()))
