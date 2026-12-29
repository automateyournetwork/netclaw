# scripts/

The top level holds what installs and runs NetClaw: `netclaw`, `netclaw-setup.py`, `setup-engine.py`, `install.sh`, `setup.sh`, the `*-enable.sh` component scripts, and the helpers that running claws, the HUD and the skills call. Shared libraries live in `lib/`.

Everything else is grouped by purpose:

| Folder | What it holds |
|---|---|
| `migrations/` | One-time upgrades of an existing installation (`migrate-*.py`). Each has an operator guide under `docs/`. The legacy installer still runs `migrate-pyats-http.py`. |
| `enterprise/` | Enterprise and JEV adoption, compatibility checks, Foundry services, Border hardening and named-audit tools. |
| `ha-cloud/` | HA Border cloud campaigns: R09 GCP, R10 Azure/GCP, R20a multi-cloud, and their estimators and DNS helpers. The Azure installer menu calls `ha-r10-*`. |
| `pal/` | The Tavus PAL avatar build and agent preparation. |
| `genie-worlds/`, `jev-audit/`, `lab_stages/`, `patches/`, `systemd/`, `workspace-runtime/` | Feature-specific helpers, unchanged. |

Scripts in a subfolder find the repository root two levels up (`parents[2]`, or `$(dirname "$0")/../..`). Historical specs and release notes keep the paths that were current when they were written.
