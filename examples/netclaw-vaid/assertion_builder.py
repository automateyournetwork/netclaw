# Adapted from https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
# Copyright the VAID authors (Solara Associates). Licensed under the Apache License, Version 2.0;
# see ../../LICENSE and NOTICE. Modified for NetClaw (spec 237).
"""Build a REAL, NetClaw-signed ``netclaw.named.assertion.v1`` Border assertion.

Every byte of the envelope below is produced by NetClaw's own
``bgp.federation.protected_contract`` and ``bgp.federation.named_delegation``
code, loaded from the pinned checkout (see ``netclaw_checkout.py``). Nothing
here reimplements NetClaw's canonicalization, validation or signing — it calls
NetClaw's ``sign()`` directly, the same function the real Border process calls.

This module plays the part of a NetClaw Border installation issuing the one
operation its named-execution path admits today: ``diagnose`` on
``subnet_calculator`` for a specific IPv4 CIDR (``bgp/federation/
protected_contract.py`` ``READ_ONLY_TOOLS``/``validate_tool_arguments``, and
``named_delegation.py``'s ``TOOL = 'subnet_calculator'``).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from netclaw_checkout import load_protected_contract

ASSERTION_SCHEMA = "netclaw.named.assertion.v1"
TOOL = "subnet_calculator"
TTL_MS = 60_000  # named_delegation.TTL_MS, duplicated here only as a literal cap


@dataclass(frozen=True)
class BorderIdentity:
    """A self-signed P-256 Border identity: private key + the cert a verifier
    trusts, plus the installation/member bindings NetClaw's ``validate_binding``
    requires. Self-signed because this example plays both the Border and its own
    certificate authority — exactly as a real standalone installation does before
    it joins any cluster CA (``bgp/federation/certs.py``)."""

    private_key: ec.EllipticCurvePrivateKey
    cert_pem: str
    installation_id: str
    identity: str
    authority_generation: str


def new_border_identity(label: str) -> BorderIdentity:
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(timezone.utc))
        .not_valid_after(datetime.now(timezone.utc) + timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii")
    return BorderIdentity(
        private_key=key,
        cert_pem=cert_pem,
        installation_id=str(uuid.uuid4()),
        identity=label,
        authority_generation=str(uuid.uuid4()),
    )


def _key_pem(identity: BorderIdentity) -> str:
    return identity.private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")


def _binding(identity: BorderIdentity, contract) -> dict:
    return {
        "installation_id": identity.installation_id,
        "identity": identity.identity,
        "key_id": contract.key_id(identity.cert_pem),
        "authority_generation": identity.authority_generation,
    }


def _member_binding(member_id: str, key_id: str) -> dict:
    return {
        "installation_id": member_id,
        "member_id": member_id,
        "key_id": key_id,
        "enrollment_generation": str(uuid.uuid4()),
    }


def build_signed_assertion(
    border: BorderIdentity,
    *,
    member_installation_id: str,
    member_identity: BorderIdentity,
    cidr: str,
    ttl_ms: int = TTL_MS,
) -> dict:
    """Return a real, NetClaw-signed ``netclaw.named.assertion.v1`` envelope
    authorising ``diagnose`` on ``subnet_calculator`` for ``cidr``.

    ``ttl_ms`` must be ``0 < ttl_ms <= TTL_MS`` (named_delegation.py's own bound);
    passing something outside that range makes NetClaw's own ``validate_wire``
    refuse to sign, which is the point — this builder cannot produce an
    out-of-policy assertion by construction.
    """
    contract = load_protected_contract()
    operation_id = str(uuid.uuid4())
    subject = str(uuid.uuid4())
    member_binding = _member_binding(member_installation_id, contract.key_id(member_identity.cert_pem))
    arguments = {"cidr": cidr}
    tool_call = {
        "tool": TOOL,
        "tool_schema_sha256": "a" * 64,
        "arguments": arguments,
        "arguments_sha256": contract.sha256(arguments),
        "device_ref": "example-subnet-calculator",
        "inventory_revision": "example-inventory-r1",
        "endpoint_sha256": "b" * 64,
    }
    resources = [
        {
            "border": [border.installation_id],
            "member": [member_binding["member_id"]],
            "mcp": ["subnet-calculator"],
            "tool": [TOOL],
        }
    ]
    now_ms = int(time.time() * 1000)
    payload = {
        "operation_id": operation_id,
        "subject": subject,
        "border": _binding(border, contract),
        "member": member_binding,
        "action": "diagnose",
        "resources": resources,
        "tool_call": tool_call,
        "revision": 1,
        "issued_ms": now_ms,
        "expires_ms": now_ms + ttl_ms,
    }
    # Real NetClaw signing: canonicalizes via NetClaw's own encode(), validates
    # the payload via named_delegation.validate_wire() (through
    # protected_contract.validate_payload()'s dispatch), and signs with
    # ECDSA-P256-SHA256 over the domain-separated bytes. This call fails
    # (ProtectedError) if the payload above does not satisfy NetClaw's own
    # schema — nothing here is exempt from NetClaw's real validation.
    return contract.sign(ASSERTION_SCHEMA, payload, _key_pem(border))


def assertion_digest(contract, envelope: dict) -> str:
    """NetClaw's own SHA-256 of the signed envelope — the digest this example
    carries into the VAID (see ``adapter.py``)."""
    return contract.sha256(envelope)
