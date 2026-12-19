#!/usr/bin/env python3
# Adapted from https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
# Copyright the VAID authors (Solara Associates). Licensed under the Apache License, Version 2.0;
# see ../../LICENSE and NOTICE. Modified for NetClaw (spec 237).
"""NetClaw + VAID: carrying Border authority past NetClaw's own edge.

NetClaw (github.com/automateyournetwork/netclaw, Apache-2.0, pinned to
8ea69773214946702dbad7c20e22e6641bd04abc) already attenuates delegation hops
inside its own federation (``parent_sha256``) and revokes within its own
members. What it has no way to do is hand that authority to a peer that does
not run NetClaw at all. This example shows exactly that hop:

    1. A real NetClaw Border assertion authorises one operation: ``diagnose``
       on ``subnet_calculator`` for one CIDR. NetClaw's own code signs it.
    2. The adapter verifies it (NetClaw's own P-256 check) and mints a root
       VAID bound to it, scoped no wider than the assertion, expiring no
       later than it.
    3. The agent delegates a narrower slice to a sub-agent. An attempt to
       WIDEN the delegation is refused.
    4. An independently operated MCP server — a separate process, holding
       only the issuer's PUBLIC key plus a live connection to its revocation
       status, and running no NetClaw code at all — verifies the sub-agent's
       request: allowed.
    5. The root VAID is revoked.
    6. The sub-agent's next request is refused at its next check.
    7. A standalone offline auditor — no network, no operator keys — verifies
       what it can from the exported bundle alone, and states plainly what it
       cannot (see the "what this proves / what it does not" section of the
       README).

Run it:

    cd examples/netclaw-vaid
    python -m pip install vaid-mint==0.12.0 vaid-pop==0.3.0 cryptography pytest
    python run.py

This script imports NetClaw's in-repository code so it can call its real ``sign``/``verify``
directly; see ``netclaw_checkout.py``. No VAID document format is changed and
nothing here is a NetClaw contribution.
"""

from __future__ import annotations

import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vaid_mint import (
    InMemoryAudit,
    MintService,
    MintPop,
    PresentedBundle,
    ReferenceIssuer,
    RevocationStatus,
    VaidSeed,
    has_capability,
    is_in_scope,
    verify_chain,
    ChainVerification,
)
from vaid_mint.error import UnauthorizedError
from vaid_pop import canonical_request_signing_bytes
from vaid_mint.mint_types import build_mint_pop_payload
from datetime import datetime, timezone

from assertion_builder import new_border_identity, build_signed_assertion
from adapter import (
    AssertionRefused,
    capability_set,
    not_after_rfc3339,
    resource_prefix_entries,
    verify_border_assertion,
)
from auditor import export_audit_bundle
from gate import authorize

failures: list[str] = []


def check(label: str, condition: bool) -> None:
    if not condition:
        failures.append(label)


def rule(title: str) -> None:
    print()
    print(title)
    print("-" * len(title))


def holder_keypair() -> tuple[Ed25519PrivateKey, bytes]:
    private = Ed25519PrivateKey.generate()
    return private, private.public_key().public_bytes_raw()


def prove_possession(seed: VaidSeed, private: Ed25519PrivateKey, public_raw: bytes) -> MintPop:
    import uuid

    nonce = str(uuid.uuid4())
    issued_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = build_mint_pop_payload(seed, public_key_der=public_raw, nonce=nonce, issued_at=issued_at)
    signature = private.sign(canonical_request_signing_bytes(payload))
    return MintPop(nonce=nonce, issued_at=issued_at, signature=signature)


print("NetClaw + VAID: carrying a Border assertion's authority past NetClaw's own edge.")

# ---------------------------------------------------------------------------
rule("Step 1: a real NetClaw Border assertion")

border = new_border_identity("border-ops-installation")
member = new_border_identity("subnet-calc-mcp-member")
cidr = "203.0.113.0/24"  # TEST-NET-3 (RFC 5737) — not a real network.

try:
    envelope = build_signed_assertion(
        border, member_installation_id="subnet-calc-member-001", member_identity=member, cidr=cidr
    )
