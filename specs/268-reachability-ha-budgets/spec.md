# Spec 268: High availability, budgets, concurrency and retries (issue #481 milestone 16; AC21, AC38, AC40) — 2.1.45

#481 stays open.

- **FR-1 (FHRP evidence):**
  - Parse `standby [N] ip/priority/preempt` and `vrrp N ip/priority/preempt` per interface.
  - Collect `show standby brief` and `show vrrp brief` only from devices whose configuration uses them, and parse their states.
- **FR-2 (groups):** one group per kind, group number, virtual address and VRF, with its members.
  - The active member is operational when its state is collected.
  - Otherwise the active member is inferred from priority (ties go to the highest interface address), with the basis stated.
  - Several active members, or none, are a conflict.
- **FR-3 (first hop and next hops):**
  - When several attached routers share one group covering the source, the active member is the first hop, with no clarification.
  - The virtual address is owned by the active member, so next hops and deliveries resolve to it.
  - An inferred active router is a limitation.
  - With a conflict, the gateway is still asked for.
- **FR-4 (failover outcome):** for the source's group, the forward path through each other up member is computed, including access lists.
  - A different outcome is a contributing factor.
  - With an inferred active router, a different outcome also makes an ALLOWED verdict CONDITIONAL.
- **FR-5 (BIG-IP):** `cm/failover-status` is collected. A virtual server on a unit that is not ACTIVE makes the result at most CONDITIONAL, with an `ha` entry and a limitation.
- **FR-6 (budgets):**
  - `Budget` adds tool calls (each engine run), retries, concurrency and result tokens, alongside devices, commands and time.
  - The model budget is fixed at zero.
  - Reference and targeted analyses stop with a limitation when the tool-call budget runs out.
  - `fit_tokens` shortens lists from the end, never the verdict, scope, root causes, limitations or explanation, and records the cuts under `truncated`.
  - CLI flags: `--max-tool-calls`, `--max-retries`, `--max-concurrency`, `--max-result-tokens`. MCP parameter: `max_result_tokens` (default 24000).
- **FR-7 (concurrency and retries):**
  - Devices are collected through a pool of at most `max_concurrency` workers, and charging is locked.
  - Transient failures are retried with exponential backoff while the retry and time budgets allow: timeouts, reset, refused or aborted connections, and non-authentication SSH errors.
  - Authentication, host-key, HTTP-status and allowlist failures are never retried.
