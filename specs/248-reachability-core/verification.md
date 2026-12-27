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

## Hostname follow-up (2026-12-22)

Before the initial fix, four new hostname cases failed and the two IP controls passed. Review then
identified regressions with periods after prefixes and colons after hostnames. A second review
found that a colon directly before a protocol or service dropped both endpoints. Compared with
`375334f9`, the corrected parser preserves both endpoints for `web.example.com:tcp 443` and
`web.example.com:https` and also keeps the complete hostname in `app.example.com:DNS`.

- `pytest -q tests/reachability/test_reachability_core.py tests/reachability/test_reachability_mcp_262.py`
  passed all 78 cases. Coverage includes periods after IPv4 and IPv6 prefixes, adjacent protocols
  and services, compressed IPv6 ending in `::` and rejection of partial matches.
- `python3 scripts/run-contract-tests.py --suite reachability --json` reported 656 passed and
  13 opt-in pyATS tests skipped. The isolated environment was prepared with `--prepare`.

Reproduce from the repository root with the workshop snapshot.

```sh
python3 mcp-servers/reachability-mcp/analyze.py \
  --snapshot tests/reachability/fixtures/workshop_snapshot.json \
  'from 192.0.2.12 to app.example.com tcp 443'
```

The CLI exited 3 and asked for the address of `app.example.com`. The CLI and MCP handler preserved all
eight names checked. A synthetic resolver returning two addresses prompted a choice. No live DNS,
device access or opt-in pyATS runtime acceptance was exercised.

Spec artifacts, six declaration reconciliation checks, catalog coverage, contract list and matrix,
and release metadata passed. The Spec 248 patch proposal includes the [2.4.1 release notes](../../docs/releases/2.4.1.md).
The parser is part of the [reviewed engine fingerprint](../../docs/AUTHORIZED-EVIDENCE.md#named-hud-operation).
Deployments using a pinned engine require review of the updated digest before rollout.

## Port validation follow-up (2026-12-24)

On `1ddb174e`, the first request below analyzed port 12345 and the second analyzed only 443.
With the correction, the CLI exits 3 with `clarification.field` set to `port` for the first
and reports `request.destination_ports` as `443-445` for the second.

```sh
python3 mcp-servers/reachability-mcp/analyze.py --output json \
  --snapshot tests/reachability/fixtures/workshop_snapshot.json \
  'from 192.0.2.12 to 203.0.113.51 tcp 123456'
python3 mcp-servers/reachability-mcp/analyze.py --output json \
  --snapshot tests/reachability/fixtures/workshop_snapshot.json \
  'from 192.0.2.12 to 203.0.113.51 tcp 443 - 445'
```

- The core and MCP tests passed all 236 cases. The CLI and MCP handler agreed on 100
  offline snapshot cases. Both asked for clarification on `tcp "‘65’ 536"` and
  `port "443/tcp" -`, preserved `port 443/"tcp"` and kept the tenant in `tcp "443"[tenant "ACME"]`.
  All 65,536 integer ports normalized identically to their decimal strings in the request model.
- During review, the base and updated parsers produced the same request keys for 3,420
  valid inputs. Another 2,880 range examples retained both bounds and 11,520 malformed
  numeric examples prompted for the port. These comparisons used synthetic inputs.
- The final comparison combined nested quotes, scope labels, backticks and protocol suffixes.
  It preserved the request for 8,085 valid examples and prompted for clarification on
  4,344 malformed ones. All 450 ICMP requests with explicit ports also prompted for clarification.
- `python3 scripts/run-contract-tests.py --suite reachability --json` passed 814 tests with
  13 opt-in skips. TLS fixtures used loopback. No live devices, DNS or browser were exercised.
- Catalog coverage, six reconciliation checks, the contract list and matrix, and release
  metadata passed. `python3 scripts/verify-spec-artifacts.py` passed for Spec 248 in isolation.
  The full check reported two existing omissions on `1ddb174e` in Spec 306, which lacks
  `plan.md` and `research.md`.
