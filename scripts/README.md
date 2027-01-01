# scripts/

The top level holds what installs and runs NetClaw: `netclaw`, `netclaw-setup.py`, `setup-engine.py`, `install.sh`, `setup.sh`, the MCP launchers and servers, and the helpers that running claws, the HUD and the skills call. Shared libraries live in `lib/`.

Everything else is grouped by purpose:

| Folder | What it holds |
|---|---|
| `migrations/` | One-time upgrades of an existing installation (`migrate-*.py`). Each has an operator guide under `docs/`. The legacy installer still runs `migrate-pyats-http.py`. |
| `enterprise/` | Enterprise and JEV adoption, compatibility checks, Foundry services, Border hardening and named-audit tools. |
| `ha-cloud/` | HA Border cloud campaigns: R09 GCP, R10 Azure/GCP, R20a multi-cloud, and their estimators and DNS helpers, plus `ha-cluster.py`, the operator command for an HA Border cluster. The Azure installer menu calls `ha-r10-*`. |
| `pal/` | The Tavus PAL avatar build and agent preparation. |
| `integrations/` | The commands an administrator runs to enable, configure, approve or disable one integration: the `*-enable.sh` scripts with their Python helpers, the Proxmox and UniFi approval tools, the DefenseClaw enable, disable and Slack guard scripts, `qualys-admin.sh` and the Twilio and Twitter installers. |
| `catalyst-edge/` | Catalyst 9300 Edge lab and maintainer tools: the feature and routing labs with their `lab_stages/`, FRR, the owner-only reload test, app signing, the NetBox seed, the CatClaw kit builder, the reference-config generator and the off-box RISK member. |
| `sonic-edge/` | Guided install, status and uninstall for the SONiC EdgeCore edge container (`install.sh`). |
| `dev/` | Repository checks, CI gates, contract and isolation suites, release preparation, MCP scanners and probes. Nothing an installation runs. |
| `genie-worlds/`, `jev-audit/`, `patches/`, `systemd/`, `workspace-runtime/` | Feature-specific helpers. |

The installer loads `mcp-probe.py` by name from `installer-readiness.py`. Keep both in the top-level directory. Other runtime dependencies include `verify-catalog-coverage.py` (`install-mcp-config.py` and the VS Code extension), `build-hud-reference.py` (`upgrade-hud.sh`), `claw-control.mjs` (the VS Code extension) and `install-pyats-genie.py` (`Install-NetClaw-pyATS.ps1`).

Four wrappers in `integrations/` hand off to a server that stays at the top level, because installed MCP configs point at it: `cisco-iq-enable.sh` (`cisco_iq.py`), `elastic-enable.sh` (`elastic_mcp.py`), `netapi-enable.sh` (`netapi.py`) and `qualys-admin.sh` (`qualys_netclaw.py`). The services that the Proxmox and UniFi enablers write start the downloaded server binary, so no installed unit names an `integrations/` path.

The Edge commands that users run stay at the top level: `catclaw-install.sh`, `catalyst_edge.py`, `catalyst_edge_rebuild.py` and `edge_egress_proxy.py`. The published CatClaw page, the CatClaw installer and the Edge app already running on switches print these paths. The tools in `catalyst-edge/` import `catalyst_edge` from `scripts/`. `edge-enrollments.py` and `edge-heartbeat.py` belong to NetClaw Mobile, not the Catalyst Edge.

Historical specs and release notes keep the paths that were current when they were written.

## Adding a script

### 1. Choose where it goes

Ask who runs it.

| Who runs it | Where it goes |
|---|---|
| The installer, `netclaw setup`, a component enable step, or a running claw, the HUD or a skill | Top level |
| Code imported or sourced by other scripts, never run directly | `lib/` |
| An operator, once, to upgrade an existing installation | `migrations/` |
| An operator, for an enterprise, JEV or Foundry deployment | `enterprise/` |
| A cloud or HA campaign: deploy, push, teardown, cost or DNS | `ha-cloud/` |
| CI, a maintainer or a release: repository checks, test runners, scanners, probes | `dev/` |
| None of these, but it belongs with an existing feature folder | That folder |
| A new feature with three or more scripts of its own | A new folder named for the feature, lower case with hyphens, added to the table above |

