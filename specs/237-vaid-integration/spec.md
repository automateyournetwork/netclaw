# Spec 237: VAID integration example (2.1.14)

**Source:** https://github.com/solara-associates/vaid/tree/main/examples/netclaw-vaid (Apache-2.0). Owner approval to lift it, keeping license headers, came from the VAID author, who also offered to review the verification path.

## Requirements
- FR-1: Add the example under `examples/netclaw-vaid/` with attribution headers on every lifted file and a `NOTICE`.
- FR-2: It uses this repository's `protected_contract` directly (no pinned clone, no network at test time).
- FR-3: The server-side decision (`gate.authorize`) fails closed: any exception, non-`ATTENUATED` verdict, `REVOKED` or `UNAVAILABLE` status denies.
- FR-4: It verifies the full presented chain, and checks revocation for the leaf and every ancestor, so a revoked link stops its descendants without relying on issuer-side cascade.
- FR-5: Optional and isolated: no change to the Border, the federation protocol, the installer or any security enforcement.

## Review points for the VAID author
fail-closed (`gate.py`, tests `test_gate_fails_closed_*`), full chain not just the leaf (`test_gate_refuses_a_tampered_ancestor_*`, `test_gate_refuses_a_chain_with_a_missing_or_wrong_ancestor`), revoked link stops descendants (`test_gate_refuses_revoked_root_*`, `test_gate_checks_every_link_*`).

## Known limits
Revocation is VAID's live, in-process check; the auditor cannot prove revocation offline (upstream's stated gap). Only the read-only `diagnose` / `subnet_calculator` named path is exercised. Not wired into a running Border.
