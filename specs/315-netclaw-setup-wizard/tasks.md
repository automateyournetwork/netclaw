# Tasks: One `netclaw setup` wizard, usable from OpenClaw

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)
**Tests**: included. SC-001 to SC-007 need evidence, and the engine's existing `tests/test_setup_*.py` pattern is used.
**Format**: `- [ ] T### [P] [US#] Description with path`. `[P]` means different files and no dependency on an unfinished task.
**Commit sizing**: each `COMMIT n` line closes one reviewable commit of about 400 hand-written changed lines or fewer. Generated files (`scripts/lib/catalog.sh`, `config/components/effects.json` hashes, `tests/fixtures/setup/catalog-baseline.json`) are regenerated in the commit that causes them and are not counted. Run the Codex review gate on each commit (load `codex-review-gate` first).
**Attempt budget**: 10 attempts per task (pocock-workflow loop record), logged in `verification.md`.
**Stop rule**: a task that finds it must bump setup protocol 1.0, or change behavior of a legacy interactive path, stops and reports instead (plan.md Constraints, XV).

## Phase 1: Setup

- [X] T001 Create `specs/315-netclaw-setup-wizard/verification.md` with sections for each quickstart run (Q1–Q5), the loop record table and the R2 proof summary (no private hashes or host names)
- [X] T002 [P] Create fixture tree `tests/fixtures/setup/openclaw-app/`:
  - a fake `OpenClaw.app/Contents/Info.plist` (bundle `ai.openclaw.mac`, version `2026.12.21`)
  - an app home with `openclaw.json` (mode local, no port), plus a second variant with port 19100, a remote-mode variant, an unparsable variant and an oversized variant
  - the `bin/openclaw` wrapper text
  - decoy `.env`, `mac-control.token` and socket placeholder files that must never be opened
  - Done as static files (bundle plist, wrapper, base config) plus `tests/setup_app_fixture.py`, which builds the variants and decoys in a temp tree.
- [ ] T003 [P] Add suite `netclaw-setup-mcp` (isolated env with `fastmcp==4.1.2`, `mcp==2.3.0`, prepend_path, 600 s) to `tests/contract-suites.json`, and create `tests/netclaw-setup-mcp/run-tests.sh`. **Deferred to Phase 7, with T049** (2026-12-27): CI builds its matrix from every declared suite, and a suite with no tests yet would fail it.

COMMIT 1 (verification record, fixtures, suite declaration)

## Phase 2: Foundational (blocks every story)

**Purpose**: existing-installation observation, interpreter selection and the isolation fixes that every later phase relies on (research R1–R4, R9).

- [X] T004 [P] Write `tests/test_setup_existing.py` against T002 fixtures under a temp `HOME`:
  - Kinds, homes, CLI paths and profile are detected per `data-model.md` `ExistingInstallation.kind`, `.home`, `.cli`, `.appBundle` and `.profile`, including the app when `openclaw` is not on PATH.
  - The gateway fields are read correctly (`data-model.md` `ExistingInstallation.gateway`), and the default port 18789 is used when the port is absent.
  - The bands `[G, G+108]` and `[18799, 18799]` are reserved per `data-model.md` `ExistingInstallation.reservedPorts`.
  - Unparsable and oversized configs fail closed.
  - An audit hook records every opened path and asserts that no decoy secret file is opened (FR-028).
  - `managedBy` follows `data-model.md` `ExistingInstallation.managedBy` for engine markers and legacy manifests.
- [X] T005 Implement `scripts/lib/setup_existing.py`:
  - `observe(home=Path.home(), env=os.environ, platform=...)` returns `ExistingInstallation` records. Read `Info.plist` with `plistlib` and config fields with bounded, `O_NOFOLLOW` `guarded_read`.
  - Probe LaunchAgent names by file name only, plus `launchctl print gui/<uid>/<label>` for the fixed label set on macOS and `systemctl --user` unit names on Linux. The probes go behind an injectable runner for tests.
  - Provide `reserved_homes()` and `reserved_ports()` helpers.
  - Add a CLI mode `python3 scripts/lib/setup_existing.py --summary|--json`.
  - T004 passes.
