# Research: Spec 315 — one `netclaw setup` wizard, usable from OpenClaw

All findings were taken from the repository at `e9cc1f1c` (branch `315-netclaw-setup-wizard`) and from the owner's Mac on 2026-12-27. Nothing was installed or changed outside a scratch directory, and that directory was removed afterward (R2).

## R1. How the engine already isolates an OpenClaw claw

**Finding.** The engine installs one pinned CLI per claw into the claw's home and never uses a global or app CLI:

- `Harness.install` runs `npm install --global --prefix <home>/.setup/prefix openclaw@<runtimeVersion>` (`scripts/lib/setup_harness.py:62-63`).
- `runtimeVersion` must be listed in `config/components/harness-adapters.json` (only `2026.7.1-2`), enforced at `setup_harness.py:24`.
- `Harness.command()` is `<home>/.setup/prefix/bin/openclaw` (`setup_harness.py:32-34`).

Every child process gets the environment from `child_environment` (`scripts/lib/setup_secrets.py:60-92`):

- `HOME=<home>/.setup/os-home`, with XDG directories and `TMPDIR` under `<home>/.setup`.
- `OPENCLAW_STATE_DIR=<home>` and `OPENCLAW_CONFIG_PATH=<home>/openclaw.json`.
- `OPENCLAW_PROFILE` is **not** set.

On macOS the gateway runs from the engine's own LaunchAgent. The label is `<service.name>-gateway`, so `netclaw-<id>-gateway` (`scripts/lib/setup_risk.py:96-122`). The plist lives at `~/Library/LaunchAgents/<label>.plist` and the agent runs `openclaw gateway run` in the foreground. The engine never runs `openclaw gateway install` or `onboard`.

**Decision.** Keep this isolation model; it already satisfies most of FR-025. Add two things:

- Set `OPENCLAW_PROFILE=netclaw-<id>` in `child_environment`, so any profile-derived name the CLI computes (for example `gateway status`) can't resolve to the app's `ai.openclaw.gateway`.
- Put `logging.file=<home>/logs/openclaw.log` and `discovery.mdns.mode=off` in `base_config` (both found in R2). Confirm both against the pinned version with `config validate` in tests.

**Alternatives considered.**

- **Use `openclaw --profile <name>`** (state under `~/.openclaw-<name>`). Rejected: it conflicts with the engine's owned-home model and `HOME` redirection.
- **Use the app's CLI.** Rejected by the owner (FR-025, option A).

## R2. Proof that the pinned CLI coexists with the OpenClaw app

**Setup.** Scratch dir only, with `HOME` overridden to scratch.

```
npm install -g --prefix <scratch>/prefix openclaw@2026.7.1-2 --allow-scripts=openclaw   # rc 0, 388 MB
OPENCLAW_STATE_DIR=<scratch>/nc-home OPENCLAW_CONFIG_PATH=<scratch>/nc-home/openclaw.json \
OPENCLAW_PROFILE=netclaw-proof openclaw config set gateway.port 18909
openclaw gateway run --port 18909          # foreground, ~20 s, then terminated
```

**Observations.**

- `openclaw --version` returned `OpenClaw 2026.7.1-2 (0790d9f)` on Homebrew Node 24.24.0.
- While the proof ran, the app's gateway was listening on `127.0.0.1:18789` (bun) and the pinned gateway on `127.0.0.1:18909` (node). Both were up at once.
- Before/after hashes of `~/.openclaw/openclaw.json` and `~/.openclaw/bin/openclaw`, the `~/Library/LaunchAgents` listing and `launchctl list | grep openclaw` were **identical**.
- **Pitfall:** with only `OPENCLAW_PROFILE` set (no `STATE_DIR`), the pinned CLI still used `~/.openclaw`. Under the overridden `HOME` that was the scratch home; with the real `HOME` it would have written into **the app's** home. The env-only profile changes just the label (`gateway status` looked for `ai.openclaw.netclaw-proof`). `scripts/in2n-migrate.py:231` records the same behavior.
- **Pitfall:** the default file log is `/tmp/openclaw/openclaw-<date>.log`, shared between installs. The proof created it and it was removed afterward.
- **Pitfall:** the gateway advertises over Bonjour, and the second one became `Mac Studio (OpenClaw) (2)`. Companion apps on the LAN would see both.

