# Verification

## Offline

| Command | Result |
|---|---|
| `python3 -m pytest tests/sonic_edge` | PASS, 15 |
| `python3 scripts/dev/run-contract-tests.py --suite sonic_edge --prepare` | PASS |
| `python3 scripts/dev/verify-spec-artifacts.py` | PASS |
| `python3 scripts/dev/reconcile-mcp.py` (catalog, dependencies, docs, meraki-ids, packages, portability) | PASS |
| `deploy/sonic-edge/build.sh` | PASS. `linux/amd64` and `linux/arm64` docker-archive tarballs, about 41 MB each |
| Container smoke on this workstation, fixture snapshot, no switch | `/healthz` returned `ok: true`. `sonic_version` and `sonic_platform` returned the fixture text. `POST /v1/write` returned HTTP 403 and an audit line. Container ran as uid 10001 with a read-only root |

The unit tests start the HTTP agent against fixture snapshots. They do not SSH to a switch.

## Not tested

Physical EdgeCore hardware, community vs vendor SONiC image differences on a live box, reload survival, NOS upgrade survival, arm64 hardware (the arm64 image was built, not run on a switch), live model calls, and any write or change workflow.

## Surfaces

Updated: `README.md`, `SOUL.md`, `TOOLS.md`, `.env.example`, `docs/sonicclaw/README.md`, `scripts/README.md`. Not applicable: `config/openclaw.json`, `scripts/lib/catalog.sh`, `scripts/lib/install-steps.sh`, and a HUD node. This agent is installed on a switch, not as an MCP server of the workstation claw, same as the other Edge profiles.
