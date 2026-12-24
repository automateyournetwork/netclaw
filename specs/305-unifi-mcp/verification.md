# Verification: UniFi Network integration (spec 305)

All commands and results below were recorded by actually running them. Private addresses, hostnames and secrets
are left out.

## Pin (T004)

| Version | sha256 | Release |
|---|---|---|
| 0.9.1 (pinned) | `e11f24ade0464a1520a728281f1520b8d2bd09268ee9e398a97e6911ea4834dd` | https://github.com/mechubsec/rustunifimcp/releases/tag/v0.9.1 |

Checked by hand on 2026-12-24 before it was committed:
- `sha256sum -c rustunifimcp_0.9.1_amd64.tar.gz.sha256`: OK.
- `cosign verify-blob --bundle rustunifimcp_0.9.1_amd64.tar.gz.cosign.bundle --certificate-oidc-issuer https://token.actions.githubusercontent.com --certificate-identity-regexp '^https://github\.com/mechubsec/mecmcp/\.github/workflows/reusable-sign-release-tarball\.yml@[0-9a-f]{40}$' --certificate-github-workflow-repository mechubsec/rustunifimcp --certificate-github-workflow-ref refs/tags/v0.9.1 rustunifimcp_0.9.1_amd64.tar.gz`: Verified OK. The two `--certificate-github-workflow-*` flags are the stricter check proposed as a follow-up to spec 286's helper; the helper itself does not pass them yet.
- The extracted `rustunifimcp` hashes to `288004b38eb4c0f6aedae2e7b5d7d1b3e62847a55e2c8186d40a159ff1a401cc`, equal to `binary_sha256` in `BUILD-INFO`.
