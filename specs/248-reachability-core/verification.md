# Verification (2026-12-19)

## Offline
`pytest tests/reachability`: 42 passed. `scripts/reconcile-mcp.py`: unchanged, only the existing `startup` check
fails on this Mac (no per-server venvs), as on main.

## Live, workshop lab over its VPN, read-only
Targets: CSR1KV_01 (IOS-XE 17.03.05) and the workshop BIG-IP (14.1.5.2) via `collect.ssh_runner` and
`collect.rest_getter`. First run: 2 devices, 15 allowlisted commands/GETs, 10.1 s. Second run: both reused from the
private cache, 0 queries, identical results. The cache files are 0600 and contain no username or password.

| Request | Verdict | Why |
|---|---|---|
| 10.0.12.85 -> 10.0.13.212 tcp/443 | BLOCKED | CSR forwards on the attached /20 to the BIG-IP self IP; its port lockdown (`default` = tcp 22, 53, 161, 4353, 8443, ...) does not allow tcp:443 |
| 10.0.12.85 -> 10.0.13.212 tcp/22 | ALLOWED (operationally-supported) | forward and return paths deliver; scoped, not proof a service listens |
| 10.0.12.85 -> 192.168.10.50 tcp/22 | INDETERMINATE | default route to unmanaged 10.0.0.1, last verified hop CSR1KV_01; Gi1.800 has 192.168.10.0/24 configured but administratively down (configured-not-effective conflict, advisory remediation) |
| 10.0.13.212 -> 172.0.0.25 tcp/80 | INDETERMINATE | BIG-IP default route to unmanaged 10.0.0.1 |

The workshop BIG-IP has no virtual server, so the VIP legs are verified with fixtures built on its real pools and
routes; creating a test virtual server would be a write and was not done.

## Not verified
Firewalls, NAT rules, VPN, ACI, ISE, NetScaler, HUD/protected execution, scale (later milestones).