- [X] T006 [P] Write `tests/test_setup_entrypoints.py::PythonSelect`. Under a stub PATH, `scripts/lib/python-select.sh` picks, in order:
  - `$NETCLAW_PYTHON`
  - `python3.13`…`python3.10`, then `python3` if it is ≥ 3.10
  - `/opt/homebrew/bin`, `/usr/local/bin`
  - `uv python find '>=3.10'`

  It rejects a 3.9 `python3`, prints the choice, and exits 2 with an install hint when none is found. It never installs anything.
- [X] T007 Implement `scripts/lib/python-select.sh` (Bash 3.2 compatible) and use it in `scripts/lib/plan-cli.sh` instead of bare `python3`. T006 passes.

COMMIT 2 (existing-installation observation, Python selection)

- [X] T008 [P] Write `tests/test_setup_plan.py::ReservedTests`:
  - A plan whose `runtimeHome` equals, is inside or contains an `ExistingInstallation.home` with `managedBy: none` is refused with `home_belongs_to_existing_installation`. `~/.openclaw` is reserved when an `openclaw-app` exists, even if the home is missing (`data-model.md` Claw Plan changes).
  - Any endpoint inside a reserved band is refused with `endpoint_reserved_by_existing_installation`.
  - Overlap between claws inside one plan is still accepted (XV).
  - `tests/fixtures/setup/plan-valid.json` is unchanged and still valid.
- [X] T009 Add the reserved-home and reserved-port rules to `PlanValidator` in `scripts/lib/setup_plan.py`. Observations are injected at validation time via `setup_existing.observe`, and the app is never executed. T008 passes.
- [X] T010 [P] Write `tests/test_setup_harness.py::IsolationTests`:
  - `child_environment` for OpenClaw always carries `OPENCLAW_STATE_DIR`, `OPENCLAW_CONFIG_PATH` and `OPENCLAW_PROFILE=netclaw-<claw id>` (research R1/R2).
  - `base_config` contains `logging.file=<home>/logs/openclaw.log` and `discovery.mdns.mode=off`.
  - An opt-in test, gated on `NETCLAW_TEST_PINNED_OPENCLAW=<prefix>`, runs the pinned `openclaw config validate` on that config.
- [X] T011 Set `OPENCLAW_PROFILE` in `scripts/lib/setup_secrets.py` `child_environment`, and add the log and mDNS keys in `scripts/lib/setup_harness.py` `base_config`. If the pinned validate in T010 rejects a key, omit that key and record the limit in `verification.md` (plan Risks). T010 passes.
  - Done 2026-12-28. The profile is `netclaw-<home basename>-<10 hex of sha256(home)>`, from `openclaw_profile(home)` in `setup_secrets.py`, not `netclaw-<claw id>`. `child_environment` receives only the home, and every caller (harness, `setup-service.py`, `setup-comms-launch.py`) must compute the same name; two plans can also reuse a claw id. Both config keys passed the pinned `config validate`; none was omitted.
- [X] T012 [P] Write `tests/test_setup_cli.py::PortAllocation`:
  - With no existing installation, the first gateway port is 18900, then steps of 110.
  - With the app on 18789, the allocator also skips 18789–18897 and 18799.
  - With an app on 19100, it skips 19100–19208.
  - Other endpoint offsets are unchanged but still checked against the bands.
- [X] T013 Replace the `18789+index*20` allocation in `scripts/lib/setup_cli.py:135` with a band-aware allocator, and extend `existing_notice` to list every `ExistingInstallation` as left unchanged. T012 passes.

COMMIT 3 (validator reservations, isolation, port allocation)

**Checkpoint**: an engine plan can no longer target the app's home or ports, and every OpenClaw call is isolated.

## Phase 3: User Story 1 - Install NetClaw with one command (P1) MVP

**Goal**: `netclaw setup` drafts, explains, reviews and applies with no other script (FR-001 to FR-008).
**Independent test**: quickstart Q1.

- [X] T014 [P] [US1] Write `tests/test_setup_drafts.py`:
  - Refs match `data-model.md` `Draft.ref`, and the hash matches `Draft.planHash`.
  - The `origin` and `reviewedRunId` fields are written.
  - The cap and pruning order follow `data-model.md` Draft (128, unreviewed oldest first).
  - Files and directories have 0600/0700 modes.
  - The 1 MiB limit holds, and a literal credential is refused before writing.
  - Loading a modified draft gives `stale_plan`.
