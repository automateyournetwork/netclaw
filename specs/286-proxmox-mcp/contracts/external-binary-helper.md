# Contract: shared helper for external binary MCP servers

File: `scripts/lib/external-binary.sh`, sourced by `scripts/lib/install-steps.sh`. Pins: `config/external-binaries.json` (data-model.md). Callers pass only an id; the helper reads everything else from the pin.

| Function | Behavior |
|---|---|
| `extbin_check_platform <id>` | `uname -s` is Linux and `uname -m` is `x86_64` (WSL2 x86_64 included), else print the supported platform and return 2 **before any network call** |
| `extbin_install <id>` | check platform; refuse empty `sha256`; temp dir 0700 under the runtime home; download tarball, `.sha256`, `.cosign.bundle` over HTTPS from the repo's release URL for the pinned tag only; verify (1) pin hash, (2) published hash, (3) cosign (`extbin_cosign`); reject tar members that are absolute, contain `..`, or are links outside the tree; extract to `bin/<version>/`; `chmod 0755` binary; run `<bin> --version` and require the pinned version; flip `bin/current`; write `installed.json` last |
| `extbin_upgrade <id>` | same as install for the pin's version; the old version directory is kept until the new one passes `--version`, then removed; service restart is the caller's job |
| `extbin_remove <id> [--purge]` | remove `bin/` content and `installed.json`; never touches config or credentials unless `--purge` |
| `extbin_current <id>` | print installed version or nothing; used by the version gate |
| `extbin_cosign` | PATH `cosign` with major >= 3, else pinned fetch into `<runtime-home>/tools/` after hash check; prints the path used |

Invariants (each has a test):

1. A hash, signature, size or extraction failure leaves no new binary, directory, symlink or `installed.json`, and the previous install keeps working.
2. No sudo, no writes outside `<runtime-home>`, no Docker.
3. Output never prints bearer values or the full environment; the downloaded files are untrusted until step 3 passes and are never executed before it.
4. Exit codes: `0` ok, `2` unsupported platform or empty pin, `3` verification failed, `4` download failed, `5` extraction or version check failed.

Adding a server: one JSON entry plus a `component_install_<id>()` that calls `extbin_install <id>` and then its own configuration; no download code in the function.
