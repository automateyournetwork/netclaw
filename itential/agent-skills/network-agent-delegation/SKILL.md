---
name: network-agent-delegation
description: Hand a read-only network task to a federated network agent (a NetClaw Border) through its gateway tools and bring back the answer. Use when a request needs live network facts the agent's own tools cannot reach, such as NetBox inventory, device show output from a pyATS testbed, CML lab state, or Itential Platform health, or when a request names NetClaw. Covers NetClaw Borders exposed as Gateway 5 MCP services. Assumes the agent has the Border's gateway tools (status, members, capabilities, delegate, ask, job result, audit lookup) for each cluster it may use.
---

# Network agent delegation

Send a read-only request to a NetClaw Border, wait for its job to finish, and report the result.

## When to use this skill

- The request needs facts held by a network system the Border fronts: a source of truth, lab
  devices, a network simulator, a calculator, or the automation platform itself.
- The request names NetClaw, a Border, a Risk, or one of the Border's members.
- Do not use it for changes. Borders refuse write-shaped requests until an approval step exists.

## Universal concepts

- **Border:** the only agent the platform talks to. It fronts a set of private **members**
  (its Risk). Members are never called directly; the Border picks and calls them for you.
- **Cluster:** each Border lives on its own gateway cluster. The same tool names exist once per
  cluster, so choosing the cluster chooses the Border.
- **Jobs:** delegate and ask start a job and return a job id at once. The answer comes from the
  job result tool, which waits up to 20 seconds per call.
- **Platform reference:** every call carries a reference to the current session or job, so the
  Border's audit trail can be matched to the platform's.
- **Federation:** Borders can be federated with each other; a Border may answer by asking a peer
  Border. You still call only the Border on your chosen cluster.

## Procedure

1. Identify the Border vendor from the request. Today only NetClaw is covered.
2. Open `references/netclaw/procedure.md` and follow it exactly. The tool names and the inputs
   they expect are in `references/netclaw/endpoints.md`. Each member's capabilities, and which of
   them are writes, are in `references/netclaw/members/<member>.md`.
3. Report the outcome in the procedure's status words: **answered**, **refused**,
   **no capable member**, or **timed out**.

## Known limitations

- Read-only. Write requests are refused by the Border, not queued.
- Long jobs (device sweeps, large inventories) can take several minutes; keep polling.
- A Border restart drops the platform connection for about 30 to 40 seconds.

## Tools

- Read the Border's status (identity, Risk name, peers).
- List the Border's members and their capabilities.
- List one member's capabilities, each marked read or write.
- Delegate a capability on one member, with a request in plain words.
- Ask the Border agent an open question (it chooses members itself).
- Read a job's status and result.
- Look up the Border's audit records by platform reference.

## Verification checklist

- [ ] The cluster matches the member that owns the capability
- [ ] The capability name came from the member guide or the member list, not from memory
- [ ] The capability is marked read
- [ ] The request text says read-only and names exactly what to return
- [ ] Every call carried the platform reference
- [ ] The job result tool was called until the status was done
- [ ] The answer reported came from the job result, unchanged in substance