- [X] T015 [US1] Implement `scripts/lib/setup_drafts.py` (save, load, list, prune, mark_reviewed) under `<state root>/drafts/`, using `guarded_write(expected=None)` and `contains_literal`. T014 passes.
- [X] T016 [P] [US1] Write `tests/test_setup_entrypoints.py::NetclawSetupCLI` using a fake TTY and `tests/fixtures/setup/frontend-engine.py`:
  - Each command in `contracts/netclaw-setup-cli.md` maps to the right engine operation, with exit codes from the `EXIT` map.
  - `review REF` refuses a stale draft.
  - Declining at review changes nothing outside `drafts/`.
  - With no TTY, `netclaw setup` without `--plan` refuses, and with `--plan` it validates and explains only.
- [X] T017 [US1] Implement `scripts/netclaw-setup.py`. It drives `setup_cli.DraftBuilder` for the draft questions, then offers save / explain / review-and-apply / quit. It implements `--plan`, `validate`, `explain`, `review`, `resume`, `status`, `verify`, `report`, `cleanup [--preview]` and `existing` by calling the `setup-engine.py` functions in-process, with the same `TerminalSession` review and secret prompts. T016 passes.
- [X] T018 [US1] Dispatch `setup` in `scripts/netclaw` before the `federation-control.py env` evaluation (line 50) as `exec "$(python-select)" scripts/netclaw-setup.py "$@"`, and update the header help lines.
- [X] T019 [US1] Change `scripts/install.sh`:
  - With no arguments, `exec scripts/netclaw setup` when `setup_existing.py --summary` reports no installation. Otherwise print the one-line notice and run the current menu (FR-005).
  - List the four plan flags in `usage()` as equivalents of `netclaw setup` (FR-008).
  - Add a test case for each branch in `tests/test_setup_entrypoints.py::InstallRouting`.
- [X] T020 [P] [US1] Add the notice to `scripts/setup.sh` (FR-007). Confirm `bash tests/installer/run-tests.sh` passes unchanged (FR-006).

COMMIT 4 (draft store, front door, entry-point routing)

- [X] T021 [US1] Run quickstart Q1 on a disposable macOS user and on WSL2 Ubuntu. Record the results, including failures, in `verification.md` (SC-001).
  - WSL2 Ubuntu passed for the no-key scope. Clean macOS was not run (Mac-NEO SSH stayed closed); the owner moved testing to the owner's Mac, covered by T027.

## Phase 4: User Story 2 - Mac that already has the OpenClaw app (P1)

**Goal**: NetClaw installs beside the app and never changes it (FR-020 to FR-028).
**Independent test**: quickstart Q2 on the owner's Mac.

- [X] T022 [P] [US2] Write `tests/test_setup_entrypoints.py::AppHomeRefusal`:
  - With the T002 app fixture, `install.sh --profile recommended`, `--components`, `--add`, the menu path and `setup.sh` all stop before any npm install, `openclaw onboard` or `.env` write when the target home is the app's home, or when the app exists and the target is `~/.openclaw`. Use stubbed `npm`/`openclaw` binaries that record calls; none may be called.
  - The message names `netclaw setup` (FR-024).
