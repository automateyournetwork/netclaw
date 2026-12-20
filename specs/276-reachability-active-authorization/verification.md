# Verification

## Offline
`tests/reachability/test_reachability_active_276.py` has 9 tests:
- plan tokens validated, injection refused, IOS-only, the command allowlist;
- authorization: self-approval, lifetime, wrong requester, wrong key, other plan, tampered body, expiry, single use, ledger 0600;
- a key readable by others refused;
- without an authorization the checks are only proposed;
- an authorized plan runs exactly, is budgeted and compared, and a replay is refused;
- a disagreeing probe is a conflict, and the verdict is unchanged;
- snapshot mode and a missing key are refused;
- a partial ping is incomplete;
- the approver CLI requires an independent approver, and key creation gives 0600.

Results: reachability, protected and setup tests, 278 passed. The venv without paramiko: 254 passed, 1 skipped. `scripts/lib/protected_pyats.py` and `scripts/protected-tool-broker.py` are unchanged.

## Live (2026-12-20), DevNet always-on IOS-XE
A 0600 approval key was created with `approve_active.py --new-key`.

| Step | Result |
|---|---|
| Analysis without authorization | ALLOWED, 7 commands; `active_verification.status` proposed: `ping 10.10.20.50 source Loopback88 repeat 5 timeout 2` and the traceroute |
| Self-approval (`NetClaw-Agent` for `netclaw-agent`) | refused, exit 1 |
| Authorization from `lab-approver` | executed: ping 0/5, so `disagrees` and an `active_verification_disagrees` conflict (verdict still ALLOWED); traceroute recorded 15 timeouts |
| Same authorization again | refused: already used |
| Authorization presented by another requester | refused |

No credential appears in the results. Evidence is in `~/.local/share/netclaw/spec276-20261220/` (0600). The approver identity for the live run was a lab test identity.
