# Plan — Spec 211

## Approach

Verify first, then fix. For every item: read the cited code at HEAD, decide whether the
defect is real and reachable, then either fix with a regression test or record why not.

Work is split into seven independent clusters (disjoint files) run in parallel:

| Cluster | Ledger | Items |
|---------|--------|-------|
| A — BGP daemon / federation (`protocol-mcp`) | `triage/A-protocol.md` | F-003 F-006 F-015 F-029 F-030 F-042 F-053 F-054 F-063 F-065 F-067 F-076; App C #1 #2 #17 #18 #22 #25 #6 |
| B — Fetch / credential MCPs | `triage/B-fetch-mcps.md` | F-004 F-008 F-010 F-011 F-016 F-021 F-025 F-073; App C #27 #9 #12 #13 #16 #7 #8 |
| C — Nautobot family | `triage/C-nautobot.md` | F-005 F-020 F-024 F-027 F-036 F-039 F-043 F-064 (+ code side of F-032) |
| D — multivendor / EVE-NG / Fortinet | `triage/D-cli-mcps.md` | F-002 (code) F-012 F-013 F-019 F-028 F-040 F-045 F-051 F-052 F-060 F-061 F-069 F-074 F-075; App D |
| E — labs / scripts / config / tooling | `triage/E-labs-scripts.md` | F-007 F-009 F-014 F-017 F-018 F-023 F-026 F-031 F-033 F-034 F-035 F-044 F-050 F-055–F-059 F-062 F-068 F-070–F-072 F-077–F-081; App C #21 #23 #24 #28 #29 |
| F — HUD / UI / mobile / VS Code | `triage/F-clients.md` | F-022 F-037 F-041 F-046 F-047 F-048 F-066; App C #3 #4 #10 #11 #14 #15 #19 #20 #26 #30 #31 |
| G — Dependencies | `triage/G-dependencies.md` | F-001 F-002 (pin) F-032 (pin) F-038; Section 10; osv-scanner re-scan |

All manifest/lockfile edits belong to cluster G only, to avoid conflicting writes.

## Verification

- Contract suites via `python3 scripts/run-contract-tests.py --suite <id> --prepare`.
- Live: a real `bgp-daemon-v2.py` on 127.0.0.1 with attack scripts for F-003/F-006/F-015,
  run before and after the fix (cluster A). Transcripts in `evidence/`.
- `osv-scanner scan -r` before/after (cluster G).
- `python3 scripts/reconcile-mcp.py` must exit 0 before push.

## Risk

Changing `NETCLAW_MESH_OPEN` / daemon API defaults can break existing meshes. Mitigation:
installer and systemd env templates set the values explicitly; docs updated (FR-006).