- [X] T023 [US2] Add the refusal to `scripts/lib/common.sh` (a `require_not_existing_app_home` helper called from `scripts/install.sh` before `netclaw_install_openclaw`/onboarding and from `scripts/setup.sh` before `require_standalone_setup_home` returns), using `setup_existing.py --json`. T022 passes.
  - Done as the first step of `require_standalone_setup_home`, which every legacy path (`--profile`, `--components`, `--add`, `--all`, the menu, `setup.sh`, the n2n component) already calls before npm, onboarding or `.env` writes. It uses `setup_existing.py --guard-home` (exit 3 on the app's home) rather than parsing `--json`, and fails closed if the check cannot run.
- [X] T024 [P] [US2] Write `tests/test_setup_entrypoints.py::InterpreterDiscovery`:
  - Node 24.16+ found only in `/opt/homebrew/bin` (stub) is reported with its path and offered at review.
  - The app's bundled Bun under `~/.openclaw/runtime` is never accepted as Node.
  - `/usr/bin/python3` 3.9 is never accepted as Python (FR-026).
  - Off-PATH tool directories reach `EffectRunner` only when the review lists them.
- [X] T025 [US2] Extend `scripts/lib/setup_observation.py` prerequisite observation, and `scripts/setup-engine.py`/`scripts/netclaw-setup.py` tool-directory collection, with off-PATH Node discovery: Homebrew, `/usr/local/bin`, and the default nvm, fnm, volta and mise locations. The review text shows each chosen interpreter path. T024 passes.
  - Done in `scripts/lib/setup_tools.py`. Terminal reviews list each tool and mark off-PATH ones; native (editor) reviews keep PATH-only directories because their review cannot show the list. Python is always the interpreter the launcher selected.
- [X] T026 [P] [US2] Write `tests/test_setup_cleanup.py::ExistingInstallationUntouched`:
  - With an app fixture beside an engine-owned home, cleanup preview and cleanup never list or touch a path under the app's home, its LaunchAgents or its sockets (FR-027).
  - Engine service labels never equal or prefix `ai.openclaw.` (FR-025).

COMMIT 5 (legacy refusals, interpreter discovery, cleanup isolation)

- [X] T027 [US2] Run quickstart Q2 on the owner's Mac, with the baseline kept private outside the repository. Record pass or fail and the summary (not the hashes) in `verification.md` (SC-002). Stop and report on any diff.
  - Passed: baseline diff empty after cleanup. Five follow-up findings are recorded in `verification.md`.

## Phase 5: User Story 3 - Integrations finish inside the wizard (P2)

**Goal**: catalog lifecycle steps run enable and diagnose inside the plan (FR-010 to FR-016).
**Independent test**: quickstart Q3.

- [ ] T028 [P] [US3] Write `tests/test_setup_catalog.py::LifecycleSchema`:
  - The `lifecycle` object in `contracts/catalog-lifecycle.md` is closed.
  - `tool` must be under `scripts/`.
  - Only the allowed placeholders are accepted, and `{setting:KEY}` must name the same component's non-secret setting.
  - `secretStdin` must name that component's secret setting.
  - `realUserSession` is allowed only for `proxmox` and `unifi`.
  - Wire this into `scripts/check-catalog-metadata.py`.
- [ ] T029 [US3] Add `lifecycle` to `config/components/schema.json` and validation to `scripts/check-catalog-metadata.py`. T028 passes.
- [ ] T030 [P] [US3] Write `tests/test_setup_lifecycle.py` with fixture tools under `tests/fixtures/setup/lifecycle/`:
  - Effect ids are `<claw>:lifecycle:<component>`, and the phase runs after `registration`.
  - The secret goes to stdin only. A probe tool asserts it is absent from argv and environ.
  - Exit codes map to verified, `configuration_required`, failed and unknown (timeout or kill), and unknown is never retried.
  - `adopts` files are recorded as owned artifacts with `before`, per `data-model.md` Lifecycle step.
  - An undeclared write fails with `undeclared_write`.
  - An unsupported harness gives `harness_unsupported` (FR-015a).
  - Native steps stay `configuration_required` until their observation passes.
  - stdout and stderr are bounded and redacted.
- [ ] T031 [US3] Add a stdin-capable `run(..., stdin_bytes=None)` to `scripts/lib/setup_process.py` (the default stays `/dev/null`).
- [ ] T032 [US3] Implement `scripts/lib/setup_lifecycle.py` (step resolution from the catalog, placeholder rendering, runner and artifact adoption). Add the `lifecycle` phase in `scripts/lib/setup_plan.py` (effect derivation after `registration`) and dispatch in `scripts/lib/setup_effects.py`. T030 passes.
- [ ] T033 [US3] Run lifecycle `diagnose` in tier 2 and `diagnose.live` in tier 3 in `scripts/lib/setup_verify.py`. Add per-integration configuration, enable and diagnose rows in `scripts/lib/setup_report.py` (FR-016). Extend `tests/test_setup_lifecycle.py` for both.

COMMIT 6 (lifecycle schema, runner, phase, verification and report)

- [ ] T034 [P] [US3] Write `tests/unit/test_netclaw_tool_home.py`:
  - Home resolution order is `--home`, `OPENCLAW_STATE_DIR`, `OPENCLAW_HOME`, then `~/.openclaw`, with `OPENCLAW_CONFIG_PATH`.
  - The `mcp.servers` and `mcpServers` layouts are read and written, and a config with both is refused.
  - Behavior matches `cisco_iq.runtime_home` and `_servers`.
- [ ] T035 [US3] Create `scripts/lib/netclaw_tool_home.py` by extracting the helpers from `scripts/cisco_iq.py`, switch `cisco_iq.py` and `netapi.py` to it, and keep `tests/cisco-iq/run-tests.sh` green. T034 passes.
- [ ] T036 [US3] Wave A, the JSON-ready tools:
  - Adopt the helper in `scripts/elastic_mcp.py` so it accepts `mcp.servers` and `OPENCLAW_STATE_DIR`.
  - Add `lifecycle` entries for `cisco-iq`, `netapi` and `elastic-agent-builder` in `config/components/catalog.json` per the `contracts/catalog-lifecycle.md` table.
  - Regenerate `scripts/lib/catalog.sh` and the effects hashes.
  - Keep the tool suites green.

COMMIT 7 (shared tool home, wave A)

- [ ] T037 [P] [US3] Wave B tests in `tests/unit/test_standalone_enable_credentials.py`:
  - `--non-interactive` modes for `scripts/checkpoint-enable.sh` (prune only, paths from `OPENCLAW_CONFIG_PATH`/`OPENCLAW_STATE_DIR`), `scripts/ipfabric-enable.sh` and `scripts/forward-enable.sh` (diagnose only), `scripts/twitter_install.sh` (credential check only) and `scripts/chrome-devtools-enable.sh` (detect only, JSON). None of them prompts, and EOF on stdin does not abort.
  - The existing interactive tests are unchanged.
  - `scripts/forward-mcp-check.py --env-file --json`.
  - The new `scripts/ipfabric_check.py`: urllib, no redirects, token never in argv, real exit codes.
- [ ] T038 [US3] Implement the T037 modes and `scripts/ipfabric_check.py`. Add `lifecycle` entries for `forward`, `ipfabric`, `checkpoint`, `twitter` and `chrome-devtools`. Make chrome-devtools registration go through the engine registration phase, and fix its `installer.mode`/`effects.json` mismatch. Add `TWITTER_CLIENT_ID` and `TWITTER_CLIENT_SECRET` (optional) to the catalog and `.env.example`. T037 passes.

COMMIT 8 (wave B)

- [ ] T039 [P] [US3] Wave C tests in `tests/navigator/`, `tests/holddown/`, `tests/proxmox/` and `tests/unifi/`:
  - Each tool's diagnose supports `--json` with its existing exit codes.
  - navigator and holddown accept `OPENCLAW_STATE_DIR`, and navigator writes `mcp.servers` when that layout exists.
  - proxmox and unifi `enable` under `realUserSession` writes the unit to the real user's systemd directory (stubbed `systemctl`).
  - Existing tests stay green.
- [ ] T040 [US3] Implement the T039 changes in `scripts/navigator_enable.py`, `scripts/holddown_enable.py`, `scripts/proxmox_enable.py`, `scripts/unifi_enable.py`, `scripts/qualys_netclaw.py` (helper home, `--json`) and `scripts/netscaler_mcp.py` (`--json` diagnose, `NETSCALER_MCP_TLS_DIR` under the home).
  - Add `lifecycle` entries with `nativeSteps` for `navigator`, `holddown`, `proxmox`, `unifi`, `qualys` and `netscaler`.
  - Add `NETSCALER_NSIP`, `NETSCALER_NITRO_USER` and `NETSCALER_NITRO_PASSWORD` to the catalog and `.env.example`.
  - Document that `twilio` stays on Comms Twilio.
  - T039 passes.
- [ ] T041 [US3] When the engine runs `component_install_*` (`plan-steps.sh` sets `NETCLAW_SETUP_ENGINE=1`), suppress each "run … later" message in `scripts/lib/install-steps.sh` for the 15 FR-013 components. Leave the legacy installer output unchanged. Add a test that greps an engine run's captured output for `later` (SC-003).

COMMIT 9 (wave C and message suppression)

- [ ] T042 [US3] Run quickstart Q3 and the secret scan (SC-003, SC-004). Record the results in `verification.md`.

## Phase 6: User Story 4 - Change a wizard-made installation later (P2)

**Goal**: `netclaw setup add` and `remove` amend engine-owned installations only (FR-017 to FR-019).
**Independent test**: quickstart Q4.

- [ ] T043 [P] [US4] Write `tests/test_setup_marker.py`:
  - A reader-inventory test greps `scripts/` for every `.netclaw-setup-owner.json` reader and asserts each one accepts `data-model.md` Ownership marker schema 1 and schema 2.
  - Schema 2 field rules (`installationId` copied, `runId` is the current entry of `runIds`) follow `data-model.md` Ownership marker.
- [ ] T044 [US4] Make all marker readers accept both schemas: `scripts/lib/setup_engine.py` `_targets`, `scripts/setup-service.py`, `scripts/lib/claw-setup-services.mjs`, `scripts/lib/setup_risk.py` `observe_services` and `scripts/lib/setup_cleanup.py` preview. No writer changes yet. T043 and the full `tests/setup-installer/run-tests.sh` pass.

COMMIT 10 (marker schema 2 readers)

- [ ] T045 [P] [US4] Write `tests/test_setup_amend.py`:
  - The previous run must be settled (`previous_run_not_settled` for unknown or paused).
  - Immutable fields are refused with `immutable_field_changed`.
  - The run record carries `revision`, `baseline` and `carried` per `data-model.md` Run record additions.
  - Carried effects are not re-run, and the review lists only added, changed and removed effects (FR-018).
  - Existing credentials are not asked for again.
  - Drift is listed, and `OVERWRITE <n>` is required, otherwise `drift_not_accepted` (FR-019).
  - The skills and identity phases pass the prior sha as `expected`.
  - The final effect rewrites the marker and `.setup/services.json` with an expected revision.
  - `installationId` is unchanged.
  - Removal deletes only the component's owned artifacts at their recorded revisions and regenerates the registration.
- [ ] T046 [US4] Add optional `revision` to `config/claw-plan.schema.json` (protocol stays 1.0, `config/setup-engine.json` unchanged). Implement `scripts/lib/setup_amend.py` and `Engine.amend` in `scripts/lib/setup_engine.py`. T045 passes.
- [ ] T047 [US4] Add `add` and `remove` to `scripts/netclaw-setup.py` (`--installation HOME`, catalog dependency expansion, new questions only). Refuse non-engine homes with `installation_not_engine_owned`, naming `install.sh`/`setup.sh` and the future adoption spec. Extend `tests/test_setup_entrypoints.py`.

COMMIT 11 (amend, add/remove)

- [ ] T048 [US4] Run quickstart Q4. Record the results in `verification.md`.

## Phase 7: User Story 5 - An OpenClaw agent helps plan the install (P3)

**Goal**: an opt-in, read-only setup MCP server and skill in any chosen OpenClaw (FR-030 to FR-034).
**Independent test**: quickstart Q5.

- [ ] T049 [P] [US5] Write `tests/netclaw-setup-mcp/test_server.py` covering every invariant in `contracts/setup-mcp-tools.md`:
  - The exact six-tool list.
  - Closed input schemas.
  - `host` and `source` replaced from native observation.
  - Literal credential refusal.
  - The forbidden-import check (`setup_engine`, `setup_effects`, `setup_transport`, `setup_process`, `setup_deploy`, `setup_secrets`).
  - No subprocess beyond the observation probes.
  - The 1 MiB limit, and the server staying up after an unknown tool.
  - `draft` returns `reviewCommand`.
- [ ] T050 [US5] Create `mcp-servers/netclaw-setup-mcp/` (`server.py` on FastMCP 4.1.2, `README.md` with tool inventory, transport, environment and installation per MCP Server Standards) and `config/setup-assistant-requirements.txt` with hashed pins. T049 passes.
- [ ] T051 [P] [US5] Write `tests/test_setup_assistant.py` with a stub target CLI that records calls:
  - Target selection comes from `setup_existing` only, and the app's CLI is `~/.openclaw/bin/openclaw`.
  - Registration refuses `remote_gateway`.
  - The review shows the exact `mcp set netclaw-setup <json>` and the skill path.
  - A backup of `openclaw.json` is taken before any call.
  - The registration record follows `data-model.md` Assistant registration record (`target`, `serverEntry`, `skillPath`, `skillSha256`, `configBackup`, `venv`, `state`).
  - `--remove` calls `mcp unset`, removes only the recorded skill directory by sha, and reports the backup comparison (SC-007).
  - No direct write to the target's files.
- [ ] T052 [US5] Implement `scripts/lib/setup_assistant.py` and the `assistant --openclaw [--home] [--remove]` command in `scripts/netclaw-setup.py`. This covers venv creation from the hashed requirements, terminal review, the CLI calls and the record. T051 passes.
- [ ] T053 [P] [US5] Create `installer/assistant-skills/netclaw-install/SKILL.openclaw.md`. It keeps every rule of `SKILL.md`, replaces editor review with "give the user `netclaw setup review <ref>`", and has no apply from chat and no secrets in chat (FR-034). Add a test in `tests/test_setup_assistant.py` that the stamped skill names only the six tools.

COMMIT 12 (setup MCP server, registration, skill variant)

- [ ] T054 [US5] Run quickstart Q5 against the owner's OpenClaw.app, with the owner present for the chat turns. Record the results in `verification.md` (SC-005, SC-007).

## Phase 8: Polish and cross-cutting

- [ ] T055 [P] Write `docs/SETUP-WIZARD.md`: terminal wizard, Mac with the OpenClaw app, add/remove, the setup assistant, and refusal codes from `contracts/netclaw-setup-cli.md`.
- [ ] T056 [P] Update `README.md` (install section leads with `scripts/netclaw setup`, the legacy commands kept), `docs/ASSISTANT-INSTALL.md` (OpenClaw path), `docs/GETTING-STARTED-VSCODE.md` (same engine), `TOOLS.md` (setup assistant note) and `.env.example` (confirm the T038/T040 variables) (FR-040).
- [ ] T057 Run the full regression from quickstart "Automated suites", including `python3 scripts/verify-catalog-coverage.py`, `python3 scripts/verify-spec-artifacts.py` and the extension `npm run check && npm test` (FR-041, SC-006). Record the results in `verification.md`.
- [ ] T058 Run the final redaction scan over all acceptance plans, journals, reports and logs (SC-004). Mark every task status in this file to match reality, and record GAIT session evidence in `verification.md`.
- [ ] T059 Draft `specs/315-netclaw-setup-wizard/blog-draft.md` for owner review (constitution XVII). Do not publish.

COMMIT 13 (docs, regression record, blog draft)

## Dependencies

- Phase 1 → Phase 2 → all stories.
- US1 (Phase 3) and US2 (Phase 4) are both P1 and ship together. US2's T022–T026 need T005 and T009 only, so they can run beside US1 after Phase 2. T027 (Q2) needs T017–T019.
- US3 (Phase 5) needs Phase 2 and T017 (to run Q3 through `netclaw setup`). T034–T041 are independent of US1 internals.
- US4 (Phase 6) needs T017 and benefits from US3 (the lifecycle effects are amended too). T043–T044 can start right after Phase 2.
- US5 (Phase 7) needs T005 and T015 (drafts) and T017 (`review`). It is independent of US3 and US4.
- Phase 8 needs every story that ships.

## Parallel examples

- After Phase 2: T014, T016, T022, T024, T026, T028, T034 and T043 are test-writing tasks on separate files.
- In US3: T036 (wave A) and T037 (wave B tests) touch different tools and can run in parallel. T039 waits for T035 because it uses the helper.
- In US5: T049, T051 and T053 can run in parallel. T050 and T052 follow their tests.

## Implementation strategy

1. **MVP = Phases 1–4.** One `netclaw setup` that is safe on a Mac with the app. This alone removes the overwrite hazard and replaces the three install paths for new installs.
2. Then US3, for integrations that finish in the plan, in waves A, B and C. Each wave is shippable on its own.
3. Then US4 (amend), then US5 (OpenClaw assistant).
4. Every commit leaves the legacy `install.sh`/`setup.sh` behavior and the VS Code extension working.
