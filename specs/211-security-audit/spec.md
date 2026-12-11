# Spec 211 — R21 Security Audit Remediation (NCA-2026-11-16)

**Branch**: `211-security-audit` · **Created**: 2026-12-10 · **Status**: Closed — shipped in 2.0.0 (#400; closure-20261210.md)
**Input**: Two owner-supplied reports in this folder:
`NetClaw-Security-Assessment-2026-11-16-v17.html` (full evidence, 81 dossiers) and
`NetClaw-v1-13.html` (overview of the same assessment). Assessed revision `726038b6db2a`;
remediation is performed against `main` @ `e26176c7` (98 commits later).

## Goal

Every item the assessment raised is triaged against current HEAD and ends in exactly one
recorded state, with evidence:

| State | Meaning |
|-------|---------|
| `FIXED` | Real issue at HEAD; code/config changed; regression test or live check proves it. |
| `ALREADY-FIXED` | Real at `726038b6`, no longer present at HEAD; HEAD evidence cited. |
| `FALSE-POSITIVE` | Not a real issue (unreachable, misread, mitigated by design); evidence cited. |
| `ACCEPTED` | Real but deliberately not changed (lab-only, owner decision needed, upstream); reason and compensating control recorded. |
| `DEFERRED` | Real, not fixable in this spec; reason and follow-up recorded. |

## Scope

1. The 81 register findings F-001 … F-081 (`findings-register.json`).
2. Appendix C analyst observations #1–#31.
3. Appendix D credential-logging defects in `mcp-servers/fortinet-mcp/envelope.py`.
4. Section 10 dependency posture (re-scan with `osv-scanner` at HEAD).

## Functional requirements

- **FR-001** Each item above has a ledger row in `triage/*.md` with state, HEAD evidence
  (`file:line`, command output, or test name) and, if changed, the test that proves it.
- **FR-002** Network-facing defaults fail closed: no unauthenticated BGP mesh auto-accept,
  no unauthenticated NCTUN tunnel takeover, no unauthenticated mutation on the daemon API.
  Verified against a real `bgp-daemon-v2.py` on loopback, before and after.
- **FR-003** Agent-reachable tools that hold credentials or fetch URLs enforce an operator
  allowlist / private-address block / path containment (redfish, rag, nsm, nautobot, anta).
- **FR-004** Write tools that can change a Source of Truth are gated (ITSM/approval or
  explicit operator opt-in) and the gate cannot be bypassed by sibling tools.
- **FR-005** Supply chain: no Critical/High advisory remains in a shipped manifest unless
  recorded as ACCEPTED with reason; no unpinned `@latest` / `npx -y` in shipped config;
  root bootstrap scripts verify what they execute.
- **FR-006** No behaviour change breaks an existing qualified deployment silently: any
  changed default is documented and the installer/env templates set it explicitly.
- **FR-007** Existing contract suites for touched components still pass.

## Out of scope

- Billable cloud runs. Lab Terraform/GCP/Azure items are fixed in source only; no new cloud
  deployment is started (release gate and spend caps from R20 still apply).
- Publishing any client build (release gate: owner approval).
