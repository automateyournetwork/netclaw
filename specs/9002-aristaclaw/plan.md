# Plan

- `mcp-servers/catalyst-edge-mcp/eos/` holds only what differs: `collector.py` (host, standard library), `parse.py` (eAPI JSON to
  the NX-OS table shapes), `device.py` (sign-in and session driver), `resources.py` (typed changes) and `__init__.py` (settings, words).
- The shared `nxos/` modules pick those pieces at import when the platform is `eos`. One process serves one platform.
- `NETCLAW_EOS_*` settings map to the shared names. Unknown or NX-OS settings are refused.
- `deploy/catalyst-edge/eos/` holds the image recipe, its start script and the host script run by two EOS daemons.
- The chat page accepted local answers marked `nxos` only. It now accepts `eos`; the bundle is rebuilt from source.
- A self-signed fallback certificate no longer causes a redirect to its made-up name. This affects every platform.

**Trust boundaries:** the collector is root on the host with fixed reads and no input. The application is uid 10001 with no
capabilities, a read-only root and no switch credential. A person's password lives for one request.

**Rollback:** `no daemon` for both daemons, restore the control-plane ACL and delete the directory on flash.

**Relationship to spec 9001:** this branch is based on `main`. Pull request 595 edits the same `nxos/` files, so this work must be
rebased after it merges, and the EOS tables checked against its additions.