Do not add a new top-level script for one feature, a lab, a campaign or a one-off check. If you are unsure, use a folder: a script is easy to promote later, but every top-level file stays in everyone's way.

### 2. Name it

- A command someone runs gets a hyphenated name that starts with what it acts on: `ha-r10-push.sh`, `migrate-zoom-auth.py`.
- A Python file other scripts import gets an underscored name (`catalyst_edge.py`, `lib/setup_plan.py`), so `import` works.
- Name a migration `migrate-<what-it-changes>.py`. Write its operator guide in `docs/` in the same change.

### 3. Find the repository root from the script's own location

Never use the current directory.

| Location | Python | Bash | Node |
|---|---|---|---|
| Top level | `Path(__file__).resolve().parents[1]` | `"$(cd "$(dirname "$0")/.." && pwd)"` | `path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')` |
| One folder down | `parents[2]` | `"$(dirname "$0")/../.."` | `'..', '..'` |

Relative imports count too. A Node `import … from '../extensions/…'` or a Python import of a module that sits in `scripts/` itself is resolved from the script's own folder, so it breaks when the script moves.

Use the root to reach everything outside the script's own folder, for example `ROOT / 'scripts/lib/…'`, `ROOT / 'mcp-servers/…'` or `"$here/labs/…"`. `Path(__file__).with_name(…)` is only for files in the same folder.

### 4. Reference it by its full path

Write the path from the repository root, as in `scripts/migrations/migrate-zoom-auth.py`, in code, tests and docs. Then a search for the full path finds every caller, and a future move can be rewritten mechanically.

### 5. Test it

Put the tests under `tests/`, in the folder for the feature. Load the script through its full path. Before merging, run it once through its real entry point, not only through the tests.

## Moving or renaming a script

1. Run `git mv` on the file. Fix the root lookup from step 3 if the folder depth changed.
2. Rewrite every `scripts/<old path>` reference outside `specs/`, `docs/releases/` and `CHANGELOG.md`. Then search for the bare file name, which catches tests that build the path from parts.
   - Tests that build a fake repository and copy the script into `$FAKE/scripts/` must copy it into the same subfolder there. Otherwise its root lookup points outside the fake repository.
   - Search for the name without its extension as well. `installer-readiness.py` loads `load('mcp-probe')`, which a search for `mcp-probe.py` misses.
   - Tests that put `scripts/` on `sys.path` and `import` the module by name need the new folder on `sys.path` too.
   - CI workflow `paths:` filters with a glob such as `scripts/*mcp*` do not match a subfolder. Add a `scripts/<folder>/…` line next to each one, or the workflow stops running when the moved script changes.
3. If the script is called from `lib/install-steps.sh`, updating that call changes `sourceSha256` in `config/components/effects.json`. Because `sourceSha256` hashes the whole file, any edit there changes it. If the call is inside a `component_install_*` function, that component's `sha256` changes too. If these are not refreshed, the setup engine refuses every apply with `component_effects_changed`. Check that the path is the only change, then refresh only those hash lines.
4. Run the affected tests on `main` and on your branch, and compare the results. Run shell suites through their own `run-tests.sh` too, not only the Python tests. Also run `bash tests/setup-installer/run-tests.sh` from a checkout under your home folder. The setup engine refuses a checkout below a group-writable folder (`unsafe_parent`), which turns most of that suite into errors.
5. Run each moved command's `--help`, if it has one, so its startup paths load.

Do not leave forwarding copies at old paths.

`docs/reference/` is generated by `python3 scripts/build-hud-reference.py`, which picks up scripts in any folder under `scripts/`.
