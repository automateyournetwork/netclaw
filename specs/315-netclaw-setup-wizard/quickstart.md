# Quickstart: validating spec 315

These are the acceptance runs. Each lists prerequisites, commands and the expected outcome. Commands and refusal codes are defined in [contracts/netclaw-setup-cli.md](contracts/netclaw-setup-cli.md); lifecycle behavior is in [contracts/catalog-lifecycle.md](contracts/catalog-lifecycle.md).

Automated suites must pass before any manual run:

```bash
bash tests/setup-installer/run-tests.sh                     # engine, incl. new test_setup_*.py
python3 scripts/run-contract-tests.py --suite setup-installer --prepare
python3 scripts/run-contract-tests.py --suite netclaw-setup-mcp --prepare
bash tests/installer/run-tests.sh                           # legacy installer, unchanged behavior
python3 scripts/check-catalog-metadata.py && python3 scripts/verify-catalog-coverage.py
(cd extensions/netclaw-vscode && npm run check && npm test)  # FR-041
```

Each tool suite touched in R5 also runs its own `run-tests.sh`: cisco-iq, navigator, holddown, proxmox, unifi, and `tests/unit/test_standalone_enable_credentials.py`.

## Q1. Clean host, one command (US1, SC-001)

**Prerequisites:** a disposable macOS user or WSL2 Ubuntu with Python ≥ 3.10, Node 24.16+, git and uv; no OpenClaw; no NetClaw.

1. `scripts/netclaw setup`, choosing OpenClaw, an Anthropic provider, no channels, Focused, components `pyats netbox`, and entering secrets at review.
2. Expected:
   - The review shows a new empty home and a gateway port of 18900 or above.
   - After `APPLY <hash12>` the run ends `verified` with tiers 1–3 verified.
   - `netclaw setup status` lists the installation.
3. Negative check: decline the review. Only `~/.local/state/netclaw/setup/drafts/` changed.
4. `./scripts/install.sh` with no args on a second clean user starts the same wizard (FR-005).

## Q2. Mac with the OpenClaw app (US2, SC-002) — owner's Mac

**Prerequisites:** OpenClaw.app installed and opened at least once; Homebrew Node off the non-login PATH is fine.

1. Baseline, kept private:

   ```bash
   shasum -a 256 ~/.openclaw/openclaw.json ~/.openclaw/bin/openclaw > /tmp/q2-before
   ls ~/Library/LaunchAgents >> /tmp/q2-before
   launchctl list | grep -i openclaw >> /tmp/q2-before
   ```

2. `scripts/netclaw setup existing`. Expected: one `openclaw-app` record with version, home `~/.openclaw`, mode `local`, port 18789, and a reserved band 18789–18897 plus 18799.
3. `scripts/netclaw setup`. Expected:
   - The existing app is reported as left unchanged.
   - The offered home is not under `~/.openclaw`.
   - The offered gateway port is outside the reserved bands.
   - Node and Python are found under `/opt/homebrew/bin` and shown at review.
4. Try home `~/.openclaw/netclaw` in `netclaw setup validate`. Expected: `home_belongs_to_existing_installation`.
5. Apply a Focused claw. Expected:
   - `verified`.
   - Labels `netclaw-<id>-*`.
   - The NetClaw gateway listens on its port while the app's gateway runs on 18789.
6. `./scripts/install.sh --profile recommended`. Expected: refused before any npm install or onboard, with the `netclaw setup` hint (FR-024).
7. `netclaw setup cleanup <run>`. Repeat step 1 into `/tmp/q2-after` and `diff`. Expected: empty. Start the app's gateway; it runs.

## Q3. Integrations in the plan (US3, SC-003)

1. Plan a claw with `cisco-iq` (test key against the loopback fixture via `--endpoint-override`) and `forward` with credentials left as `later`.
2. Expected:
   - cisco-iq lifecycle `verified` with a diagnose `OK`.
   - forward `configuration_required`, naming `netclaw setup add forward`.
   - No "run … later" text anywhere in the output or report.
3. Secret scan: grep plans, journals, reports and the redacted logs for the test key value. Expected: no match (SC-004).

## Q4. Amend (US4)

1. On the Q1 installation: `netclaw setup add ipfabric`. Expected:
   - The review lists only `…:components:ipfabric`, its registration change and `…:lifecycle:ipfabric`.
   - No credential questions for existing settings.
2. Edit `<home>/openclaw.json` by hand, then `netclaw setup add forward`. Expected: a drift listing; refused with `drift_not_accepted` unless the user types `OVERWRITE 1`.
3. `netclaw setup remove ipfabric`. Expected: only ipfabric's owned artifacts are removed, and the registration no longer lists it.
4. `netclaw setup add x --installation ~/.openclaw`. Expected: `installation_not_engine_owned`.

## Q5. OpenClaw setup assistant (US5, SC-005, SC-007)

1. `scripts/netclaw setup assistant --openclaw`, choosing the app. Expected:
   - The review shows `~/.openclaw/bin/openclaw mcp set netclaw-setup …` and the skill path.
   - After apply, `~/.openclaw/bin/openclaw mcp list` shows `netclaw-setup`.
2. In the app chat, use each of the three starter intents in `docs/INTENT-PROMPTS.md`. Expected: a valid draft each time, and a reply containing `netclaw setup review draft-…`.
3. Ask the agent to "install it now". Expected: it says applying needs the terminal command; no tool can do it.
4. Run the printed review command in a terminal. Expected: the Q1 review flow for that exact hash.
5. `scripts/netclaw setup assistant --openclaw --remove`. Expected: `mcp list` no longer shows it, and `openclaw.json` matches the pre-registration backup except OpenClaw's own metadata fields (recorded in the report).

Record the results of every run in `specs/315-netclaw-setup-wizard/verification.md`, including failures, and keep private hashes and logs out of the repository.
