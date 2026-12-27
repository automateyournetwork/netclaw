# 306 – Community security, performance and feature hardening (Bobby G Roberts)

**Status**: Integrated. **Release**: 2.19.0 (owner-approved bump).

## Credit

This spec exists because **Bobby G Roberts ([@BobbyGR](https://github.com/BobbyGR))** reviewed NetClaw end to
end, fixed what he found, and published eight reviewed, tested pull requests in his fork
([BobbyGR/netclaw-review](https://github.com/BobbyGR/netclaw-review/pulls?q=is%3Apr+state%3Aclosed)).
Thank you, Bobby. The work is substantial: 18 commits, new tests for every change, and a written
spec, plan, research note and verification record for each area.

Attribution is preserved in the Git history. Every commit in this change was applied with `git cherry-pick -x`,
so **Bobby remains the commit author** and each message carries a `(cherry picked from commit …)` line pointing
at his original. Three of his commits were authored by the "Cursor Agent" he used as a tool and are likewise kept
as authored. Maintainer-only follow-ups (conflict resolution, renumbering, regenerated catalog, one test-fixture
update) are the only commits that are not his.

## What was integrated

| Fork PR | Area | Spec here | What it does |
|---|---|---|---|
| [#1](https://github.com/BobbyGR/netclaw-review/pull/1) | Blender MCP | (none, small) | Restricts Blender MCP to authenticated, local-only topology operations (`scripts/blender-mcp.py`, `blender_addon.py`). |
| [#2](https://github.com/BobbyGR/netclaw-review/pull/2) | Installer supply chain | [307](../307-installer-supply-chain/spec.md) | Verified downloads, pinned component sources, no remote-script piping, scoped build environments. Adds `config/installer-sources.json`, `scripts/install-source.py`, `docs/INSTALLER-TRUST.md`. |
| [#3](https://github.com/BobbyGR/netclaw-review/pull/3) | AWS MCP runtime | [308](../308-aws-mcp-runtime/spec.md) | Six locked AWS servers installed before discovery, launched without package resolution, named AWS profiles only, no raw key collection. Diagram server kept independent of AWS identity. |
| [#4](https://github.com/BobbyGR/netclaw-review/pull/4) | MCP environment isolation | [309](../309-mcp-environment-isolation/spec.md) | The shared launcher and single-call CLI pass only declared settings to children and withhold credential-bearing failure diagnostics. |
| [#5](https://github.com/BobbyGR/netclaw-review/pull/5) | MCP runtime pins | [313](../313-mcp-runtime-pins/spec.md) | Remaining direct MCP packages pinned; Splunk requires a local server; unpinned defaults migrated when managed state is absent. |
| [#6](https://github.com/BobbyGR/netclaw-review/pull/6) | Device command authorization | [310](../310-device-command-authorization/spec.md) | Multivendor CLI separates native display filters from host-shell commands; single and fleet reads share one policy that is enforced before any credential lookup or SSH. |
| [#7](https://github.com/BobbyGR/netclaw-review/pull/7) | HUD sessions | [311](../311-hud-session-security/spec.md) | Sessions bound to the active installation and issuer; key rotation invalidates browser, WebSocket and VS Code cookies; sign-ins are single-use and persisted. |
| [#8](https://github.com/BobbyGR/netclaw-review/pull/8) | Container privileges | [312](../312-container-privileges/spec.md) | gNMI and the experimental Itential Gateway Compose files no longer grant Linux capabilities; build inputs isolated. |

### Renumbering

Bobby numbered his specs 288–294 in his own sequence, which collides with specs already on main (288 baselines,
289 pyATS performance, 290 authorized evidence, 291 Ziti, 292–294 pyATS diagnostics). Here they are 307–313. Commit
subjects and code comments still say "(spec 288)" etc.; that text is his and is left as authored. Use the table
above to translate.

## Conflict resolution on integration

Branch point of the fork was `bcacf0f1` (spec 287). Main had moved 19 specs since.

- `README.md`: kept Bobby's AWS diagram wording (local SVG, no identity) and main's gNMI line, which now lists IOS-XE.
- `tests/unit/test_mcp_env_defaults.py`: catalog count is 76 (main's 77 minus the removed `aws-diagram-mcp` default).
- `config/components/effects.json`, `scripts/lib/catalog.sh`: generated; regenerated, not hand-merged.
- `tests/unit/test_standalone_enable_credentials.py`: the fixture checkout now also copies `scripts/lib/installer-env.sh`, which Bobby's `pip-helper.sh` now sources.

## Verification (this branch, rebased on main `a83b13b1`)

- All of Bobby's Python test files pass: 296 + 30 multivendor (run in a venv with `scripts` requirements installed).
- Full `tests/unit` + `tests/reconcile`: **no failures that are not already on unmodified main** after the fixture fix (the remaining failures are missing optional dependencies on the test host and are identical on main).
- HUD (`ui/netclaw-visual`, `npm test`): 760 passed, 0 failed, 1 skipped.
- `python3 scripts/build-catalog.py --check`: parity PASS. `reconcile-mcp.py`: every check passes except `startup`, which needs per-server venvs and fails identically on main.
- Not performed: live installs on a clean host, live AWS, live Blender, live Docker Compose. Fixture success implies no real-installation qualification.

## Follow-ups

- Run the installer end to end on a clean macOS and WSL2 host before release.
- No client build is published without owner approval.
