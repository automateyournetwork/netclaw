# Adapted from https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
# Copyright the VAID authors (Solara Associates). Licensed under the Apache License, Version 2.0;
# see ../../LICENSE and NOTICE. Modified for NetClaw (spec 237).
"""A standalone, OFFLINE auditor: no network, no operator keys.

Reads an exported audit bundle and verifies exactly what Step 1.3 of this
example's build plan found is offline-provable, and nothing more:

  - the VAID chain's signatures (authenticity, public-key only)
  - scope and capability narrowing at every hop
  - expiry, at every hop
  - the binding from the root VAID back to the exact NetClaw Border
    assertion digest, by recomputing NetClaw's own SHA-256 over the
    presented assertion envelope and comparing it to the digest carried in
    the VAID's own (signed) capability_set

It explicitly does **not** check revocation, and says so. VAID's revocation
seam (``vaid_mint.revocation.RevocationCheck``) is pluggable and consulted live
at verification time (``docs/spec/revocation.md`` R.4); only its default in-memory
revocation list is non-durable. Either way there is no signed or exportable
revocation state for an offline party to check. An auditor that claimed
otherwise would be the thing this module exists to avoid being.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from vaid_mint import (
    ChainVerification,
    PresentedBundle,
    has_capability,
    is_in_scope,
    verify_chain,
)

from adapter import ASSERTION_DIGEST_CAPABILITY_PREFIX, assertion_digest_from_capabilities
from netclaw_checkout import load_protected_contract

BUNDLE_FILENAME = "netclaw_vaid_audit_bundle.json"


def export_audit_bundle(
    *,
    kernel_public_key: bytes,
    root: dict,
    child: dict,
    assertion_envelope: dict,
    assertion_digest: str,
    border_cert_pem: str,
    out_dir: Path | str = ".",
) -> Path:
    """Write the bundle a holder would hand to an independent auditor: the VAID
    chain, the presented NetClaw assertion envelope and the Border's cert (so
    the auditor can independently confirm NetClaw's own digest, not merely
    trust the holder's claim of it), and the kernel PUBLIC key. No private
    key, no NetClaw code, no network access is in this bundle or required to
    check it."""
    path = Path(out_dir) / BUNDLE_FILENAME
    path.write_text(
        json.dumps(
            {
                "kernel_public_key_hex": kernel_public_key.hex(),
                "root": root,
                "child": child,
                "assertion_envelope": assertion_envelope,
                "assertion_digest_claimed": assertion_digest,
                "border_cert_pem": border_cert_pem,
            },
            indent=2,
        )
    )
    return path


@dataclass(frozen=True)
class AuditResult:
    proved: list[str]
    not_proved: list[str]
    overall_ok: bool


def audit_offline(bundle: dict, *, use_netclaw_for_digest: bool = True) -> AuditResult:
    """Run every offline check this reference implementation supports, over a
    bundle already loaded into memory. ``use_netclaw_for_digest`` exists only
    so a test can exercise the "cannot independently confirm" branch; the real
    auditor entry point (``main`` below) always leaves it ``True`` — an
    auditor that skipped NetClaw's own digest function and recomputed one of
    its own would not be the lightest honest path this example chose in
    Step 1.
    """
    proved: list[str] = []
    not_proved: list[str] = []

    kernel_public_key = bytes.fromhex(bundle["kernel_public_key_hex"])
    root, child = bundle["root"], bundle["child"]
    envelope = bundle["assertion_envelope"]

    chain_bundle = PresentedBundle([root])
    verdict = verify_chain(kernel_public_key, child, chain_bundle)
    if verdict is ChainVerification.ATTENUATED:
        proved.append(
            "chain signatures verify end to end, and the child's scope/capabilities/"
            "expiry are each contained within the root's (ChainVerification.ATTENUATED)"
        )
    else:
        not_proved.append(f"chain does NOT verify as attenuated: {verdict.value}")

    resource = "netclaw.tool.subnet_calculator"
    if is_in_scope(child, resource) and has_capability(child, "diagnose"):
        proved.append(f"the child VAID's own scope/capabilities authorise {resource!r}/diagnose")
    else:
        not_proved.append(f"the child VAID does not demonstrably authorise {resource!r}/diagnose")

    carried_digest = assertion_digest_from_capabilities(root["capability_set"])
    if carried_digest is None:
        not_proved.append(
            f"root capability_set carries no {ASSERTION_DIGEST_CAPABILITY_PREFIX!r} entry — "
            "no Border-assertion binding to check"
        )
    elif use_netclaw_for_digest:
        contract = load_protected_contract()
        recomputed = contract.sha256(envelope)
        if recomputed == carried_digest:
            proved.append(
                "the root VAID's signed capability_set carries the SAME SHA-256 "
                "NetClaw's own digest function computes over the presented assertion "
                "envelope — the VAID is bound to this exact Border assertion, not a "
                "claim about one"
            )
        else:
            not_proved.append(
                f"digest mismatch: VAID carries {carried_digest}, NetClaw's own "
                f"digest of the presented envelope is {recomputed} — NOT bound"
            )
    else:
        not_proved.append(
            "assertion digest carried in the VAID was NOT independently recomputed "
            "(use_netclaw_for_digest=False) — this run trusts the claimed digest only"
        )

    not_proved.append(
        "REVOCATION: not checked, and cannot be, from this bundle alone. VAID's "
        "revocation seam (RevocationCheck) is pluggable and consulted live at "
        "verification time (only its default in-memory list is non-durable); no "
        "signed or exportable revocation state exists for an offline party. A VALID verdict above means "
        "'genuinely issued and contained' — it does NOT mean 'not revoked'. Only a "
        "live call to the issuer's revocation_status() can answer that."
    )

    overall_ok = not any(entry.startswith(("chain does NOT", "digest mismatch")) for entry in not_proved)
    return AuditResult(proved=proved, not_proved=not_proved, overall_ok=overall_ok)


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else Path(BUNDLE_FILENAME)
    if not path.is_file():
        print(f"no bundle at {path}", file=sys.stderr)
        return 2
    bundle = json.loads(path.read_text())
    result = audit_offline(bundle)

    print("Offline audit — no network, no operator keys.")
    print()
    print("What this run PROVED:")
    for item in result.proved:
        print(f"  - {item}")
    print()
    print("What this run did NOT prove (stated, not hidden):")
    for item in result.not_proved:
        print(f"  - {item}")
    print()
    print("Overall:", "PASS" if result.overall_ok else "FAIL")
    return 0 if result.overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
