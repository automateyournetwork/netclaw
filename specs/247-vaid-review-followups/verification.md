# Verification (2026-12-19)

With `vaid-mint==0.12.0`, `vaid-pop==0.3.0`, Python 3.12:
- `pytest examples/netclaw-vaid/tests`: 21 passed (18 existing + 3 new three-hop tests).
- `python run.py`: exit 0. `python auditor.py netclaw_vaid_audit_bundle.json`: exit 0, `Overall: PASS`, with the corrected revocation wording in its "did NOT prove" list.
- The non-cascading three-hop test reports only the middle link as revoked; the gate refuses the leaf and names the middle link, so the check does not depend on issuer cascade.
