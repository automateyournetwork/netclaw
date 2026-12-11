# Triage ledger format

One file per cluster. One row per item, then a short evidence block per item.

```
| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-003 | High | FIXED | bgp-daemon-v2.py default MESH_OPEN=false; ... | tests/n2n/test_211_mesh_default.py; evidence/A-live-bgp.txt |
```

States: `FIXED`, `ALREADY-FIXED`, `FALSE-POSITIVE`, `ACCEPTED`, `DEFERRED` (see `../spec.md`).

Evidence block per item: what the report claimed, what HEAD actually does (file:line), the
decision and why, and what proves it.
