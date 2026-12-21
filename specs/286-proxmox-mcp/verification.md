# Verification: Proxmox VE integration (spec 286)

Actual commands and results are recorded here as tasks complete (T051 collects the final run).

## T005 pin

- Release: https://github.com/mechubsec/rustproxmoxmcp/releases/tag/v1.1.0
- Asset: `rust-proxmoxmcp_1.1.0_amd64.tar.gz`
- Pinned sha256: `4c81824144a7992fefb1928e19732429c865424bd7192072e1b52d1c2d9ad6b2` (`config/external-binaries.json`, `servers.proxmox`)
- Verified by hand by the coordinator on 2026-12-20:
  - `sha256sum -c` against the published `.sha256` -> OK
  - `cosign verify-blob --bundle <bundle> --certificate-oidc-issuer https://token.actions.githubusercontent.com --certificate-identity-regexp '^https://github\.com/mechubsec/mecmcp/\.github/workflows/reusable-sign-release-tarball\.yml@[0-9a-f]{40}$' <tarball>` -> `Verified OK`
