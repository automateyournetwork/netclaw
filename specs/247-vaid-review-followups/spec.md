# Spec 247: VAID example review follow-ups — 2.1.23

Allan (VAID) reviewed [PR #478](https://github.com/automateyournetwork/netclaw/pull/478) (spec 237, 2.1.14) and confirmed it fails closed, verifies the whole chain and stops descendants of a revoked link. He made three non-blocking suggestions and flagged one wording issue. This spec does all four in `examples/netclaw-vaid/`.

- FR-1: A three-hop test (root → A → B): with nothing revoked B is allowed; revoking the middle link A refuses B while the root stays unrevoked; and with a non-cascading status source that reports only A as revoked, the gate still refuses B.
- FR-2: The README no longer says the first run shallow-clones NetClaw into `.netclaw-cache/`; in-tree the example imports NetClaw directly (`netclaw_checkout.py`, `NETCLAW_ROOT`).
- FR-3: The install lines in the README and `run.py` pin `vaid-mint==0.12.0` and `vaid-pop==0.3.0`, the versions tested.
- FR-4: The README and auditor describe VAID's `RevocationCheck` seam as pluggable; only its default in-memory revocation list is non-durable. This matches Allan's upstream correction.

No change to `gate.py`, to any VAID format or to NetClaw runtime code.
