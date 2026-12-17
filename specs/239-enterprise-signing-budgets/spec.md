# Spec 239: Signed qualification registry and budget accounting (issue #472, part 2) — 2.1.16

#472 stays open. Enforcement in the signed protected contract is untouched.
- FR-1 (7.8, AC26): `enterprise-compat.py keygen|sign` and `validate --require-signed --pubkey` give an operator-signed registry. ECDSA P-256/SHA-256 over canonical JSON, detached signature, the public key pinned by the operator (never read from the signature file), key id bound. Edits, other keys, forged signatures and other algorithms fail. Private key written 0600.
- FR-2 (7.5, 7.6, AC8, AC9, AC14, AC21): `bgp/federation/enterprise_budget.py` tracks model calls, input/output tokens, tool calls, wall time, output bytes and devices from a validated policy. First breach latches; fixed refusal codes; unknown outcomes are not replayed; child budgets are capped by the parent's remainder and charge the parent.
- Not delivered: wiring the tracker into the contract (needs a reviewed contract version and live qualification), and everything in the #472 roadmap that needs live infrastructure.
