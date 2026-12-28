# Contract: `netclaw setup` command line

All operations call the existing engine (`scripts/setup-engine.py`, setup protocol 1.0, unchanged). Output is human text on a terminal. `--json` prints engine protocol events instead. Exit codes reuse `setup-engine.py`'s `EXIT` map:

| Code | Meaning |
|---|---|
| 0 | ok |
| 2 | invalid |
| 3 | review refused |
| 4 | paused |
| 5 | failed |
| 6 | unknown |
| 7 | conflict |
| 8 | configuration_required or unverified |

The launcher selects Python ≥ 3.10 (research R9) before anything else. Without one it exits 2 and prints where to get it.

| Command | Effect | Needs a terminal? |
|---|---|---|
| `netclaw setup` | Observe host, source and existing installations, then ask the draft questions. Ends by offering: save draft / explain / review and apply / quit | yes |
| `netclaw setup --plan FILE` | Validate, explain, then review and apply that plan | yes (review) |
| `netclaw setup validate FILE\|REF` | Plan validation report | no |
| `netclaw setup explain FILE\|REF` | Effects, reasons, ports, homes, existing installations left unchanged | no |
| `netclaw setup review REF` | Load a draft, refuse `stale_plan` if its hash changed, then terminal review (`APPLY <hash12>`) and apply | yes |
| `netclaw setup resume RUN` | Engine resume, unchanged | yes |
| `netclaw setup status [RUN]` | Run status. Without RUN, lists engine-owned installations on this host | no |
| `netclaw setup verify RUN` | Engine verify, including lifecycle diagnose | optional tiers only |
| `netclaw setup report RUN` | Redacted report | no |
| `netclaw setup cleanup RUN [--preview]` | Engine cleanup-preview, then reviewed cleanup of that run's owned artifacts (unchanged engine rules) | yes, unless `--preview` |
| `netclaw setup add [--installation HOME] ID…` | Amend: add components (plus catalog dependencies). Asks only new questions, then shows a diff review | yes |
| `netclaw setup remove [--installation HOME] ID…` | Amend: remove components and their owned artifacts | yes |
| `netclaw setup assistant --openclaw [--home PATH] [--remove]` | Register or remove the setup MCP server and skill in a chosen OpenClaw | yes |
| `netclaw setup existing [--json]` | Print `ExistingInstallation` records (read-only) | no |

## Refusals (stable codes)

| Code | When |
|---|---|
| `home_belongs_to_existing_installation` | Plan home overlaps an installation the engine does not own |
| `endpoint_reserved_by_existing_installation` | A port is inside a reserved band |
| `installation_not_engine_owned` | `add`/`remove` targets a home without an engine marker. The message names the legacy tools |
| `previous_run_not_settled` | Amend while the previous run is `unknown` or `paused` |
| `immutable_field_changed` | Amend changes an immutable claw field |
| `drift_not_accepted` | Owned files changed outside the wizard and the user did not type `OVERWRITE <n>` |
| `stale_plan` | Draft changed after its ref was issued |
| `remote_gateway` | `assistant` targets an OpenClaw whose `gateway.mode` is remote |
| `python_unsupported` / `node_unsupported` | Interpreter missing or outside its range. The message includes any found off-PATH candidate |

## Legacy entry points

| Command | Behavior after this spec |
|---|---|
| `./scripts/install.sh` (no args) | No existing installation → `exec netclaw setup`. Otherwise: notice, then the current menu |
| `./scripts/install.sh --profile/--components/--add/--all/--list/--preflight` | Unchanged, plus the FR-024 refusal for an OpenClaw app home |
| `./scripts/install.sh --emit-plan/--validate-plan/--explain-plan/--plan FILE` | Unchanged, and listed in `--help` |
| `./scripts/setup.sh` | Unchanged for existing homes. Notice. FR-024 refusal for an app home |