**Decision.**

- The engine's explicit `STATE_DIR`/`CONFIG_PATH` is mandatory. Add a regression test that `child_environment` always carries both for OpenClaw.
- Every installer path must refuse an OpenClaw call whose state resolves to an existing installation's home (FR-022, FR-024).
- Set per-claw `logging.file` and `discovery.mdns.mode=off` (R1).
- Recorded as reusable procedure in the `openclaw-runtime` skill.

## R3. Detecting an existing OpenClaw, including the app

**Finding.** Detection today is narrow:

- `install.sh detect_existing` (`scripts/install.sh:171-197`) checks only `command -v openclaw`, the runtime config file, `systemctl`/18789 and the manifest.
- `setup_cli.existing_notice` (`scripts/lib/setup_cli.py:20-32`) checks only `~/.openclaw` and `~/.hermes`.
- The plan validator does not reserve `~/.openclaw` (`setup_plan.py:128-136`).
- `_targets` refuses non-empty homes only (`setup_engine.py:96-100`), so an empty or missing `~/.openclaw` (app installed but never opened) would be accepted.

**Observed app facts** (OpenClaw.app 2026.12.21):

- Bundle `ai.openclaw.mac`, at `/Applications/OpenClaw.app` (or `~/Applications`).
- CLI wrapper `~/.openclaw/bin/openclaw`. It exports `OPENCLAW_PROFILE=default` and runs the bundled Bun runtime.
- `gateway.mode`: `local` (or `remote` with `gateway.remote`). `gateway.port` is absent, which means the default 18789.
- There is no `ai.openclaw.gateway` plist; the app supervises the gateway.

**Decision.** Add one module, `scripts/lib/setup_existing.py`. It observes existing OpenClaw and Hermes installations, read-only and limited to non-secret fields (FR-028). It returns a list of `ExistingInstallation` records (data-model.md). Sources:

1. **App bundles.** `/Applications/OpenClaw.app` and `~/Applications/OpenClaw.app`, reading `CFBundleIdentifier` and `CFBundleShortVersionString` from `Info.plist` with `plistlib`.
2. **Homes.**
   - `~/.openclaw` and `~/.openclaw-<profile>`.
   - `$OPENCLAW_STATE_DIR` and `$OPENCLAW_HOME`.
   - The NetClaw runtime descriptor (`~/.config/netclaw/runtime.json`).
   - `~/.hermes`.
3. **Config fields.** `gateway.mode`, `gateway.port` and `gateway.remote.url` (host only), parsed with `json` from at most 1 MiB, never following symlinks. Nothing else is read.
4. **Services.**
   - `~/Library/LaunchAgents/ai.openclaw.*.plist` file names.
   - `launchctl print gui/<uid>/<label>` for `ai.openclaw.gateway`, `ai.openclaw.<profile>` and `application.ai.openclaw.mac*`.
   - On Linux, `systemctl --user` units `openclaw-gateway*`.
5. **NetClaw ownership.** `.netclaw-setup-owner.json` marks an engine-owned home. `netclaw-components.conf` marks a legacy `install.sh` home.

Unknown or unparsable app layouts fail closed: the install is reported as existing, its default home is reserved, and its default port band is reserved.

The **app is never executed** during observation. Its CLI is used only by `netclaw setup assistant` registration (R8) after review.

## R4. Ports an existing OpenClaw reserves

**Finding.** In the app's OpenClaw `dist/config-*.mjs`, with gateway port `G` (default 18789):

| Port | What it is |
|---|---|
| `G` | Gateway |
| `G+2` | Browser control (default 18791) |
| `G+9` to `G+108` | Browser CDP range (defaults 18800–18899) |
| 18799 | `DEFAULT_RELAY_PORT` |

`--dev` uses gateway 19001.

The terminal builder assigns `gatewayPort = 18789 + index*20` (`setup_cli.py:135`), which collides with the app's gateway and, for later claws, with the app's CDP range. `HostObservation.check` only tries `bind()` (`setup_observation.py:142-154`), so a stopped gateway is invisible.

**Decision.**

