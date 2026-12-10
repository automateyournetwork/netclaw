# Cluster G — dependency manifests (F-001, F-002, F-032, F-038, report section 10)

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-001 | Critical | FIXED (remaining residuals are ACCEPTED upstream caps only; fastmcp, Hermes and pnpm closed 2026-12-10) | Security floors in 36 MCP `requirements.txt`, 70 `config/python-components/*.txt`, `config/python-shared-constraints.txt`; Pillow / anyio / idna / python-multipart / httpx2 floors; npm locks for `ui/netclaw-visual`, `mcp-servers/twilio-env-mcp`, `scripts/genie-worlds`, `extensions/netclaw-vscode`, `installer/native-comms/openclaw/build-tools`; hashed locks re-pinned for telegram, google-chat, zoom-macos/wsl2, twilio-voice (+ `config/components/comms.json` integrities) | `tests/unit/test_211_dependency_floors.py`; `evidence/G-osv-before.json`, `evidence/G-osv-after.json`, `evidence/G-resolution-and-live-checks.txt` |
| F-002 | Critical | FIXED | `certifi>=2026.10.18` in multivendor-cli-mcp, n2n-mcp and 34 other requirements files, every component constraint file and the shared constraints | same test (`test_requirements_carry_certifi_floor`, `test_installed_certifi_drops_compromised_emsign_root`); `evidence/G-resolution-and-live-checks.txt` §2–3 |
| F-032 | Medium | FIXED | `mcp-servers/nautobot-mcp-v2/requirements.txt`: certifi floor + `httpx>=0.27.0,<1` | same test |
| F-038 | Low | FIXED | `mcp-servers/nautobot-golden-config-mcp/requirements.txt`: `httpx` → `httpx>=0.27.0,<1` (also nautobot-routing-mcp, which had the same bare entry) | `test_pillow_and_httpx_floors`; uv resolves httpx 0.29.0 |
| Sec. 10 | — | FIXED (same as F-001) | Covered by the F-001 work | counts below |
| Coord-1 | request | FIXED | certifi floor in multivendor-cli-mcp (its venv held 2026.7.22) | multivendor suite re-prepared, PASS |
| Coord-2 | request | ACCEPTED | paramiko stays 4.x: netmiko 4.7.0 declares `paramiko<5.0,>=3.5.0`; the SHA-1 advisory (GHSA-r374-rxx8-8654, Low) has no fixed release, and SHA-1 RSA is disabled in code by the owning cluster | PyPI metadata for netmiko 4.7.0 |
| Coord-3 | request | FIXED | `httpx>=0.27.0,<1` in nautobot-mcp-v2 and nautobot-routing-mcp | `test_pillow_and_httpx_floors` |

## Counts (osv-scanner 2.7.1, 2026-12-10)

The report's scan covered the files osv-scanner finds by name. Committed exact-pin lockfiles that it skips
(component constraint files, the Hermes companion constraints, hash-locked comms lockfiles) were scanned
too, with `-L requirements.txt:<file>`. Counts are distinct advisories (alias groups).

| Scope | Before | After |
|-------|--------|-------|
| Report scope (`scan source -r`, `.claude`, `.contract-test-envs`, `node_modules`, `vendor` excluded) | 140 (9 Crit, 70 High, 50 Med, 8 Low, 3 Unk); 26 package versions | 52 (6 Crit, 28 High, 16 Med, 1 Low, 1 Unk); 6 package versions |
| …same, ignoring the Pillow 12.3.0 line that applies only on Python 3.10 (see below) | — | 9 (0 Crit, 2 High, 6 Med, 1 Low) |
| Extra exact-pin manifests (constraints, hashed locks) | 89 (8 Crit, 48 High, 28 Med, 4 Low, 1 Unk) | 74 (8 Crit, 38 High, 27 Med, 1 Unk), nearly all from Hermes upstream pins |
| Union | 173 (11 Crit, 88 High) | 81 (8 Crit, 40 High) |

`npm audit --package-lock-only`: ui/netclaw-visual 9 → 0, twilio-env-mcp 4 → 0, genie-worlds 1 → 0,
netclaw-vscode 3 → 2 (moderate, dev-only minimatch), build-tools 1 → 0 (but see pnpm below).

## Remaining advisories after the change

