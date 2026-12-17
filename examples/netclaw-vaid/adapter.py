# Adapted from https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
# Copyright the VAID authors (Solara Associates). Licensed under the Apache License, Version 2.0;
# see ../../LICENSE and NOTICE. Modified for NetClaw (spec 237).
"""The NetClaw -> VAID adapter.

Carries a real, Border-signed NetClaw ``netclaw.named.assertion.v1`` envelope PAST
NetClaw's own edge: it verifies the envelope against NetClaw's real P-256
verification (``bgp.federation.protected_contract.verify``), then mints a root
VAID bound to it — scoped no wider than the one operation the assertion
authorises, expiring no later than the assertion's own ``expires_ms`` (<= 60s).

This is the piece NetClaw does not have and does not need for its own federation:
NetClaw already attenuates hops (``parent_sha256``) and revokes within its own
members. What VAID adds here is a credential an INDEPENDENT MCP server — one that
holds only public keys and runs no NetClaw code at all — can verify offline,
without trusting the Border or NetClaw's own runtime.

VAID has no dedicated field for an externally-produced digest, so the binding is
carried in ``capability_set`` as a plain string entry
(``netclaw.border.assertion.sha256:<hex>``). That capability is inside the VAID's
signed bytes, and VAID's own attenuation rule (``caps_attenuate``: a child's
``capability_set`` must be a subset of its parent's) carries it to every
descendant automatically — no VAID protocol change, no new field.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from vaid_mint import prefix_entry

from netclaw_checkout import load_protected_contract

ASSERTION_SCHEMA = "netclaw.named.assertion.v1"
MAX_ASSERTION_TTL_MS = 60_000  # named_delegation.TTL_MS, mirrored as a sanity cap
ASSERTION_DIGEST_CAPABILITY_PREFIX = "netclaw.border.assertion.sha256:"


class AssertionRefused(Exception):
    """The adapter refused a Border assertion. ``reason`` is a short, stable
    code (not the raw NetClaw exception text) so a caller can branch on it
    without parsing prose."""

    def __init__(self, reason: str, detail: str = "") -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}" if detail else reason)


@dataclass(frozen=True)
class VerifiedAssertion:
    """A Border assertion that has passed NetClaw's own P-256 verification and
    this adapter's expiry/schema checks. ``payload`` and ``digest`` are both
    NetClaw's own values — the adapter computes nothing about the assertion's
    bytes itself."""

    payload: dict
    digest: str


def verify_border_assertion(envelope: dict, border_cert_pem: str, *, now: datetime | None = None) -> VerifiedAssertion:
    """Verify a presented envelope is a genuine, current, in-policy NetClaw
    Border assertion.

    Refuses (raises :class:`AssertionRefused`) for:

    - wrong schema (not ``netclaw.named.assertion.v1``)
    - a signature that does not verify against ``border_cert_pem`` (forged,
      tampered, or signed by a different key) — NetClaw's own
      :class:`ProtectedError` for "untrusted_key"/"invalid_signature"
    - malformed structure of any kind — any other NetClaw ``ProtectedError``
    - an assertion whose ``expires_ms`` has already passed at ``now``
    - a TTL wider than NetClaw's own named-path cap (should be unreachable
      through NetClaw's own signer, which enforces this already; checked here
      too so the adapter does not silently trust a differently-built producer)

    Does **not** refuse on revocation: NetClaw's named-assertion schema carries
    no revocation state, and this function's job is authenticity + freshness,
    mirroring the same split VAID itself makes between
    ``verify_vaid_authenticity`` and standing.
    """
    contract = load_protected_contract()
    try:
        payload = contract.verify(envelope, border_cert_pem, expected_schema=ASSERTION_SCHEMA)
    except contract.ProtectedError as exc:
        raise AssertionRefused("inauthentic", exc.code) from exc

    ttl_ms = payload["expires_ms"] - payload["issued_ms"]
    if not (0 < ttl_ms <= MAX_ASSERTION_TTL_MS):
        raise AssertionRefused("ttl_out_of_policy", f"{ttl_ms}ms")

    now = now or datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    if now_ms >= payload["expires_ms"]:
        raise AssertionRefused("expired", f"expired at {payload['expires_ms']}, now {now_ms}")

    digest = contract.sha256(envelope)
    return VerifiedAssertion(payload=payload, digest=digest)


def resource_prefix_entries(verified: VerifiedAssertion) -> list[dict]:
    """The VAID ``scope_boundary`` for a root minted from this assertion: one
    ``prefix`` entry per NetClaw resource clause, naming exactly the border,
    member, mcp and tool the assertion authorises. No wider: these are literal
    projections of ``verified.payload['resources']``, not an inference about
    what else might be reasonable."""
    entries = []
    for clause in verified.payload["resources"]:
        for key in ("border", "member", "mcp", "tool"):
            for value in clause.get(key, []):
                entries.append(prefix_entry(f"netclaw.{key}.{value}"))
    return entries


def capability_set(verified: VerifiedAssertion) -> list[str]:
    """The VAID ``capability_set`` for a root minted from this assertion: the
    action it authorises (``diagnose``), plus the binding capability carrying
    the assertion's own digest. Any child minted under this root can only
    narrow this set (``caps_attenuate``), so the binding is inherited, never
    re-asserted."""
    return [
        verified.payload["action"],
        ASSERTION_DIGEST_CAPABILITY_PREFIX + verified.digest,
    ]


def not_after_rfc3339(verified: VerifiedAssertion) -> str:
    """The root VAID's expiry ceiling: the assertion's own ``expires_ms``, as
    the whole-second RFC 3339 string ``issuer.issue_vaid_with_key``'s
    ``not_after`` expects."""
    dt = datetime.fromtimestamp(verified.payload["expires_ms"] / 1000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def assertion_digest_from_capabilities(capabilities: list[str]) -> str | None:
    """Recover the bound assertion digest from a VAID's own (signed)
    ``capability_set`` — what the auditor reads back to confirm the binding, no
    out-of-band lookup required."""
    for cap in capabilities:
        if cap.startswith(ASSERTION_DIGEST_CAPABILITY_PREFIX):
            return cap[len(ASSERTION_DIGEST_CAPABILITY_PREFIX):]
    return None
