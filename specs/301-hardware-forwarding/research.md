# Research

Read on 2026-12-23 from a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with Genie 26.9.

| Command | Live result | Use |
|---|---|---|
| `... fwd-asic resource tcam utilization` | Parsed. Highest table: Control Plane, 290 of 512 (56.64%) | Table limits. Control Plane is high by design, so judge it by change |
| `... fwd-asic resource utilization` | Parsed | Other ASIC resources |
| `... active ip route summary` | Parsed. 6 routes, 6 in hardware, 0 in the retry queue | Software against hardware |
| `... object-manager switch active f0 statistics` | Text. No pending, stale or error objects | Stuck programming |
| `... fwd-asic drops exceptions` | Parsed. Shows previous, current and difference | Drop reasons. The difference is since the last reading by anyone |
| `... punt cpuq rates` | Text. Rates over 10 seconds, 1 minute and 5 minutes | Current CPU load and drops, without a second reading |
| `... qos queue stats internal cpu policer` | Parsed | Drops by the CPU's protective rate limits |

`punt cpuq all` is parsed too, but is 23 KB and has the same drops, so it is left out. `show sdm prefer` gives the table template and is an optional follow-up.
