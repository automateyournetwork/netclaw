# Spec 261: communication analysis inside protected analyses (issue #481 milestone 9; AC46, AC47, AC52, AC54; AC35 and AC45 in part) — 2.1.38

#481 stays open.

- **FR-1 (tool):** a contract v3 tool `reachability_analyze(source, destination, protocol, port)`. It takes two IP addresses of the same family, `icmp`, `tcp` or `udp`, and a port (1-65535 for TCP and UDP, 0 for ICMP). Any other argument shape is refused (`invalid_reachability_request`).
- **FR-2 (its own resource):** the tool's resource is `reachability`. A signed analysis names that resource exactly when it names the tool, so the owner's grant must name both. The tool is only valid alongside `pyats_run_show_command`, and the engine never reads a device itself.
- **FR-3 (trusted input only):** the engine runs in the member, with no network access, over this analysis's own finished, brokered device reads (Genie-parsed `show ip route` and `show ip interface brief`). Failed reads are not evidence. A device outside the analysis cannot be read to feed it (`resource_not_in_analysis`).
- **FR-4 (pinning):** the runtime opts in with `analysis_reachability: {path, sha256}`. It is accepted only on a hosted runtime with the v3 device adapters. The digest covers every module of the engine package and is folded into the binding's `tool_schema_sha256`, so the signed analysis names the exact engine. Each run re-checks every byte; a changed, added or removed module is refused (`analysis_reachability_changed`).
- **FR-5 (output):** the verdict and scope, up to 8 paths with their hops, root causes, hypotheses and limitations. It names the next hops where the evidence ends, so the agent can read the next device if it is in scope, and lists the reads it used. The output is capped at 16 KiB. It always states that configuration is not read in protected analyses, so interface access lists, NAT and VPN are not evaluated there.
- **FR-6 (budget and delegation, AC52):** each call is one brokered step, so it is checked, claimed, gated, finished and charged like any tool. A sub-agent keeps the tool only when its delegated resources include `reachability`.
- **FR-7 (unchanged):** `V3_SHOW_COMMANDS`, the v1 pyATS adapter and broker, and v1/v2 behavior are unchanged.
- **FR-8 (engine):** the engine accepts Genie-parsed route, interface and version output, as well as CLI text.