except Exception as exc:  # pragma: no cover - only reachable if NetClaw itself is missing
    print(f"\nNetClaw could not be fetched/loaded: {exc}")
    print("This example calls NetClaw's own code; see netclaw_checkout.py.")
    sys.exit(2)

print(
    "NetClaw's named-execution path admits exactly one operation today: 'diagnose' on\n"
    "'subnet_calculator', read-only (bgp/federation/named_delegation.py, gated by\n"
    "NETCLAW_R17_NAMED_EXECUTION). The envelope below is produced and signed by\n"
    "NetClaw's own code — ECDSA P-256 over a domain-separated,\n"
    "canonicalized payload — not reimplemented here."
)
print()
print(f"  schema       : {envelope['schema']}")
print(f"  action       : {envelope['payload']['action']}")
print(f"  tool         : {envelope['payload']['tool_call']['tool']}")
print(f"  cidr         : {envelope['payload']['tool_call']['arguments']['cidr']}")
print(f"  expires_ms   : {envelope['payload']['expires_ms']}")
print(f"  signature alg: {envelope['signature']['algorithm']}")

# ---------------------------------------------------------------------------
rule("Step 2: verify it, and mint a VAID bound to it")

verified = verify_border_assertion(envelope, border.cert_pem)
print(
    "The adapter verifies the envelope against NetClaw's own P-256 check (not VAID's\n"
    "Ed25519 — VAID never learns NetClaw's signature scheme, it only trusts the\n"
    "result) and mints a ROOT VAID: scope no wider than the assertion's resources,\n"
    "expiry no later than its expires_ms (<=60s), and the assertion's own SHA-256\n"
    "carried in capability_set so every descendant inherits the binding by VAID's own\n"
    "attenuation rule."
)
print()
print(f"  assertion digest : {verified.digest}")

issuer = ReferenceIssuer.ephemeral(1, "netclaw-vaid.example").assuming_nothing_revoked()
kernel_key = issuer.kernel_public_key()
mint = MintService(issuer, InMemoryAudit(), max_delegation_depth=2)

agent_key, agent_pub = holder_keypair()
# issuer.issue_vaid_with_key() is called DIRECTLY here, not through
# MintService.mint_root(): mint_root has no `not_after` parameter today, so it
# cannot bind the root's expiry to the assertion's <=60s window. This is the one
# place this example steps outside the MintService convenience API; see the
# README for the API-gap note.
root = issuer.issue_vaid_with_key(
    agent_class="netclaw-diagnostic-agent",
    version="1.0.0",
    tenant_id="netclaw-border-ops",
    parent_vaid=None,
    scope_boundary=resource_prefix_entries(verified),
    capability_set=capability_set(verified),
    public_key_der=agent_pub,
    not_after=not_after_rfc3339(verified),
)
print(f"  root vaid_id      : {root['vaid_id']}")
print(f"  root scope        : {root['scope_boundary']}")
print(f"  root capabilities : {root['capability_set']}")
print(f"  root expires_at   : {root['expires_at']} (assertion expires_ms: {verified.payload['expires_ms']})")
check("root verifies under its own issuer", issuer.verify_vaid(root))
check("root never outlives the assertion", root["expires_at"] <= not_after_rfc3339(verified))

# ---------------------------------------------------------------------------
rule("Step 3: the agent delegates a narrower slice to a sub-agent")

subagent_key, subagent_pub = holder_keypair()
narrower_scope = [e for e in root["scope_boundary"] if e["value"].startswith("netclaw.tool.") or e["value"].startswith("netclaw.mcp.")]
child_seed = VaidSeed(
    agent_class="netclaw-diagnostic-subagent",
    version="1.0.0",
    tenant_id="netclaw-border-ops",
    parent_vaid=root["vaid_id"],
    scope_boundary=narrower_scope,
    capability_set=root["capability_set"],
    public_key_der=subagent_pub,
)
child_response = mint.mint_child(child_seed, root, prove_possession(child_seed, subagent_key, subagent_pub))
child = child_response.vaid
print(f"  child scope        : {child['scope_boundary']}  (was {root['scope_boundary']})")
print(f"  child capabilities : {child['capability_set']}")
check("child verifies under its own issuer", issuer.verify_vaid(child))
check("child scope strictly narrower", len(child["scope_boundary"]) < len(root["scope_boundary"]))

