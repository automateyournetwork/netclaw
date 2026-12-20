# Verification and limits

## Source trust

All 340 reachability tests passed. The original SSH test expected unverified access when host keys were omitted. It now requires refusal before connection, verifies the pinned policy and separately exercises the explicit lab exception. The fixture checks the configured policy and performs no external SSH.

The 29 cases in `tests/reachability/test_source_trust_283.py` include real loopback HTTPS handshakes on all five client paths. A temporary matching trust bundle succeeded. An unrelated bundle and a different hostname failed. Redirects made no second request. Different NetScaler accounts stayed local to their client. Tenant, reference, profile, permission, authority and inventory mismatches were refused. Fresh cache entries prevented a login, and budget refusal prevented a new connection. Evidence from another tenant cannot invalidate the current tenant's conclusions.

## Installer, HUD and protected regression

The 28 installer follow-up tests, six HUD configuration checks and 741 HUD unit tests passed. One optional HUD case was skipped. Catalog generation, metadata and coverage checks passed across 128 components and 254 skills.

A shallow checkout of PR 525 lacked `origin/main`, causing the protected reachability test to exit 128. Both v1 protected files match the immutable v2.1.57 bytes. The updated test compares both SHA-256 digests directly. The 19 protected reachability cases passed locally. The signed allowlist, v1 adapter and broker are unchanged.

The first broader N2N run found a missing local NetBox source package in the historical R09 lab fixture. The six tracked source files from upstream `netboxlabs/netbox-mcp-server` commit `14ec2fe7fb7d1f998eb2bfc50aaa67382447cdd5` restored the optional test input. The client digest matched `scripts/netbox-compat.py` and all 22 R09 member tests passed. No upstream package or private fixture is included in this release.

## Limits and rollback

The [operator procedure](../../docs/REACHABILITY-SOURCES.md) covers migration, cache handling and rollback. The new profile is for an operator-controlled standalone deployment. Different tenants require separate processes and access policy. Real customer appliances, existing MCP reuse and protected configuration evidence need separate qualification. The protected engine must be reviewed and re-pinned when its source changes. No cloud resources or external appliances were used for these tests.