| Package @ version | Where | Worst | State | Reason |
|-------------------|-------|-------|-------|--------|
| Pillow 12.3.0 | topology-diagram-mcp, **Python 3.10 only** | Critical | ACCEPTED | Pillow 13.0.0 (the fix) needs Python ≥ 3.11. On 3.11+ the marker line resolves 13.0.0 (verified: render works on 13.0.0 / py3.12 and 12.3.0 / py3.10). osv-scanner reports the lower marker line. The server only *draws* PNGs from structured topology data and never decodes untrusted images, so the decoder advisories are not reachable. |
| fastmcp / fastmcp-slim 4.0.11 | 38 requirements, 70 component constraints, zoom locks | Medium | FIXED (4.1.2, 2026-12-10) | GHSA-7xgj-8392-5q4r needs component authorization plus transforms. GHSA-vqqp-x5qm-5qp4 needs `ClientCredentialsOAuthProvider` / `PrivateKeyJWTOAuthProvider`. No NetClaw server uses either: a grep for transform/auth/OAuth-provider use over the tracked `mcp-servers`/`scripts`/`src` Python found none. Moving to 4.1.2+ is a spec-141 runtime change of about 150 sites: installer, `config/fastmcp-external-patches.json` after-hashes, `scripts/setup-gait-runtime.py` asserts, `labs/ha`, `config/openclaw.json` and contract-suite pins. It needs its own qualification. |
| oauthlib 3.3.1 | twitter-mcp | High | ACCEPTED | tweepy 4.17.0 (latest) declares `oauthlib<4`, so the fix (4.0.0/4.0.1) cannot be installed. The advisories cover the server side (RevocationEndpoint JSONP, PKCE comparison, device and token grants). tweepy uses only the OAuth1 client. |
| paramiko 4.0.0 | multivendor-cli-mcp | Low | ACCEPTED | No fixed release exists, and netmiko caps it below 5 (Coord-2). |
| minimatch 10.2.6 | extensions/netclaw-vscode (via `@vscode/vsce` 4.0.0, devDependency) | Medium | ACCEPTED | Build and packaging tool only. No fixed 10.x exists. npm's only fix is a semver-major *downgrade* of vsce to 3.9.1. Not shipped in the VSIX runtime. CI's `npm audit --audit-level=high` passes. |
| certifi 2026.5.20, PyJWT 2.13.0, Pillow 12.3.0, mcp 2.0.0, httpx2/httpcore2 2.7.0, opentelemetry-api 1.45.1 | `config/hermes-hud-agent-constraints.txt` and the Hermes channel locks dingtalk/feishu/google-chat/teams/telegram that inherit them | Critical | FIXED (security overrides, 2026-12-10) | These are exact pins in **upstream** Hermes v0.21.6's own `pyproject.toml` (reviewed revision 818c13be). A tighter constraint makes the companion unresolvable. Fixing it needs either a newer reviewed Hermes revision (upstream tags now go to v2026.9.24) or `uv --override` in `scripts/install-hermes-hud-agent.py` / `setup_comms.py`, and both need Hermes requalification. The Hermes companion's certifi does **not** affect `live_sot.py`, n2n-mcp or nautobot clients (F-002/F-032). |
| PyNaCl 1.5.0 | installer/native-comms/hermes/discord.txt | Medium | ACCEPTED | `discord.py[voice]==2.7.1` (Hermes-selected) declares `PyNaCl<1.6`. The libsodium input-validation advisory affects voice only. |
| pnpm (effective 11.2.2) | openclaw comms helper build | High | FIXED (coordinator, 2026-12-10: `--pm-on-fail=ignore` on the frozen install in `setup_comms_openclaw.py` and on `exec tsdown` in `build.py`; checked live with pnpm 11.29.0 under `packageManager: pnpm@11.2.2`: `--version` → 11.29.0, exec runs; comms catalog check and the 5 openclaw setup test modules pass) | build-tools now pins pnpm 11.29.0, and lock, integrity and comms.json are updated. But the pinned openclaw source declares `packageManager: pnpm@11.2.2`, and pnpm 11 hands the run to that version. Live check: `pnpm install` prints "using pnpm v11.2.2". With `--pm-on-fail=ignore` the same frozen install completes on 11.29.0 ("Done … using pnpm v11.29.0"). Adding that flag is a `scripts/lib/setup_comms_openclaw.py` and `build.py` change, outside cluster G. The exposure is build-time only, on a pinned, reviewed commit with `--frozen-lockfile --ignore-scripts`. |
| Pillow `>=10,<12` | `tests/contract-suites.json` unit-suite environment (test-only) | — | ACCEPTED | Test tooling, never shipped. Raising the cap is left to the suite's owners, because its tests may assume <12 behaviour. |

## F-001 · F-002 · F-032 · F-038 evidence

**Report claim.** 115 packages carry advisories, with certifi 2026.7.22 named as the worst. The report says
live HTTPS calls in multivendor-cli `live_sot.py`, n2n-mcp and the nautobot-mcp-v2 client trust compromised
emSign CAs. It also flags bare `httpx` in nautobot-golden-config-mcp.

