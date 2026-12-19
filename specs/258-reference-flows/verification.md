# Verification

## Offline
- `tests/reachability/test_reachability_reference_258.py` (7 tests):
  - the real workshop snapshot with a derived reference: the port-lockdown divergence is confirmed, remediation does not copy, and the budget is reported;
  - candidates differ only by port, nearest first;
  - a supplied failing reference is refused as a baseline, and a supplied working one is used;
  - an access-list divergence names both entries;
  - a NAT divergence where only the reference is translated (the failing flow is exempt and has no route back);
  - a zero reference budget;
  - a working flow is reported as not failing.
- `tests/reachability`: 74 passed.

## Live, read-only (2026-12-19)
- Workshop CSR1KV_01 and BIG-IP over the workshop VPN. Evidence and results are kept privately under `~/.local/share/netclaw/issue481-ref-20261219/` (0600).
  - `--compare "can 10.0.12.85 reach 10.0.13.212 on tcp 443"`: BLOCKED (operationally supported, targeted live). Derived reference tcp/161 ALLOWED; earliest divergence security on the BIG-IP, confirmed (port lockdown does not allow tcp:443). Budget: 2 devices, 16 commands, 1 of 4 reference analyses.
  - `--reference '{"source":"10.0.12.85","destination":"10.0.13.212","port":8443}'`: the supplied reference is usable (ALLOWED), with the same confirmed security divergence. Cached evidence was reused (0 commands).