- Each existing OpenClaw installation reserves the band `[G, G+108]` plus 18799. These bands come from configuration, not from probing.
- `PlanValidator` refuses any claw endpoint inside a reserved band with `endpoint_reserved_by_existing_installation` (names the installation kind).
- The draft builder allocates gateway ports from 18900 upward in steps of 110, skipping reserved bands. Other endpoints keep their offsets and are checked against the same bands.
- Overlap between claws inside one NetClaw plan is not newly rejected, so existing valid plans stay valid (XV).
- Implementation must check these offsets against `openclaw@2026.7.1-2`'s dist and take the union.

## R5. Integration enable/admin tools: what the engine can call today

**Finding** (source inventory of the 15 FR-013 components; no tool was run):

| Component | Tool fit today | Main gaps |
|---|---|---|
| cisco-iq | `cisco_iq.py enable/diagnose --json`, honors `OPENCLAW_STATE_DIR`, both MCP layouts | region/account need argv templates; it rewrites the engine-owned `.env`/`openclaw.json`; no Hermes |
| netapi | `netapi.py account/diagnose --json`, reads the token from `.env` | `mcpServers`-only layout check; no Hermes |
| elastic-agent-builder | `elastic_mcp.py enable/diagnose --json` | `mcpServers`-only; ignores `OPENCLAW_STATE_DIR`; `--kibana-url` argv; no Hermes |
| forward | `forward-mcp-check.py` is non-interactive | needs `--env-file` and `--json`; `forward-enable.sh` aborts on EOF |
| ipfabric | none usable | probe puts the token on curl argv and always exits 0; needs a new diagnose |
| checkpoint | build already done by the engine recipe | needs a prune-only entry point using `OPENCLAW_CONFIG_PATH` |
| twitter | engine already writes all OAuth1 settings | needs a read-only credential check; OAuth2 is a browser native step; client id/secret are not in the catalog |
| chrome-devtools | detection plus `openclaw mcp set` | registration should come from the engine's registration phase; Chrome is a host prerequisite |
| navigator, holddown | `enable/diagnose`, non-interactive | need host-installed software; write `mcpServers`; ignore `OPENCLAW_STATE_DIR`; text diagnose |
| proxmox, unifi | `enable/diagnose` read `.env`, support both harnesses | `systemctl --user` breaks under the redirected `HOME`/`XDG_CONFIG_HOME`; WSL2-only; two-person mode needs sudo |
| qualys | `qualys_netclaw.py diagnose` | credentials via `qualys-cli configure` need the real user keyring; hardcoded `~/.openclaw` |
| netscaler | `netscaler_mcp.py` non-interactive with `--env-file` | catalog lacks NSIP/NITRO settings; `up` starts Docker |
| twilio | engine Comms Twilio path already covers it | voice whitelist has no engine setting |

**Cross-cutting findings:**

- `setup_process.run` starts children with `stdin=DEVNULL`, so there is no stdin channel for secrets.
- Most tools mutate the engine-owned `.env` or `openclaw.json`. `EffectRunner.observe` would then report a revision conflict unless the step adopts the new revisions.
- Three tools refuse the engine's `mcp.servers` layout, and two write a second `mcpServers` container.

**Decisions.**

1. **Lifecycle declarations.**
   - Add a closed `lifecycle` object to catalog components: `enable`, `diagnose`, `disable`, `rotate`. Each step names a repository tool, a fixed argument template whose placeholders resolve only to the component's own **public** settings, an optional `secretStdin` setting key, the harnesses it supports, whether it is `native`, and which owned files it may rewrite (`adopts`).
   - No plan field can add or change a step (FR-010).
   - Contract: [contracts/catalog-lifecycle.md](contracts/catalog-lifecycle.md).
2. **New engine phase `lifecycle`.** It runs after `registration` and before `inventory`. The effect id is `<claw>:lifecycle:<component>`. It runs `enable` once with:
   - `stdin` carrying at most one secret, then closed.
   - `--home <home>` and `--json` where supported.
   - The scrubbed environment.

   After the tool exits, the effect records new revisions of `adopts` files as its own artifacts. That keeps observe and cleanup consistent, and keeps cleanup limited to owned files.

   Exit-code mapping:

   | Result | Effect state |
   |---|---|
   | 0 | verified |
   | Declared refusal codes | `configuration_required` |
   | Anything else | failed |
   | Killed or timed out | unknown, never retried |