**HEAD reality.**
- No tracked manifest pinned certifi 2026.7.22. Every MCP requirements file uses ranges. osv-scanner
  resolves them through deps.dev: in `--all-packages` output for `auvik-mcp/requirements.txt` every transitive
  dependency is the latest version except certifi at 2026.7.22. Floors are reported at the floor itself
  (Pillow>=10.0 → 10.0, `mcp` → python-multipart 0.0.9, anthropic>=0.40 → httpx2 2.9.1).
- **A fresh install today was not vulnerable** for those floor-artifact packages. `uv pip compile` of each
  HEAD manifest resolves certifi 2026.11.20, anyio 4.16.0, idna 3.21, Pillow 13.0.0, python-multipart 0.0.34,
  httpx2 2.18.1 and opentelemetry-api 1.46.1 (see `evidence/G-resolution-and-live-checks.txt` §1). The packages
  a fresh install really got vulnerable were the exact pins: fastmcp 4.0.11, oauthlib 3.3.1 (capped by
  tweepy), paramiko 4.0.0, the npm locks, and the Hermes and comms hashed locks.
- **Existing environments were vulnerable.** pip keeps an installed transitive dependency that still
  satisfies the range. On this host 23 environments held certifi 2026.7.22, including the multivendor-cli,
  anta, zabbix and zoom-rtms component `.venv`s and most `.contract-test-envs`. Twenty held
  opentelemetry-api 1.45.0. Re-running the installer would **not** have moved them. The fix is a floor.
- `certifi` bundle check (`evidence/...checks.txt` §3): the 2026.7.22 bundle contains `emSign ECC Root CA - G3`.
  2026.10.18 dropped all emSign roots. 2026.10.19+ restored the unaffected ones (G1). That matches the advisory.

**Decision and change.** Add explicit floors at the advisory's fixed version wherever the package arrives,
so the installer and the contract runner upgrade existing environments on their next run:
- `certifi>=2026.10.18` is in every MCP requirements file whose resolution includes certifi (36), in every
  `config/python-components/*.txt` (70), and in `config/python-shared-constraints.txt`. The component
  constraint files are what `scripts/lib/pip-helper.sh:181-191` passes with `-c` for installer component
  runtimes, so the floor also covers external, untracked components we cannot edit, such as ISE and ACI.
- ollama-mcp and twilio-voice-mcp: `anyio>=4.14.2`, `idna>=3.15`. twitter-mcp: `idna>=3.15`.
- topology-diagram-mcp: Pillow 13.0.0 on Python ≥ 3.11 and 12.3.0 on 3.10, using markers.
  **Pre-existing manifest bug fixed:** `numpy` was missing. networkx layouts import it, so every render
  raised `ModuleNotFoundError` on a fresh install. Reproduced in a clean venv before the fix, and rendered
  after it.
- genie-worlds-mcp and `config/python-components/genie-worlds.txt`: `python-multipart>=0.0.31`.
- src/netclaw_tokens: `httpx2>=2.12.0`, `httpcore2>=2.10.0`, `opentelemetry-api>=1.45.2`.
- nautobot-golden-config-mcp and nautobot-routing-mcp: `httpx>=0.27.0,<1`. nautobot-mcp-v2: `<1` added.
- Hashed locks were regenerated with each file's own recorded `uv pip compile` command, with existing pins
  kept and only `-P` upgrades applied: telegram tornado 6.6 → 6.6.2, google-chat oauthlib 4.0.0 → 4.0.1 and
  pyasn1 0.6.4 → 0.6.5 (also in `google-chat.in`), zoom-macos and zoom-wsl2 dnspython 2.9.0 → 2.9.2 and
  opentelemetry-api 1.45.1 → 1.46.1. twilio-voice.txt was re-run after its requirements changed; only the
  "via" annotations changed, because it already held fixed versions. The matching `sha256-` integrities in
  `config/components/comms.json` were updated: google-chat ×1, telegram ×1, zoom-macos ×2, zoom-wsl2 ×2.
  `setup_comms.py:284` and `setup_comms_tools.py` compare these. A changed lock makes an existing receipt
  mismatch, so the next setup run reinstalls, which is the intended upgrade path.
- npm: `ui/netclaw-visual` uses `npm audit fix --package-lock-only` plus raised direct floors (dompurify ^3.5.1,
  multer ^2.5.0, vite ^6.4.6, ws ^8.23.2). The lock now has body-parser 1.20.9, cross-spawn 7.1.2,
  qs 6.16.3, undici 8.14.1 and zod 4.6.7. twilio-env-mcp: `@modelcontextprotocol/sdk` 1.29.0 → 1.32.2 (exact),
  hono 4.13.24, @hono/node-server 2.1.11, cross-spawn 7.1.2. genie-worlds: ws 8.22.0 → 8.23.2. netclaw-vscode:
  qs 6.16.1. build-tools: pnpm 11.2.2 → 11.29.0, with the 25 version/source/integrity records in comms.json
  updated.
