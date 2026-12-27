# Implementation plan

**Branch** `292-pyats-cable-diagnostics` · [Requirements](spec.md) · [Research](research.md)

## Technical context

Python 3.10 to 3.12, MCP 2.3, pyATS and Genie 26.9. The Alpine Gateway image keeps its existing 26.11 override. The upstream server keeps its three-module layout.

## Sequence

1. Add and test the tools in `automateyournetwork/pyATS_MCP`, including a live check on a physical switch.
2. Pin that revision in `scripts/setup-pyats-runtime.py`, `deploy/itential-gateway/Dockerfile`, `mcp-servers/reachability-mcp/reachability/evidence_runtime.py` and the migration guide.
3. Route the two read tools through the bounded reader path in `scripts/pyats-managed.py`.
4. Add the `pyats-cable-diagnostics` skill and link to it from the network and troubleshooting skills. Update documentation, tool counts and release files.
5. Stage a real managed runtime and run the affected suites.

## Constitution check

New reads are read-only. The one disruptive action is off by default, limited to one port and needs explicit approval. No new server, credential, network listener or permission is added. The protected adapter is unchanged and still fails closed on other versions.

## Rollback

Restore the previous NetClaw source and run `setup-pyats-runtime.py --restore`. Do both together, because the reachability profile checks the runtime's revision.