3. **Diagnose in verification.** `diagnose` (offline) runs in tier 2 for each lifecycle component, and `diagnose --live` in tier 3 where the tool declares it read-only. Results go in the report per FR-016.
4. **Tool changes are limited to what the engine needs.** No tool loses its interactive mode (FR-014, XV).
   - **Shared home and layout helper.** Factor `cisco_iq.runtime_home`/`_servers` into `scripts/lib/netclaw_tool_home.py`. Adopt it in `elastic_mcp`, `netapi`, `navigator_enable`, `holddown_enable` and `qualys_netclaw`.
   - **`--non-interactive` mode** for `checkpoint-enable.sh` (prune only), `ipfabric-enable.sh` and `forward-enable.sh` (diagnose only), `twitter_install.sh` (credential check only) and `chrome-devtools-enable.sh` (detect only, emit JSON).
   - **`--json`** for the diagnose commands that lack it.
   - **New diagnose** `scripts/ipfabric_check.py` on the `forward-mcp-check.py` pattern: reads `--env-file`, uses urllib, no redirects.
5. **Native-by-nature components** (FR-015) declare `native: true`. The wizard shows the exact native step and ends `configuration_required` until it observes the prerequisite: navigator, holddown, qualys credentials, the chrome-devtools browser, the netscaler container, proxmox/unifi user services and two-person mode, and twitter OAuth 2. Proxmox/unifi `enable` keeps the real user's `XDG_RUNTIME_DIR` and DBus only through an explicit `realUserSession` step flag, which is allowed only for those two and only on WSL2. That flag is reviewed as a native effect.
6. **Catalog gaps fixed in this spec:**
   - NetScaler `NETSCALER_NSIP`, `NETSCALER_NITRO_USER`, `NETSCALER_NITRO_PASSWORD`.
   - Twitter `TWITTER_CLIENT_ID`, `TWITTER_CLIENT_SECRET` (optional, OAuth 2).
   - The chrome-devtools `installer.mode` vs `effects.json` mismatch.

   The Twilio voice whitelist stays out of scope; it reports `configuration_required` with its existing operator path.
7. **Hermes.** Steps declare `harnesses`. Unsupported harnesses end `configuration_required` with `harness_unsupported` (FR-015a).

**Alternatives considered.**

- **Pass secrets in the environment.** Rejected (FR-012).
- **Rewrite the tools as engine adapters.** Rejected: it duplicates tested operator tools, and they must keep working standalone.
- **Let tools write `mcpServers`.** Rejected: dual layouts are refused by `cisco_iq` and may be ignored by OpenClaw.

## R6. Amending an engine-created installation

**Finding.** Every `runId`-bound check assumes one run per home:

| Check | Location |
|---|---|
| Ownership marker in `_targets` | `setup_engine.py:101-107` |
| Service launcher | `setup-service.py:22` |
| Node services | `claw-setup-services.mjs:31` |
| Service observation | `setup_risk.py:167` |
| Cleanup preview | `setup_cleanup.py:57` |
| Installation identity (`uuid5` of the `runId`) | `setup_deploy.py:179` |

Other constraints:

- `resume` rejects any binding change (`setup_engine.py:255-257`).
- The plan schema's top level forbids extra properties.
- The file phases write with `expected=None`.

The artifact journal already records the latest owned revision per path (`setup_effects.py:190`). Writers support expected-revision replacement (`setup_deploy.py:56-79`). Cleanup already treats `revision_changed` as drift (`setup_cleanup.py:83-85`).

**Decisions.**

1. **Plan link.** Plans gain an optional `revision` object `{previousRunId, previousPlanHash}`. Setup protocol **stays 1.0**, plan schema stays 1, and the new property is optional and additive. The published VS Code extension checks `config/setup-engine.json` for exactly `protocol 1.0` (`extensions/netclaw-vscode/src/setup/source.ts:60`), so a bump would break every installed extension against new source (FR-041, XV). The extension never emits `revision`, and the engine accepts plans without it unchanged.
2. **New operation `Engine.amend(plan, review)`.**
   - Requires the previous run to be settled (`verified`, `configuration_required` or `unverified`; never `unknown` or `paused`).
   - Requires the home marker to match it.
   - Rejects changes to immutable claw fields: `id`, `runtimeHome`, `workspace`, `harness`, `runtimeVersion`, `endpoints`, `service.name`, `role`.
   - Creates a new run that inherits the previous run's latest artifacts as a baseline.
