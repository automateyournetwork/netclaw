# Verification

## Offline
- `tests/reachability/test_reachability_vpn_259.py` (9 tests):
  - collection reads crypto maps, never keys;
  - a policy-based VPN discovered and correlated (INDETERMINATE, last verified hop, not proof);
  - an inactive VPN reported, and its state unknown without session evidence;
  - NAT before encryption as a selector mismatch, with exemption remediation; the exempted case reaches the VPN;
  - a remote destination outside every selector, sent in clear;
  - route-based prefixes from routes, including recursive ones, with tunnel down blocking;
  - a remote source entering at its VPN;
  - the session parser;
  - a refused session command treated as not collected (real sandbox output).
- `tests/reachability`: 83 passed.

## Live, read-only (2026-12-19)
Evidence is kept privately under `~/.local/share/netclaw/issue481-vpn-20261219/`. Each device ran 7 commands, including the new section and `show crypto session brief`.
- **Workshop CSR1KV_01 (17.3.5, workshop VPN):** no crypto configuration and no sessions. `vpn` is empty.
- **DevNet IOS XE sandbox (17.15.4c):** no crypto configuration. The session command is refused, and that is now reported as not collected.
- **Key material:** no keyring, ISAKMP key or certificate content in either cache.
