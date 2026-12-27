# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Technical context

Python 3.10 to 3.12, pyATS and Genie 26.9, one new entry in `_BUNDLES` in `automateyournetwork/pyATS_MCP`.

## Sequence

1. Add the bundle and its tests upstream, run it on the live switch and merge to `main`.
2. Pin the merge commit in `scripts/setup-pyats-runtime.py`, `deploy/itential-gateway/Dockerfile`, `mcp-servers/reachability-mcp/reachability/evidence_runtime.py` and `docs/PYATS-HTTP-MIGRATION.md`.
3. Add the skill, its test, catalog entry, counts and indexes. Link to it from `pyats-health-check` and `pyats-network`.
4. Rerun the affected suites and follow the skill on the live switch.
5. Prepare the release.

## Constitution check

Read-only. No new tool, server, credential or permission. Failed and missing evidence stay visible.

## Rollback

Restore the previous NetClaw source and managed runtime together.