3. **Diff-only review.** Effects whose deterministic id was already `verified` with an unchanged effect hash are carried over, not re-run. The review lists only added, changed and removed effects (FR-018). Credentials for existing settings are not asked for again.
4. **Drift.**
   - Before review, compare `artifact_revision` of every inherited artifact.
   - Any mismatch is listed. Overwriting requires typing `OVERWRITE <count>` in addition to the apply confirmation; otherwise amend refuses (FR-019).
   - Files that changed outside the wizard are never deleted, matching cleanup.
5. **Marker schema 2.** `{schema: 2, installationId, runIds: [...], runId: <current>, planHash}`. `installationId` is copied from the first run, so HUD identity is stable. All readers accept schema 1 and 2. The marker and `.setup/services.json` are rewritten with an expected revision as the last amend effect.
6. **Remove.** `netclaw setup remove <id>` is an amendment without the component. The removal subset is that component's owned artifacts, at their recorded revisions, using the cleanup rules. The MCP registration is regenerated with an expected revision. Unjournaled npm/venv trees stay, as with cleanup today.
7. The file phases (`skills`, `identity`) take the previous artifact's sha as `expected` during amend.

**Alternatives considered.**

- **Mutate the old run in place.** Rejected: it breaks the immutable audit.
- **Reinstall into a new home and migrate.** Rejected: it changes identity, ports and credentials.

## R7. Draft store and the review handoff

**Finding.**

- VS Code assistant drafts are files in a user-chosen workspace, with refs held only in memory (`extensions/netclaw-vscode/src/setup/assistant-session.ts:17-62`).
- Terminal review is `TerminalSession.review`, which asks the user to type `APPLY <hash12>` (`scripts/lib/setup_transport.py:57-66`).
- The draft hash is `sha256(canonical(plan))`. Python and TypeScript canonical JSON must stay byte-identical (`setup_schema.py:74-76`; `extensions/netclaw-vscode/src/setup/data.ts:39`).

**Decision.**

- A persistent private draft store at `~/.local/state/netclaw/setup/drafts/` (0700 directory, 0600 files), next to the engine state root.
- A draft ref is `draft-<32 hex>` (random) mapped to `{file, planHash, createdAt, origin}`. The cap is 128 drafts; the oldest unreviewed ones are pruned first.
- `netclaw setup review <ref>` loads the draft, recomputes the hash, refuses with `stale_plan` if it changed, then runs the same `TerminalSession` review and apply as `netclaw setup --plan`.
- Drafts never hold secret values: `contains_literal` is enforced on save.
- Contract: [contracts/netclaw-setup-cli.md](contracts/netclaw-setup-cli.md).

## R8. The OpenClaw setup assistant

**Finding.**

- The app's CLI supports `openclaw mcp set <name> <json>`, `mcp unset <name>`, `mcp list/show` and `openclaw skills install <local-dir> --as <slug>` (verified with `--help` on 2026.12.21).
- Constitution "MCP Server Standards" requires FastMCP (Python) or the official Node SDK, plus a README. `scripts/blender-mcp.py` is a hand-written exception and is not a precedent to copy.
- The repository-standard pins are `fastmcp==4.1.2` and `mcp==2.3.0`.

**Decisions.**

1. **New MCP server `mcp-servers/netclaw-setup-mcp/`** (FastMCP 4.1.2, MCP 2.3.0, stdio) with a README.
   - Exactly six tools: `netclaw_setup_observe`, `_catalog`, `_draft`, `_validate`, `_explain`, `_status`.
   - Input schemas are ported from `extensions/netclaw-vscode/src/assistants/setup.ts`, minus `secret_entry` and `review`.
   - It imports only read-only engine modules: `setup_schema`, `setup_plan`, `setup_observation`, `setup_existing`, and draft-store save. A test fails if it imports `setup_engine`, `setup_effects`, `setup_transport` or `setup_process`.
   - `draft` returns the ref and the exact command `netclaw setup review <ref>`.
