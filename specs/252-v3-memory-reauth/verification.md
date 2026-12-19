# Verification

## Offline
- `tests/n2n/test_protected_analysis_252.py`: 8 passed. Memory persists across one user's analyses and not across users, with 0700/0600 files and audited memory events; writes need an explicit grant, a write the analysis lacks is refused by policy and never runs, and malformed scopes and values are refused; the Border runs only the exact authorized memory step, once, and refuses a changed ordinal, argument, tool or approval binding; discovery shows the owner everything, a grantee only their grants' resources, and an ungranted user nothing (404); an amendment mid-run stops the analysis with `grant_changed`, its result is withheld, and a new analysis within the amended scope is approved again; a revocation mid-run withholds that result while an earlier one stays visible; only the owner amends, and only an active grant; the executor binds memory tools on top of the member binding.
- Spec 249-251 tests unchanged and passing. Protected, HA, named-access and enterprise suites: 2,464 passed. HUD: 739 passed (amend route, memory permissions); build passes.

## Live, 2026-12-19, GCP e2-standard-4, x86_64, Foundry gpt-oss-120b-dz

`labs/foundry/qualify_service.py`: real Border and member services, the production `DockerExecutor` and containers (guard `sha256:200fed16…`), calculator member.

| Scenario | Operations | Observed |
|---|---|---|
| memory | write `d08083ae-…`; alice `9688d254-…`; bob `75d5aa75-…` | Alice's first analysis ran `subnet_calculator` then `memory_put` (`lab-core` = `10.40.0.0/24 10.40.0.0 10.40.0.255`). Then, concurrently, Alice's new analysis read `lab-core` and repeated the note exactly; Bob's read the same key and got `found: false` ("No note named lab-core exists"). Namespaces afterwards: Alice `['lab-core']`, Bob `[]`. Isolation checks: `operation_not_found`, `unknown_grant`. Audit 27 records, valid. |
| amend | alice `16c19155-…` | The owner amended Alice's grant after step 2 (39 s). The run stopped with `grant_changed`; the result was withheld (`withheld: grant_changed`); the receipt was verified and kept. Audit 11 records, valid. |

Evidence is kept privately under `~/.local/share/netclaw/spec252-20261219/`; a scan found no Foundry key.
