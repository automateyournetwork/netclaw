# Spec 263: reuse through the existing memory capability (issue #481 milestone 11; AC11, AC77) — 2.1.40

#481 stays open.

- **FR-1 (facts out):** each result carries `memory_facts`, in the memory MCP's own entity/key/value shape:
  - per VPN: entity = the device, key = `reachability.vpn.<map>.<seq>` or `reachability.vpn.<interface>`; value = kind, peers, remote prefixes, VRF, state and `observed_ms`;
  - per working reference: entity = `flow:<source>-><destination>`, key = `reachability.reference`;
  - the verdict: same entity, key = `reachability.verdict`, value = verdict, scope and the first root causes.
  Values are JSON of at most 4 KiB. They carry no credential, and BIG-IPs keep their spec 262 names.
- **FR-2 (facts in):** `reachability_analyze(remembered=…)` and `analyze.py --remembered FILE` accept single facts or whole `memory_get_facts` responses (at most 64). Anything that is not a reachability fact, or is malformed, is rejected and counted.
- **FR-3 (references, AC77, AC11):** fresh remembered working references for the same flow are tried before derived candidates (labelled `remembered`) and charged to the reference budget. A remembered reference that no longer works is reported as not trusted, and derivation continues. Stale ones (older than the freshness limit) are never used to choose a reference.
- **FR-4 (VPN topology, AC77):**
  - when a remembered VPN matches one in the current evidence, any change in peers, remote prefixes or state is a contributing factor (`remembered vs operational`);
  - when the destination falls in a remembered VPN's remote prefixes and the verdict is not ALLOWED, a `remembered` hypothesis names the device to collect.
  Memory never confirms a root cause.
- **FR-5 (verdict history):** if the flow's remembered verdict differs from today's, that change is a contributing factor.
- **FR-6:** `result.memory` reports what was remembered and what was used. Stale and rejected items are limitations.
- **FR-7 (boundary):** the reachability server never talks to the memory server. The agent records and retrieves, so memory keeps its own permissions, audit (GAIT) and lifecycle. The skill does both steps. The protected v3 tool (spec 261) is unchanged; protected analyses have their own per-user `memory_get`/`memory_put`.