2. **`netclaw setup assistant --openclaw [--home PATH] [--remove]`.**
   - Target selection lists the existing installations from R3. Choosing one is explicit.
   - Review shows the target, the CLI to be used, and the exact `mcp set` JSON and skill path.
   - Apply:
     - creates a private venv under `~/.local/share/netclaw/setup-assistant/`, installing with hashes from a new `config/setup-assistant-requirements.txt`
     - backs up `openclaw.json` (owned copy with sha)
     - runs the target's own CLI (`~/.openclaw/bin/openclaw` for the app) with `mcp set netclaw-setup …`, then `skills install <stamped skill dir> --as netclaw-install`
     - records a registration record
   - Refuses when `gateway.mode` is remote.
   - `--remove` runs `mcp unset` and removes the skill directory it installed (by recorded sha), then compares `openclaw.json` with the backup, excluding OpenClaw's own metadata, for SC-007.
3. **OpenClaw skill variant.** `installer/assistant-skills/netclaw-install/` gets an OpenClaw variant `SKILL.openclaw.md`, stamped at registration. It replaces "stage editor review" with "give the user `netclaw setup review <ref>` to run in their terminal" and keeps every other rule (FR-034).

**Alternatives considered.**

- **Node official SDK server reusing the extension bundle.** Rejected: the engine modules are Python, and a second implementation of plan validation would drift.
- **Hand-written stdio server.** Rejected by the constitution.
- **Edit `openclaw.json` directly.** Rejected (FR-033): the app keeps a config journal and `.last-good` copies.

## R9. Entry points: `netclaw setup`, install.sh, setup.sh

**Finding.**

- `scripts/netclaw` dispatches `sso` and `hud` before line 50, where `federation-control.py env` resolves a selected installation; that resolution can fail on a clean host. The main `case` is at lines 1060-1118.
- `install.sh` handles plan flags first through `scripts/lib/plan-cli.sh`.
- `plan-cli.sh` and `setup.sh` call bare `python3`. On the owner's Mac that is 3.9.6, below the engine minimum.

**Decisions.**

1. `netclaw setup` is dispatched before line 50, like `sso`/`hud`, so a clean host works.
2. A new `scripts/lib/python-select.sh` picks the first Python ≥ 3.10 from:
   - `$NETCLAW_PYTHON`
   - `python3.13` … `python3.10` and `python3` on PATH
   - `/opt/homebrew/bin` and `/usr/local/bin`
   - `uv python find '>=3.10'`

   It prints the choice. If none is found it stops with an install hint, and it never installs. `plan-cli.sh` uses it too.
3. Node is found the same way (PATH, then Homebrew, then the nvm/fnm/volta/mise default shims). An off-PATH interpreter is added to the engine's tool directories only when it is shown at review (FR-026).
4. **`install.sh` with no arguments.** It calls `setup_existing.py --summary`:
   - No installation: `exec netclaw setup`.
   - An installation exists: the current menu runs after the notice.
   - Scripted flags are unchanged, except for the R3 refusal: if the target home is an OpenClaw app home, or the app is installed and the target is `~/.openclaw`, `install.sh` and `setup.sh` stop before any npm install, onboard or `.env` write (FR-024).
5. `setup.sh` gets the same notice and refusal.
6. `install.sh --help` lists the plan flags as equivalents of `netclaw setup` (FR-008).

The constitution's "`install.sh` is a thin, unchanging dispatcher" is preserved: the changes are dispatch and refusal only, and no component logic moves into it.

## R10. Tests and how they run

**Finding.**

- Engine tests are `tests/test_setup_*.py` (about 55 modules) with fixtures in `tests/fixtures/setup/`. `tests/setup-installer/run-tests.sh` discovers `test_setup*.py`.
- The contract suite `setup-installer` runs in an isolated env (`python3 scripts/run-contract-tests.py --suite setup-installer --prepare`).
- The installer suite is `tests/installer/run-tests.sh`.
- Tool suites live in `tests/cisco-iq`, `tests/navigator`, `tests/holddown`, `tests/proxmox`, `tests/unit/test_standalone_enable_credentials.py` and others.
- VS Code: `npm test` and `npm run check` in `extensions/netclaw-vscode`.

**Decision.**

- New modules get `tests/test_setup_existing.py`, `test_setup_lifecycle.py`, `test_setup_amend.py`, `test_setup_drafts.py` and `test_setup_assistant.py`. They are picked up by the existing discovery.
- Server tests live in `tests/netclaw-setup-mcp/` and are added to `tests/contract-suites.json`.
- App detection is tested with fixture app bundles and homes under a temp `HOME`. Real-app qualification is the manual quickstart Q2 on the owner's Mac.
