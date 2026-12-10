# Tasks — Spec 211

- [x] T001 Extract the 81-finding register and full report text (`findings-register.json`, `evidence/assessment-v17.txt`)
- [x] T002 Confirm every cited file still exists at HEAD (all 81 present)
- [x] T003 Spec, plan, ledger format
- [x] T010 [P] Cluster A — BGP daemon/federation; live loopback daemon attack before/after → `triage/A-protocol.md`
- [x] T011 [P] Cluster B — redfish/rag/nsm/n2n/catc/anta/halo/azure → `triage/B-fetch-mcps.md`
- [x] T012 [P] Cluster C — Nautobot family → `triage/C-nautobot.md`
- [x] T013 [P] Cluster D — multivendor/EVE-NG/Fortinet + Appendix D → `triage/D-cli-mcps.md`
- [x] T014 [P] Cluster E — labs/scripts/config/tooling → `triage/E-labs-scripts.md`
- [x] T015 [P] Cluster F — HUD/UI/mobile/VS Code → `triage/F-clients.md`
- [x] T016 [P] Cluster G — osv-scanner before/after, manifest bumps → `triage/G-dependencies.md`
- [x] T020 Integrate: cross-check every F-001…F-081, App C #1–#31, App D has exactly one state
- [x] T021 Full regression: touched contract suites, `scripts/reconcile-mcp.py`
- [x] T022 Independent review of the security-relevant diff
- [x] T023 Closure report `closure-20261210.md`; local commit (push/PR on owner approval; no merge, no publish)

## Round 2 — owner decisions 2026-12-10

- [x] T030 [P] F-022 Border-signed push (Border signer + phone verifier) → `triage/F-clients.md`
- [x] T031 [P] F-003 residual: NCFED draft §15/§17.2 + daemon import filters, max-prefix, Linux TCP-MD5 → `triage/A-protocol.md`
- [x] T032 [P] Hermes security-floor overrides + Dependabot + weekly OSV + `docs/DEPENDENCY-POLICY.md` → `triage/G-dependencies.md`
- [x] T033 [P] fastmcp 4.1.2 bump and qualification → `triage/G-dependencies.md`
- [x] T034 [P] F-009 requalification on local amd64 Debian 12 / Ubuntu 24.04 → `triage/E-labs-scripts.md`
- [x] T035 pnpm `--pm-on-fail=ignore` follow-up
- [x] T036 Security-team response `remediation-response-NCA-2026-11-16.{md,html}` (`build_response.py`)
- [x] T037 Full regression round 2 → `evidence/Z-full-regression-round2.json`; local commit