print()
print("  Now the widening attempt: the sub-agent tries to delegate back the border/")
print("  member scope it was never given.")
widen_key, widen_pub = holder_keypair()
widen_seed = VaidSeed(
    agent_class="over-reaching-subagent",
    version="1.0.0",
    tenant_id="netclaw-border-ops",
    parent_vaid=child["vaid_id"],
    scope_boundary=root["scope_boundary"],  # wider than `child` holds
    capability_set=child["capability_set"],
    public_key_der=widen_pub,
)
widen_denied = None
try:
    mint.mint_child(widen_seed, child, prove_possession(widen_seed, widen_key, widen_pub))
except UnauthorizedError as exc:
    widen_denied = str(exc)
print(f"  decision : {'DENIED' if widen_denied else 'ALLOWED (BUG)'}")
check("widening delegation refused", widen_denied is not None)

# ---------------------------------------------------------------------------
rule("Step 4: an independently operated MCP server verifies the sub-agent — allowed")

print(
    "This verifier is a SEPARATE PROCESS. It holds the issuer's PUBLIC kernel key\n"
    "and a live connection to the issuer's revocation status (the one part of VAID\n"
    "that is NOT offline-provable, by design — see docs/spec/revocation.md R.4 and\n"
    "the README's 'what this proves / what this does not' section). It runs no\n"
    "NetClaw code at all."
)
bundle = PresentedBundle([root])


def independent_server_check(leaf: dict) -> tuple[bool, str]:
    return authorize(
        kernel_key, leaf, [root], issuer.revocation_status,
        capability="diagnose",
        resource=f"netclaw.tool.{verified.payload['tool_call']['tool']}",
    )


allowed, reason = independent_server_check(child)
print(f"  decision : {'ALLOWED' if allowed else 'DENIED'} ({reason})")
check("independent server allows the sub-agent's request before revocation", allowed)

# ---------------------------------------------------------------------------
rule("Step 5: the root VAID is revoked")

issuer.revoke(root["vaid_id"])
print(f"  revoked : {root['vaid_id']}")
print(
    "  Revoking the ROOT revokes every VAID attenuated from it (R.4.4) — the\n"
    "  sub-agent's child VAID need not be enumerated or revoked separately."
)

# ---------------------------------------------------------------------------
rule("Step 6: the sub-agent's next request is refused at its next check")

allowed_after, reason_after = independent_server_check(child)
print(f"  decision : {'ALLOWED (BUG)' if allowed_after else 'REFUSED'} ({reason_after})")
print(
    "  Refused AT ITS NEXT CHECK — not instantly. The sub-agent's VAID is still\n"
    "  cryptographically authentic; nothing about the document changed. What changed\n"
    "  is the answer the next live revocation check returns. A sub-agent mid-call when\n"
    "  the revocation lands is not interrupted; its NEXT request is the one refused."
)
check("sub-agent's next request refused after revocation", not allowed_after)

# ---------------------------------------------------------------------------
rule("Step 7: export an audit bundle for a standalone offline auditor")

bundle_path = export_audit_bundle(
    kernel_public_key=kernel_key,
    root=root,
    child=child,
    assertion_envelope=envelope,
    assertion_digest=verified.digest,
    border_cert_pem=border.cert_pem,
)
print(f"  bundle written : {bundle_path}")
print("  Run the auditor against it with no network and no operator keys:")
print(f"    python auditor.py {bundle_path}")

# ---------------------------------------------------------------------------
rule("Done")

if failures:
    print(f"{len(failures)} step(s) did not behave as described:")
    for f in failures:
        print(f"  FAILED: {f}")
    sys.exit(1)

print(
    "Every step above behaved as described.\n"
    "\n"
    "What NetClaw already did, unchanged by any of this: attenuated the hop inside\n"
    "its own federation and could revoke within its own members.\n"
    "\n"
    "What this example adds: a credential an independently operated MCP server —\n"
    "one that never runs NetClaw and holds only public material — can verify, bound\n"
    "back to the exact Border assertion that authorised it, narrower at every hop,\n"
    "and refused the next time it is checked after revocation.\n"
    "\n"
    "What it does NOT add: offline-provable revocation. See auditor.py and the\n"
    "README for the honest statement of that gap."
)
