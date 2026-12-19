# Adapted from https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
# Copyright the VAID authors (Solara Associates). Licensed under the Apache License, Version 2.0;
# see ../../LICENSE and NOTICE. Modified for NetClaw (spec 237).
"""Coverage for the NetClaw + VAID example: adapter accept/refuse, the allowed
request, the widen-refusal, the post-revocation refusal, and the offline
auditor. Every test that builds a Border assertion depends on the
``netclaw_contract`` fixture (conftest.py), which skips cleanly if the pinned
NetClaw checkout cannot be fetched.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vaid_mint import (
    ChainVerification,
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
)
from vaid_mint.error import UnauthorizedError
from vaid_mint.mint_types import build_mint_pop_payload
from vaid_pop import canonical_request_signing_bytes

from adapter import (
    AssertionRefused,
    assertion_digest_from_capabilities,
    capability_set,
    not_after_rfc3339,
    resource_prefix_entries,
    verify_border_assertion,
)
from assertion_builder import build_signed_assertion, new_border_identity
from auditor import audit_offline, export_audit_bundle


def _holder_keypair():
    private = Ed25519PrivateKey.generate()
    return private, private.public_key().public_bytes_raw()


def _pop(seed: VaidSeed, private, public_raw):
    import uuid

    nonce = str(uuid.uuid4())
    issued_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = build_mint_pop_payload(seed, public_key_der=public_raw, nonce=nonce, issued_at=issued_at)
    signature = private.sign(canonical_request_signing_bytes(payload))
    return MintPop(nonce=nonce, issued_at=issued_at, signature=signature)


@pytest.fixture
def border_and_member():
    return new_border_identity("border-test"), new_border_identity("member-test")


@pytest.fixture
def signed_assertion(netclaw_contract, border_and_member):
    border, member = border_and_member
    envelope = build_signed_assertion(
        border, member_installation_id="member-001", member_identity=member, cidr="203.0.113.0/24"
    )
    return border, member, envelope


# ── adapter: accept ──────────────────────────────────────────────────────────


def test_adapter_accepts_a_genuine_assertion(signed_assertion):
    border, _member, envelope = signed_assertion
    verified = verify_border_assertion(envelope, border.cert_pem)
    assert verified.payload["action"] == "diagnose"
    assert verified.digest  # non-empty, NetClaw's own sha256


# ── adapter: refuse ──────────────────────────────────────────────────────────


def test_adapter_refuses_wrong_schema(netclaw_contract, signed_assertion):
    border, _member, envelope = signed_assertion
    tampered = copy.deepcopy(envelope)
    tampered["schema"] = "netclaw.named.result.v1"
    with pytest.raises(AssertionRefused):
        verify_border_assertion(tampered, border.cert_pem)


def test_adapter_refuses_tampered_payload(signed_assertion):
    border, _member, envelope = signed_assertion
    tampered = copy.deepcopy(envelope)
    tampered["payload"]["action"] = "execute"  # signature no longer covers this
    with pytest.raises(AssertionRefused) as exc_info:
        verify_border_assertion(tampered, border.cert_pem)
    assert exc_info.value.reason == "inauthentic"


def test_adapter_refuses_untrusted_key(signed_assertion):
    _border, _member, envelope = signed_assertion
    unrelated_border = new_border_identity("unrelated-border")  # did NOT sign this envelope
    with pytest.raises(AssertionRefused):
        verify_border_assertion(envelope, unrelated_border.cert_pem)


def test_adapter_refuses_an_expired_assertion(signed_assertion):
    border, _member, envelope = signed_assertion
    future = datetime.now(timezone.utc) + timedelta(seconds=120)
    with pytest.raises(AssertionRefused) as exc_info:
        verify_border_assertion(envelope, border.cert_pem, now=future)
    assert exc_info.value.reason == "expired"


# ── end-to-end: mint, delegate, allow, widen-refuse, revoke-refuse ──────────


@pytest.fixture
def minted_chain(signed_assertion):
    border, _member, envelope = signed_assertion
    verified = verify_border_assertion(envelope, border.cert_pem)

    issuer = ReferenceIssuer.ephemeral(1, "netclaw-vaid.test").assuming_nothing_revoked()
    mint = MintService(issuer, InMemoryAudit(), max_delegation_depth=2)

    root_key, root_pub = _holder_keypair()
    root = issuer.issue_vaid_with_key(
        agent_class="netclaw-diagnostic-agent",
        version="1.0.0",
        tenant_id="netclaw-border-ops",
        parent_vaid=None,
        scope_boundary=resource_prefix_entries(verified),
        capability_set=capability_set(verified),
        public_key_der=root_pub,
        not_after=not_after_rfc3339(verified),
    )

    sub_key, sub_pub = _holder_keypair()
    narrower = [e for e in root["scope_boundary"] if "tool." in e["value"] or "mcp." in e["value"]]
    child_seed = VaidSeed(
        agent_class="netclaw-diagnostic-subagent",
        version="1.0.0",
        tenant_id="netclaw-border-ops",
        parent_vaid=root["vaid_id"],
        scope_boundary=narrower,
        capability_set=root["capability_set"],
        public_key_der=sub_pub,
    )
    child = mint.mint_child(child_seed, root, _pop(child_seed, sub_key, sub_pub)).vaid

    return issuer, mint, verified, root, child


def test_child_scope_strictly_narrower_than_root(minted_chain):
    _issuer, _mint, _verified, root, child = minted_chain
    assert len(child["scope_boundary"]) < len(root["scope_boundary"])
    assert child["expires_at"] <= root["expires_at"]


def test_widening_delegation_is_refused(minted_chain):
    _issuer, mint, _verified, _root, child = minted_chain
    key, pub = _holder_keypair()
    over_wide = [{"kind": "prefix", "value": "netclaw.border.anything"}]
    seed = VaidSeed(
        agent_class="over-reaching",
        version="1.0.0",
        tenant_id="netclaw-border-ops",
        parent_vaid=child["vaid_id"],
        scope_boundary=over_wide,
        capability_set=child["capability_set"],
        public_key_der=pub,
    )
    with pytest.raises(UnauthorizedError):
        mint.mint_child(seed, child, _pop(seed, key, pub))


def test_independent_server_allows_before_revocation(minted_chain):
    issuer, _mint, _verified, root, child = minted_chain
    kernel_key = issuer.kernel_public_key()
    bundle = PresentedBundle([root])
    assert verify_chain(kernel_key, child, bundle) is ChainVerification.ATTENUATED
    assert has_capability(child, "diagnose")
    assert is_in_scope(child, "netclaw.tool.subnet_calculator")
    assert issuer.revocation_status(child) is RevocationStatus.NOT_REVOKED


def test_refused_at_next_check_after_revocation(minted_chain):
    issuer, _mint, _verified, root, child = minted_chain
    issuer.revoke(root["vaid_id"])
    # The document is still cryptographically authentic — revocation does not
    # change its bytes or its signature.
    assert issuer.revocation_status(child) is RevocationStatus.REVOKED


# ── auditor ───────────────────────────────────────────────────────────────


def test_auditor_pass(minted_chain, tmp_path, signed_assertion):
    issuer, _mint, verified, root, child = minted_chain
    _border, _member, envelope = signed_assertion
    bundle_path = export_audit_bundle(
        kernel_public_key=issuer.kernel_public_key(),
        root=root,
        child=child,
        assertion_envelope=envelope,
        assertion_digest=verified.digest,
        border_cert_pem=_border.cert_pem,
        out_dir=tmp_path,
    )
    bundle = json.loads(bundle_path.read_text())
    result = audit_offline(bundle)
    assert result.overall_ok
    assert any("ATTENUATED" in item for item in result.proved)
    assert any("bound to this exact Border assertion" in item for item in result.proved)
    assert any(item.startswith("REVOCATION:") for item in result.not_proved)


def test_auditor_detects_digest_mismatch(signed_assertion):
    """A root VAID genuinely, validly signed over the WRONG assertion digest
    (not tampered after the fact — the kernel signature covers this bogus
    value) must fail the auditor's binding check, not merely its chain check.
    """
    border, _member, envelope = signed_assertion
    verified = verify_border_assertion(envelope, border.cert_pem)

    issuer = ReferenceIssuer.ephemeral(1, "netclaw-vaid.test").assuming_nothing_revoked()
    root_key, root_pub = _holder_keypair()
    bogus_digest = "0" * 64
    root = issuer.issue_vaid_with_key(
        agent_class="netclaw-diagnostic-agent",
        version="1.0.0",
        tenant_id="netclaw-border-ops",
        parent_vaid=None,
        scope_boundary=resource_prefix_entries(verified),
        capability_set=["diagnose", "netclaw.border.assertion.sha256:" + bogus_digest],
        public_key_der=root_pub,
        not_after=not_after_rfc3339(verified),
    )
    sub_key, sub_pub = _holder_keypair()
    child_seed = VaidSeed(
        agent_class="netclaw-diagnostic-subagent",
        version="1.0.0",
        tenant_id="netclaw-border-ops",
        parent_vaid=root["vaid_id"],
        scope_boundary=root["scope_boundary"],
        capability_set=root["capability_set"],
        public_key_der=sub_pub,
    )
    mint = MintService(issuer, InMemoryAudit(), max_delegation_depth=2)
    child = mint.mint_child(child_seed, root, _pop(child_seed, sub_key, sub_pub)).vaid

    bundle = {
        "kernel_public_key_hex": issuer.kernel_public_key().hex(),
        "root": root,
        "child": child,
        "assertion_envelope": envelope,
        "assertion_digest_claimed": verified.digest,
        "border_cert_pem": border.cert_pem,
    }
    result = audit_offline(bundle)
    assert not result.overall_ok
    assert any("digest mismatch" in item for item in result.not_proved)
    assert assertion_digest_from_capabilities(root["capability_set"]) == bogus_digest


# ── gate.py: fail closed, whole chain, revoked links stop descendants (spec 237) ──

from vaid_mint import PresentedBundle as _Bundle  # noqa: E402
from gate import authorize  # noqa: E402


def _resource(verified):
    return f"netclaw.tool.{verified.payload['tool_call']['tool']}"


def _ok(minted_chain, status=None):
    issuer, _mint, verified, root, child = minted_chain
    return authorize(
        issuer.kernel_public_key(), child, [root], status or issuer.revocation_status,
        capability="diagnose", resource=_resource(verified),
    )


def test_gate_allows_a_valid_unrevoked_chain(minted_chain):
    assert _ok(minted_chain) == (True, "allowed")


def test_gate_refuses_revoked_root_for_its_descendant(minted_chain):
    issuer, _mint, _verified, root, _child = minted_chain
    issuer.revoke(root["vaid_id"])
    allowed, reason = _ok(minted_chain)
    assert not allowed and "revocation" in reason


def test_gate_checks_every_link_not_just_the_leaf(minted_chain):
    """A verifier whose cascade is absent still stops a revoked ancestor."""
    _issuer, _mint, _verified, root, child = minted_chain
    from vaid_mint import RevocationStatus

    def only_root_revoked(link):
        return RevocationStatus.REVOKED if link["vaid_id"] == root["vaid_id"] else RevocationStatus.NOT_REVOKED

    allowed, reason = _ok(minted_chain, only_root_revoked)
    assert not allowed and root["vaid_id"] in reason


def test_gate_fails_closed_when_revocation_is_unavailable_or_errors(minted_chain):
    from vaid_mint import RevocationStatus

    assert not _ok(minted_chain, lambda link: RevocationStatus.UNAVAILABLE)[0]

    def boom(link):
        raise ConnectionError("revocation service down")

    allowed, reason = _ok(minted_chain, boom)
    assert not allowed and reason == "error: ConnectionError"


def test_gate_refuses_a_chain_with_a_missing_or_wrong_ancestor(minted_chain):
    issuer, _mint, verified, root, child = minted_chain
    kernel = issuer.kernel_public_key()
    res = _resource(verified)
    assert not authorize(kernel, child, [], issuer.revocation_status, capability="diagnose", resource=res)[0]
    other = ReferenceIssuer.ephemeral(1, "other.test").assuming_nothing_revoked()
    assert not authorize(other.kernel_public_key(), child, [root], issuer.revocation_status,
                         capability="diagnose", resource=res)[0]


def test_gate_refuses_a_tampered_ancestor_even_with_a_valid_leaf(minted_chain):
    issuer, _mint, verified, root, child = minted_chain
    forged = copy.deepcopy(root)
    forged["scope_boundary"] = forged["scope_boundary"] + [{"kind": "prefix", "value": "netclaw.border.anything"}]
    allowed, _ = authorize(issuer.kernel_public_key(), child, [forged], issuer.revocation_status,
                           capability="diagnose", resource=_resource(verified))
    assert not allowed


def test_gate_refuses_missing_capability_and_out_of_scope_resource(minted_chain):
    issuer, _mint, verified, root, child = minted_chain
    kernel = issuer.kernel_public_key()
    assert not authorize(kernel, child, [root], issuer.revocation_status, capability="configure",
                         resource=_resource(verified))[0]
    assert not authorize(kernel, child, [root], issuer.revocation_status, capability="diagnose",
                         resource="netclaw.tool.pyats_run_show_command")[0]


# ── three hops: a revoked middle link stops its descendant (review follow-up) ──


@pytest.fixture
def three_hop_chain(minted_chain):
    """root -> A -> B. A is the middle link."""
    issuer, mint, verified, root, a = minted_chain
    b_key, b_pub = _holder_keypair()
    narrower = [e for e in a["scope_boundary"] if "tool." in e["value"]]
    seed = VaidSeed(
        agent_class="netclaw-diagnostic-subsubagent",
        version="1.0.0",
        tenant_id="netclaw-border-ops",
        parent_vaid=a["vaid_id"],
        scope_boundary=narrower,
        capability_set=a["capability_set"],
        public_key_der=b_pub,
    )
    b = mint.mint_child(seed, a, _pop(seed, b_key, b_pub)).vaid
    return issuer, verified, root, a, b


def _ok3(chain, status=None):
    issuer, verified, root, a, b = chain
    return authorize(issuer.kernel_public_key(), b, [a, root], status or issuer.revocation_status,
                     capability="diagnose", resource=_resource(verified))


def test_three_hop_chain_is_allowed_before_revocation(three_hop_chain):
    _issuer, _verified, root, a, b = three_hop_chain
    assert b["parent_vaid"] == a["vaid_id"] and a["parent_vaid"] == root["vaid_id"]
    assert _ok3(three_hop_chain) == (True, "allowed")


def test_revoking_the_middle_link_refuses_its_descendant(three_hop_chain):
    issuer, _verified, root, a, b = three_hop_chain
    issuer.revoke(a["vaid_id"])
    allowed, reason = _ok3(three_hop_chain)
    assert not allowed and "revocation" in reason
    assert issuer.revocation_status(root) is RevocationStatus.NOT_REVOKED  # the root is untouched


def test_middle_link_revocation_holds_without_issuer_cascade(three_hop_chain):
    """Only A reports REVOKED; B and the root report NOT_REVOKED. The gate still refuses B."""
    _issuer, _verified, _root, a, _b = three_hop_chain

    def only_middle_revoked(link):
        return RevocationStatus.REVOKED if link["vaid_id"] == a["vaid_id"] else RevocationStatus.NOT_REVOKED

    allowed, reason = _ok3(three_hop_chain, only_middle_revoked)
    assert not allowed and a["vaid_id"] in reason