- `tests/contract-suites.json` unit environment: `certifi>=2026.10.18` added, so the regression test runs
  against a fixed bundle.

**Proof.** See the "Verification" section below and the transcripts in `evidence/G-*`.

## Verification

- `osv-scanner` AFTER, under the same flags as BEFORE: the counts table above (`evidence/G-osv-after.json`).
- `uv pip compile` of every changed requirements file on Python 3.10 and 3.12: all resolve. certifi resolves to
  2026.11.20 everywhere. Pillow resolves to 13.0.0 on 3.12 and 12.3.0 on 3.10.
- Contract suites (`run-contract-tests.py --suite <id> --prepare`) **PASS**: auvik-mcp, halo-mcp, multivendor,
  n2n, anta, bgp-intel, catc, cisco-psirt, fortinet, redfish, zabbix, telemetry, dot, fastmcp, mcp-tasks,
  convergence-read, installer. **Pre-existing failures**: hermes-hud (host Node 25.3 is refused),
  netconverter (1), setup-installer (1 failure, 13 errors: `component_effects_changed`), unit (13 failures in
  defenseclaw_enable and dotenv_onboarding). Each set is identical on a pristine `git archive HEAD` copy.
  In-tree, `scripts/lib/install-steps.sh` is also being edited by another cluster, which on its own triggers
  `component_effects_changed`.
- `tests/unit/test_211_dependency_floors.py`: 54 passed. On the old unit environment (certifi 2026.7.22),
  the runtime emSign check fails, which proves the test detects the defect.
- npm: netclaw-visual tests 707 pass, 0 fail, build passes. netclaw-vscode check, build and test pass, apart
  from 2 failures that need Node 24. twilio-env-mcp passes a live stdio initialize and tools/list on SDK 1.32.2.
  genie-worlds shows no change from HEAD.
- `python3 scripts/reconcile-mcp.py`: exit 1, before and after. The `pins` failure is the untracked
  `mcp-servers/humanrail-mcp-server` clone (0 tracked files). The `startup` failures are modules missing
  from the host interpreter. No dependency-pin finding names a file this cluster changed.
- `python3 scripts/check-dependency-pins.py`: exit 1 for the same humanrail reason only.

## Owner decisions / requests to other clusters

1. **fastmcp 4.1.2 runtime bump**: DONE 2026-12-10 (owner decision: schedule per best practice; the
   bump qualified, so it landed now). 132 files / 285 pins, 29 version-pinned external patches regenerated
   with an upgrade variant, zoom locks and `effects.json` regenerated. osv: no fastmcp finding at 4.1.2.
   Suites unchanged vs baseline; n2n-mcp (44 tools) and rag-mcp (10 tools) live over stdio.
   Evidence: `../evidence/G-fastmcp-bump.txt`, `G-fastmcp-bump-regression.json`.
2. **Hermes companion**: DONE 2026-12-10 via security-floor overrides (`config/security-overrides.txt`,
   `scripts/lib/security_overrides.py`): certifi 2026.10.18, PyJWT 2.15.0, Pillow 13.0.0, mcp 2.2.0,
   httpx2/httpcore2 2.12.0, opentelemetry-api 1.45.2. Channel locks regenerated. OSV on the Hermes
   files: 72 → 1 (the accepted PyNaCl cap). Hermes v0.21.6 installs, imports and passes the real-agent
   fixture 6/6. User knobs: `NETCLAW_DEP_OVERRIDES`, `NETCLAW_SECURITY_OVERRIDES=off`.
   Evidence: `../evidence/G-overrides-and-schedule.txt`.
2a. **Schedule**: `.github/dependabot.yml` (weekly, grouped, security separate, upstream caps ignored
   with reasons), `.github/workflows/osv-scan.yml` (weekly report), `docs/DEPENDENCY-POLICY.md`
   (SLAs Critical 7 d, High 30, Medium 90, Low next release; override and opt-out rules).
3. **pnpm** (DONE 2026-12-10 by the coordinator; text kept for the record): whoever owns `scripts/lib/setup_comms_openclaw.py` / `installer/native-comms/openclaw/build.py`
   should pass `--pm-on-fail=ignore` (or set `pmOnFail`) so the pinned 11.29.0 actually runs. A frozen
   install was verified working.
