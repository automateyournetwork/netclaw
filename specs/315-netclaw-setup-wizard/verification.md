# Verification: spec 315

Acceptance evidence for [quickstart.md](quickstart.md). Private hashes, host names and logs stay outside the repository; this file records outcomes only.

## Environment

- Development host: macOS 27.3.1 (Apple silicon), OpenClaw.app 2026.12.21 installed, Hermes in `~/.hermes`, Homebrew Python 3.13 and Node 24.24.0 in `/opt/homebrew/bin`, `/usr/bin/python3` 3.9.6.
- The checkout lives on an external volume whose root is group-writable (`drwxrwxr-x`). The engine's `guarded_read` refuses that parent (`unsafe_parent`), so the engine suites run from a private worktree on the internal disk, synced from the working tree before each run.
- The contract runner (`scripts/run-contract-tests.py --suite setup-installer`) currently stops on a manifest mismatch that predates this spec (`tests/catalyst_edge` has no manifest entry). The suite is run directly with `bash tests/setup-installer/run-tests.sh` inside a venv that holds the suite's declared packages (`jsonschema==4.26.0`, `cryptography==46.0.5`, `pytest>=8,<9`).

## Baseline before any spec 315 change (`43264be5`)

`bash tests/setup-installer/run-tests.sh`: 283 tests, 3 failures, 12 errors, 32 skipped. These 15 fail on `main` as well:

| Test | Cause seen |
|---|---|
| `test_setup_catalog.CatalogTests.test_generator_and_metadata_checks` | effects/catalog generator drift on `main` |
| `test_setup_cli.CLITests.test_terminal_and_editor_share_real_manifests_registration_and_honest_readiness` | `component_effects_changed` |
| `test_setup_deploy.DeployTests.test_shell_audit_covers_every_component_and_rejects_drift` | `component_effects_changed` |
| `test_setup_border_health.BorderHealthTests.test_local_status_change_is_in_the_protected_hermes_source_allowlist` | `n2n-mcp` source hash missing from the protected allowlist |
| `test_setup_comms_zoom.ZoomDiscoveryTests.test_binding_is_dedicated_private_recoverable_and_preserves_both_owners` | `component_effects_changed` |
| `test_setup_recovery.RecoveryTests` (8 cases) | `component_effects_changed` |
| `test_setup_secrets.SecretTests.test_owned_retry_reprompts_only_missing_secret_and_preserves_generated_keys` | `component_effects_changed` |

Spec 315 changes are judged against this list: no new failure is acceptable, and none of these is claimed fixed unless the cause is shown.

## R2 coexistence proof (planning, 2026-12-27)

The pinned `openclaw@2026.7.1-2` ran beside OpenClaw.app with explicit `OPENCLAW_STATE_DIR`/`OPENCLAW_CONFIG_PATH`: both gateways listened at once (18789 app, 18909 pinned), and the app's config, CLI wrapper, LaunchAgents listing and `launchctl` entries were identical before and after. Details in [research.md R2](research.md).

## Loop record

| Task | Attempt/cap | Start | Change | Checks | Outcome |
|---|---|---|---|---|---|
| T001–T007 | 1/3 | 43264be5 | observation, Python selection | setup-installer suite: 301 tests, baseline 15 unchanged | committed 4ec02d75 |
| T008–T013 | 1/3 | 4ec02d75 | reserved homes/ports, isolation, port allocation | setup-installer suite: 314 tests, baseline 15 unchanged; pinned `config validate` opt-in test passes | committed a7577648 |
| T014–T015 | 1/3 | a7577648 | draft store; `setup-engine.py` `run()`/`apply_plan()` and `setup_cli.build_draft()` split out for in-process reuse | setup-installer suite: 321 tests, baseline 15 unchanged | committed ab28f442 |
| effects.json | 1/3 | main 6a52251d | 45 stale component function hashes refreshed after per-function audit; separate PR #574, cherry-picked here as 24471b9b | setup-installer: errors 12 → 0 | PR #574 open |
| T016–T020 | 1/3 | 24471b9b | `netclaw setup` command, `scripts/netclaw setup`, `install.sh` no-argument routing and plan-flag help, `setup.sh` notice | entry-point tests 16/16; legacy installer suite `tests/installer/run-tests.sh` exit 0 with Python 3.13 | committed fcb74a8f |
| T022–T026 | 1/3 | 7ddcccde | legacy app-home refusal, off-PATH tool discovery listed at review, cleanup isolation tests | entry points 23/23, cleanup 7/7; setup-installer suite 342 tests, failures=2 (both predate spec 315), errors=0 | committed |

