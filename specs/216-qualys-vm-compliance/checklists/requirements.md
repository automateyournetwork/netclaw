# Requirements checklist: spec 216

## Content quality
- [x] Problem stated from the network-support user's view (issue #394 example questions)
- [x] Every requirement testable; success criteria measurable
- [x] Scope boundaries and out-of-scope modules listed
- [x] Open decisions recorded for the owner

## Issue #394 coverage
- [x] Package publisher and support status confirmed (official Qualys, MIT, 1.0.0) — research.md R1
- [x] Native MCP integration; no separate REST adapter — R4
- [x] Workflow 1 VM/VMDR starting from `vm_host_detection` — QID, CVE, severity, status, observation time
- [x] Workflow 2 Policy Compliance starting from `pc_posture_list` — device, policy, failed control, status, last assessment
- [x] Workflow 3 coverage — assessed, stale, unmatched, not visible; presence is not assessment
- [x] Routers, switches, firewalls first; coverage by platform and assessment type documented (docs/QUALYS.md)
- [x] Write guard on; independent NetClaw allowlist; `qualys_cli`, launches, remediation, policy changes never exposed
- [x] OS-keyring setup and troubleshooting, including after restart (docs/QUALYS.md); real reboot not exercised (stated)
- [x] Bounded paginated reads; timeouts/permission/incomplete explicit; one failure report; empty ≠ pass
- [x] Tests: pagination, unmatched, permission denial, service failure (+ stale, empty)
- [x] Mock-tested, not live-validated labelling

## Process
- [x] spec, research, plan, tasks, data-model, contracts, quickstart, verification
- [x] docs/ADDING-AN-MCP.md steps followed (see verification.md)
