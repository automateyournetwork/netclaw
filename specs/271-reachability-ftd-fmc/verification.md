# Verification

## Offline
`tests/reachability/test_reachability_ftd_fmc_271.py` has 9 tests:
- the LINA access list: rule ids, names, `ifc`, trust and L7;
- `ifc` limits and the default rule;
- an L7 rule giving CONDITIONAL;
- configured and deployed agreeing;
- trust bypassing Snort;
- a pending deployment explaining a difference, with advice;
- a difference with nothing pending (inconsistent, CONDITIONAL), and an unknown deployment state;
- configured evaluation: zones, objects, disabled rules, the default action, unresolved objects;
- the collector: allowlist, named devices only, paging cap reported, budget.

Results: reachability, protected and setup tests, 231 passed. `reconcile-mcp.py`: only the local `startup` check fails, which is identical on main (Python modules missing on this Mac).

## Live (2026-12-20)
- The DevNet FMC REST sandbox did not answer (connection timeout), so FMC and FTD are fixture-qualified from the documented formats.
- Regression on the DevNet always-on IOS-XE: ALLOWED with 7 commands and an empty `policy_deployment`. Evidence is in `~/.local/share/netclaw/spec271-20261220/` (0600).