## Isolation checks with the pinned CLI (T010/T011, 2026-12-28)

`openclaw@2026.7.1-2` was installed into a scratch npm prefix and run with a scratch `HOME`, `TMPDIR`, `OPENCLAW_STATE_DIR`, `OPENCLAW_CONFIG_PATH` and `OPENCLAW_PROFILE`, using the `logging` and `discovery` keys from `base_config`.

- `openclaw config validate` accepts `logging.file` and `discovery.mdns.mode=off` (modes `off`, `minimal`, `full`).
- A 40-second foreground `gateway run` on 18900 listened beside the app's 18789. It wrote its log to `<home>/logs/openclaw.log`, kept all state, identity and SQLite files under the claw home, and created no `~/.openclaw-<profile>`. `launchctl` still listed only the app.
- **Limit:** CLI commands that log before reading the config (for example `config validate`) still write to `/tmp/openclaw/` when that directory is usable. Otherwise they write to `$TMPDIR/openclaw-<uid>`. 2026.7.1-2 has no environment override. The engine's child environment sets a private `TMPDIR`, but `/tmp/openclaw` is preferred first. The opt-in test removes `/tmp/openclaw` if it created it.
- **Limit:** a gateway that an earlier engine run started without `OPENCLAW_PROFILE` keeps its old label until its owned service restarts. All engine callers now build the same profile.
- **Process note:** the R2 coexistence proof on 2026-12-27 left its gateway (port 18909) running after its prefix was deleted, and it logged heartbeat failures to `/tmp/openclaw` until it was found and stopped on 2026-12-28. The app was never affected. Proofs must check for listening ports and processes before reporting cleanup.

## Neighbouring suites

These tests import the changed modules and fail identically at `4ec02d75`, before the T008–T013 changes: `tests/test_testbed_setup.py` (the PTY draft returns `draft_not_saved` before the first question), `tests/convergence-read/test_members.py`, `tests/netconverter/test_installation.py` and two in `tests/genie-worlds/installation_test.py`. Their PTY, CLI and parity tests now also set `NETCLAW_SETUP_APP_ROOTS`, so a host's `/Applications/OpenClaw.app` no longer shows up in their fixture `HOME`.

## Blocker for Q1: stale `config/components/effects.json` on `main`

`EffectAudit.verify()` (`scripts/lib/setup_deploy.py`) compares `sourceSha256` with the whole of `scripts/lib/install-steps.sh` and each entry's hash with its install function. On `main`:

- `sourceSha256` matches `install-steps.sh` at `651a4869` (2026-12-24); one echo line changed in `787292f6`.
- 45 of 46 function hashes no longer match. At `c432ba65` (2.15.0) only one did. The 45 functions changed in the Dec 21 installer hardening (specs 288, 289, 291). Commit `23e0389e` refreshed only the unifi entry and recorded the other 45 as left stale.
- The catalog generator check also fails on `main` (`build-catalog.py --check`, `check-catalog-metadata.py`: `skill_inventory_mismatch`, `pyats:invalid_join`, `nvd-cve:skill_hash`).

Effect: every engine apply on `main` refuses with `component_effects_changed` before any effect, whatever components the plan selects. This is the cause of the 12 `component_effects_changed` baseline failures, and it blocks Q1 until the entries are re-audited against those diffs and refreshed. That re-audit is a separate change to `main`, not part of spec 315.

## Q1 — clean host

Not yet run.

## Q2 — Mac with the OpenClaw app

Not yet run.

## Q3–Q5

Out of the first release (phases 1–4).
