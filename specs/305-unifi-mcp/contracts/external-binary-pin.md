# Contract: shared helper and pin entry

The helper contract is [spec 286's](../../286-proxmox-mcp/contracts/external-binary-helper.md) and is **not changed** by this spec: `extbin_check_platform`, `extbin_install`, `extbin_upgrade`, `extbin_remove`, `extbin_current`, `extbin_cosign`, the three ordered checks (repo-pinned sha256, published `.sha256`, cosign), safe extraction, `--version` check, symlink flip, `installed.json` last, and its invariants and exit codes (0, 2, 3, 4, 5).

UniFi adds exactly:

1. One entry under `servers.unifi` in `config/external-binaries.json` (data-model.md). `sha256` is `e11f24ade0464a1520a728281f1520b8d2bd09268ee9e398a97e6911ea4834dd` (v0.9.1); an empty pin would refuse to install.
2. `component_install_unifi()` in `scripts/lib/install-steps.sh`: platform check, `extbin_install unifi`, compare the tarball's `BUILD-INFO` `binary_sha256` with the installed binary (advisory, failure aborts like any check), print the next steps. It starts nothing and writes no unit.
3. Tests in `tests/unifi/test_helper.py` that reuse the harness and prove the second pin installs, upgrades and removes with no change to `scripts/lib/external-binary.sh`. If any helper change turns out to be needed, it is a defect in the 286 contract and is reported, not worked around.
