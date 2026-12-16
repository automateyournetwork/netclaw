# Verification: Spec 222, NetClaw Border on an Itential Gateway 5

Released in NetClaw 2.1.0 (experimental). Live runs used the owner's Mac (OrbStack), a sandbox Itential
Platform and a second Platform for the peer Border, 2026-12-13 to 2026-12-14. Hosts, tenants, client IDs
and certificates are kept in local, untracked notes (FR-017).

## Success criteria

| SC | Result | Evidence |
|----|--------|----------|
| SC-001 clean volume to healthy Border in < 15 min | **Met, not timed** | The image built and provisioned a fresh volume; the gateway connected and `health` passed. Wall-clock time was not recorded. |
| SC-002 identity and audit survive 5 restarts | **Met** | 5 consecutive restarts and one in-place image upgrade: the Border stayed healthy, kept its key and its audit JSONL. |
| SC-003 Platform sees only the Border; no member endpoint reachable | **Met for tools; by construction for ports** | The Platform listed the 7 `netclaw-border_*` tools (plus one Border-fronted `member_<name>` tool per member) and nothing else. Members bind to loopback inside the container; an outside port probe was not recorded. |
| SC-004 every Platform call audited with the job/session reference | **Met** | Allowed, denied and failed calls each wrote one audit record with the Platform reference (`tests/itential-gateway/test_border_mcp.py`, plus live runs). |
| SC-005 Python, OpenTofu and Ansible services 3× each | **Partly met** | NetBox query (Python), NetBox sites (OpenTofu) and `netclaw-device-show` (Ansible, CML lab) completed through the Platform's run-service operation. Three consecutive runs per service were not separately recorded. |
| SC-006 no credentials, Platform addresses or customer names | **Met** | `tests/itential-gateway/test_hygiene.py` passes; the release diff was searched for private-key blocks, provider keys and private addresses. |
| SC-007 second Border peers, call each way | **Partly met** | A second gateway Border peered over NCFED; A→B delegation (subnet calculator, pyATS health check on a lab router) completed. A B→A call was not recorded. |

## Surfaces (beyond the SCs)

- **HUD:** Itential-only sign-in through a Platform workflow (one-time 2-minute link, 8-hour session),
  verified by the owner from the Platform UI. Service-account runs are refused.
- **VS Code:** "Connect VS Code" hand-off from the signed-in HUD, verified end to end with a local VSIX.
  Nothing published.
- **Mobile:** an iPhone enrolled to the Border over a LAN listener with a publicly trusted certificate.
  This found and fixed an app bug: a pending enrollment was stranded when iOS's Local Network prompt
  blocked the first connection (`test/enrollment_not_sent_test.dart`). Local development build only.
- **Slack:** waiting on workspace admin approval at release. The [Spec 230 follow-up](../230-slack-network-ops/verification.md) records the later Gateway channel and plugin fixes, a read-only report and the limits of the live check.
- **FlowAI:** a parent agent with three child agents calling the Border; skill
  `itential/agent-skills/network-agent-delegation` imported and pinned.

## Safety fix found in live testing

The itential member once used a shell and `curl` to attempt a Platform write. Only the Platform's own 403
stopped it. Since then:

- The member's tools are limited to `read` and the Itential MCP's `get_`/`describe_`/`export_` tools.
- 14 write-capable skills are out of member scope, and the Border refuses them by name.
- Platform credentials are no longer staged in the member workspace.

A read-only Platform group for the service account (layer 1) needs a Platform administrator, and is
documented, not automated.

## Automated checks (2026-12-15, rebased on main)

- `tests/itential-gateway`: pass (Python 3.10 and 3.12). `core.py` no longer needs Python 3.11+.
- `tests/n2n`: see the PR checks; includes the routing fix in `invocation.py` (inbound peer skill → owning
  Risk member).
- `scripts/verify-catalog-coverage.py`: PASS (`netclaw-border-mcp` exempt: gateway-consumed, not an agent MCP).
- `scripts/reconcile-mcp.py`: every surface passes except local `startup`. That fails only on modules not
  installed on this workstation (tweepy and others), the same as on `main`.

## Deferred (honest list)

- Gateway registration script and secret helper (T004–T007): replaced by Gateway Manager steps and the
  provisioner's client-mode secrets.
- Provisioner unit tests (T013), workspace skill (T028), README/TOOLS/SOUL and the HUD posture line (T029).
- Slack, a B→A NCFED call, timed SC-001, and repeated SC-005 runs.
- Itential identity for Mobile and Slack, NetClaw roles derived from Platform groups, Work Center
  approvals, and Platform→NetClaw over A2A: later 2.1 specs.
