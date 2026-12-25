# Verification

2026-12-25, Linux amd64, Docker 29.10.2, base commit `1ddb174e`.

| Check | Result |
|---|---|
| `node --test tests/hostinger/settings.test.mjs` | PASS, 5 tests |
| Image build with `check-build.py` | PASS. Discovery: pyats 45 tools, gait 23, subnet-calc 1, drawio 8, rfc 3 |
| `tests/hostinger/smoke.sh` | PASS, 13 checks: non-root, password, sign-in, link reuse, host and origin refusals, replacement, refresh, kept testbed and session |
| Compose file alone in an empty directory | PASS |
| Domain without a password | PASS, startup refused with the reason |
| HUD in Chromium: sign in and send a message | PASS up to the provider. A deliberately invalid Anthropic key returned 401 from `api.anthropic.com` |
| Tool discovery after a restart | PASS for pyats and rfc |
| Memory, `minimal` profile | About 0.9 GB idle and during one chat |
| `reconcile-mcp.py` (catalog, dependencies, docs, packages, portability) | PASS |
| `verify-spec-artifacts.py` | FAIL for `306-community-security-hardening` only, already present on main |

The build environment used an intercepting HTTPS proxy, so the tested image
added that proxy's certificate and address, and switched Ubuntu's package
sources to HTTPS. The Dockerfile was otherwise unchanged.

The refresh check changed the recorded build id and restarted the same image.
An update between two different image builds has not been run.

## Not verified

- Hostinger: the button, Docker Manager, its variable handling and a real VPS.
- NEEDS_LIVE_CREDENTIALS: a completed model answer, and OpenRouter.
- A public certificate. The smoke test uses Caddy's private one.
- The GitHub workflow and the published GHCR image.
- Network devices, arm64, and profiles other than `minimal`.

`VERSION`, changelog and release notes are left for the maintainers to
coordinate with the merge.
