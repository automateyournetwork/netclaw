# Verification

## Offline
`tests/reachability/test_reachability_ha_budgets_268.py` (13 tests):
- FHRP configuration, state and BIG-IP failover parsing;
- the operational active router as first hop (no clarification);
- an inferred active router that differs on failover makes the result CONDITIONAL;
- a known state keeps the verdict and reports the failover risk;
- two active members are a conflict;
- a virtual next hop resolves to the active router;
- a STANDBY BIG-IP does not serve the virtual server;
- the tool-call budget bounds references, and the model budget is zero;
- the result-token budget keeps the verdict and records cuts;
- transient-only retries within budget;
- bounded concurrency (peak equals the limit);
- thread-safe charging;
- FHRP state collected only when configured.

`tests/reachability` plus protected reachability (spec 261): 187 passed. One spec-262 test stubs the new retry wrapper so that it keeps testing naming only.

## Live (2026-12-20), DevNet always-on IOS-XE, read-only
- "10.8.8.9 → 10.10.20.50 tcp/22": ALLOWED, 7 commands. No FHRP is configured, so no extra command was run and `ha` is empty. The budget reports tool calls 1, retries 0, model calls 0 of 0, and concurrency 4.
- The same question from cache (0 commands) with `--max-result-tokens 700` removed 3 evidence items, 1 path and 1 hop's packet detail. The verdict, root causes and limitations stayed complete.

No lab device runs HSRP or VRRP, and the workshop BIG-IP is not reachable now, so FHRP and failover behavior are qualified on fixtures built from the documented output formats. Evidence is in `~/.local/share/netclaw/spec268-20261220/` (0600).
