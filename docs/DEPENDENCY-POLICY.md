# Dependency policy

How NetClaw schedules dependency updates, how fast it fixes advisories, and how an operator can pin
differently. Established by spec 211 (security assessment NCA-2026-11-16, finding F-001).

## Remediation SLAs

The clock starts when an advisory is published for a version NetClaw ships or installs. Severity is
the advisory's highest CVSS rating, as reported by `osv-scanner`.

| Severity | Fix shipped within | Notes |
|----------|--------------------|-------|
| Critical (9.0+) | 7 days | Use a security override (below) if the upstream pin cannot move in time. |
| High (7.0–8.9) | 30 days | |
| Medium (4.0–6.9) | 90 days | |
| Low (< 4.0) | next release | |

An advisory that cannot be fixed (no patched release, or an upstream cap that blocks it) is recorded
with its reason, reachability and owner in the spec ledger (for example
`specs/211-security-audit/triage/G-dependencies.md`). Re-check it at every scheduled run.

## Schedule

- **Dependabot** (`.github/dependabot.yml`) runs weekly on Mondays for pip (`mcp-servers/*`,
  `src/netclaw_tokens`), npm (HUD, VS Code extension, twilio-env-mcp, genie-worlds), pub (mobile app)
  and GitHub Actions. Minor and patch updates are grouped into one PR per ecosystem. Major (breaking)
  version updates are not opened by the bot; schedule them as planned work. At most 3 bot PRs per
  ecosystem are open at once. Security updates are never grouped, so each fix can meet its SLA by itself.
- **OSV scan** (`.github/workflows/osv-scan.yml`) runs weekly after Dependabot and on demand. It
  reports, but never blocks. It also scans the exact-pin files that osv-scanner skips by name:
  installer constraints, the Hermes companion constraints and overrides, and the hash-locked channel
  locks. Results are in the job summary and a 90-day artifact.
- Exact-pin runtimes stay under human review: the Hermes companion, the hash-locked channel SDKs,
  the integrity-pinned installer helpers and the FastMCP runtime (spec 141). The weekly OSV scan
  shows their advisories. Fix them with the regeneration steps below, or with an override.

### Deliberate caps (ignored by Dependabot)

| Package | Held below | Why |
|---------|------------|-----|
| oauthlib | 4 | tweepy 4.17.0 declares `oauthlib<4`. The advisories cover server-side code that tweepy's OAuth1 client never runs. |
| PyNaCl | 1.6 | discord.py[voice] 2.7.1 declares `PyNaCl<1.6`. The advisory affects voice only. |
| paramiko | 5 | netmiko 4.7.0 declares `paramiko<5`. The advisory has no fixed release. |

Remove a cap as soon as its upstream lifts it.

## Security-floor overrides

Some upstream runtimes exact-pin vulnerable versions. Upstream Hermes v0.21.6, for example, pins
certifi 2026.5.20, PyJWT 2.13.0, Pillow 12.3.0, mcp 2.0.0 and httpx2 2.7.0. A constraint cannot raise
an exact pin. Instead, `config/security-overrides.txt` lists the **lowest version with no known
advisory** for each such package. The Hermes companion installer passes it to
`uv pip install --override` and drops the same names from `config/hermes-hud-agent-constraints.txt`.
The overridden versions replace the upstream pins everywhere in the dependency graph.

`uv pip check` will then report that `hermes-agent` (and `browser-harness`) "requires" the old
versions. That message is expected: it is the upstream pin being overridden. Every override was
qualified by installing the companion, importing its entry points and running
`tests/hermes-hud/run_real_fixture.py`. Evidence is in
`specs/211-security-audit/evidence/G-overrides-and-schedule.txt`.

The hash-locked Hermes channel locks (`installer/native-comms/hermes/*.txt`) already contain the
patched versions. They are compiled against the updated constraints file. Their integrities live in
`config/components/comms.json`.

### Changing an override (maintainers)

1. Pick the lowest version with no advisory: `osv-scanner scan source --no-resolve -L requirements.txt:<file>`.
2. Edit `config/security-overrides.txt` and the same line in `config/hermes-hud-agent-constraints.txt`.
3. Regenerate each affected channel lock with the `uv pip compile` command recorded in its header. A lock
   without a header uses the same command plus `--no-header`. Then refresh its `sha256-` integrity in
   `config/components/comms.json` and run `python3 scripts/dev/check-comms-catalog.py`.
4. Re-qualify: `python3 tests/hermes-hud/run_real_fixture.py` and
   `pytest tests/unit/test_211_security_overrides.py`.
5. If an override breaks the runtime, remove only that line, record why, and keep the rest.

## Operator overrides

Both knobs are read when the Hermes companion is installed or repaired, by
`scripts/install-hermes-hud-agent.py`, `./scripts/install.sh` and the setup engine.

| Knob | Effect |
|------|--------|
| `NETCLAW_DEP_OVERRIDES=/path/to/file` | Adds or replaces entries by package name. A line `!name` removes that entry, so the upstream pin applies again. |
| `NETCLAW_SECURITY_OVERRIDES=off` | Skips `config/security-overrides.txt` entirely. Upstream pins with known advisories are installed. A loud warning is printed. Also accepts `0`, `false`, `no` and `disabled`. |

The direct installer also accepts `--dep-overrides PATH` and `--no-security-overrides`.

Example operator file:

```text
# Site mirror carries a newer certifi; we also hold Pillow for an internal test.
certifi==2026.11.20
!pillow
```

```bash
NETCLAW_DEP_OVERRIDES=~/netclaw-pins.txt python3 scripts/install-hermes-hud-agent.py --home ~/.hermes
```

Limits:

- Operator overrides apply to the companion core install. The hash-locked channel SDK installs use
  `--require-hashes`, so they install exactly what their lock lists. To pin a channel dependency
  differently, regenerate that lock.
- An operator file that removes a floor, and `NETCLAW_SECURITY_OVERRIDES=off`, reinstate known
  advisories. Record why, and revert when the reason expires.
