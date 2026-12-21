# Research and decisions

## Where to preserve the command response

The [pinned pyATS bridge](../../scripts/setup-pyats-runtime.py) selects revision `727ff7d81a0deec9e6627ccc252cafae0aa2122d`. Its normal show path can issue another command after a parse error. Reusing that return value alone loses the original response on successful parsing. Extend [the managed tool](../../scripts/pyats-managed.py) with an explicit `route_evidence` output mode. Keep inline behavior unchanged. The new mode holds the managed inventory lock, uses the original validator and connection manager, executes an exact query once and parses already captured text. Never retry after an error. A connection or parse failure must not disclose exception contents.

## Path association

Offline checks used the installed Genie 25.2 `ShowIpRouteDistributor` with synthetic IPv4 data. The short static descriptor without `from … ago` leaves a zero-indexed path containing metric and share only. With two short descriptors, the second metric overwrites the first at key 0. A long descriptor followed by a short one may pair the first hop with the second metric. Counting or zipping rows would silently misassociate values.

Match an entire bounded entry including descriptor and immediately associated metric lines. For the recognized collapsed zero-index form, validate that its values describe the final pair, then reconstruct each path solely from its own lines. For ordinary one-based rows use explicit indices, exact cardinality and cross-check all overlapping values. Decline ambiguous mixtures. A corrected parser's values stay authoritative when they agree. For the separate full-table format, an empty next-hop item must be a parse gap rather than a drop.

## How to consume it

The [analysis wrapper](../../mcp-servers/reachability-mcp/reachability/engine.py) can attach sanitized observations even on early return. Keep them outside walking, policy, active verification and remediation. Revalidate syntax, timestamp and flow context at replay. Only operator-owned snapshots or a trusted in-process adapter can supply them. Memory and model parameters are not evidence sources. A signed v3 operation still only admits the existing command set and exact analysis schema. The protected engine is a digest-pinned package of top-level Python files. Keep its imports relative and standard-library only.

## Qualification

The [upstream report](https://github.com/CiscoTestAutomation/genieparser/issues/1014) is a reproduction, not a dependency upgrade. Use the installed 25.2 package, deterministic negative inputs, a separate real MCP round trip with a synthetic transport and a private workshop replay. Never commit the workshop response, addresses, identities, credentials or host keys.
