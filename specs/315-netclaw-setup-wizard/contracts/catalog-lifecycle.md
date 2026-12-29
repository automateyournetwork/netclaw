# Contract: catalog `lifecycle` steps

Added to `config/components/catalog.json` components (and its schema `config/components/schema.json`). The object is closed: unknown keys are invalid. Plans cannot add, remove or edit steps; the engine derives them from the catalog only (FR-010).

```json
"lifecycle": {
  "harnesses": ["openclaw"],
  "enable": {
    "tool": "scripts/cisco_iq.py",
    "args": ["enable", "--home", "{home}", "--region", "{setting:CISCO_IQ_REGION}", "--json"],
    "secretStdin": null,
    "adopts": [".env", "openclaw.json"],
    "native": false,
    "refusalCodes": [2],
    "timeoutSeconds": 120
  },
  "diagnose": {
    "tool": "scripts/cisco_iq.py",
    "args": ["diagnose", "--home", "{home}", "--json"],
    "live": {"args": ["diagnose", "--home", "{home}", "--live", "--json"], "readOnly": true},
    "timeoutSeconds": 60
  },
  "disable": {"tool": "scripts/cisco_iq.py", "args": ["disable", "--home", "{home}"], "adopts": [".env", "openclaw.json"]},
  "rotate": {"tool": "scripts/cisco_iq.py", "args": ["rotate", "--home", "{home}", "--key-stdin"], "secretStdin": "CISCO_IQ_API_KEY", "adopts": [".env"]},
  "nativeSteps": []
}
```

## Placeholders

| Placeholder | Resolves to |
|---|---|
| `{home}` | The claw's `runtimeHome` |
| `{config}` | The claw's harness config path |
| `{envFile}` | `<home>/.env` (engine-owned) |
| `{setting:KEY}` | The plan value of the component's own setting `KEY`. Allowed only when `KEY` is classified `public` or `private`, never `secret`. A missing value makes the step `configuration_required` |

Any other placeholder, or a `{setting:}` naming another component's key, fails catalog validation in CI (`scripts/check-catalog-metadata.py`).

## Execution rules

- **Interpreter and environment.** `tool` must be a repository path under `scripts/`. `.py` tools run with the engine-selected Python; `.sh` tools run with `/bin/bash`. The environment is `child_environment` (R1), plus `OPENCLAW_PROFILE=netclaw-<claw id>`.
- **stdin.** `secretStdin` names at most one secret setting of the same component. Its value is written to stdin and stdin is closed. With no `secretStdin`, stdin is `/dev/null`.
- **Output.** stdout is parsed as JSON when the args contain `--json`, and otherwise kept as a bounded, redacted excerpt. stderr is captured, redacted and bounded. Neither may contain secret values; the redaction test runs every acceptance log.
- **Exit codes.** 0 gives `verified`. A code in `refusalCodes` gives `configuration_required`. A timeout or kill gives `unknown`. Anything else gives `failed`.
- **Adopted files.** After exit, each `adopts` file that changed is recorded as an owned artifact of the lifecycle effect, with `before` set to the previous owned sha. A changed file that the step does not declare is a `failed` effect with code `undeclared_write`.
- **Real-user session.** `realUserSession: true` is allowed only for `proxmox` and `unifi` on `wsl2`. It passes the real `HOME`, `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` so `systemctl --user` works, and is reviewed as a native effect.
- **Harness support.** A claw harness not in `harnesses` gives `configuration_required` with code `harness_unsupported`.
- **Native steps.** `nativeSteps` lists the user-performed steps: `{id, title, instructions, observe}`, where `observe` is the diagnose or a file check proving the step is done. Until the observation passes, the effect is `configuration_required` with the native step shown in the report.

## FR-013 assignments (target state)

| Component | enable | diagnose | native steps |
|---|---|---|---|
| cisco-iq | `cisco_iq.py enable` | `diagnose --json` (+live) | — |
| netapi | `netapi.py account` when `NETAPI_TOKEN` is set, else none | `diagnose --json` (+live) | — |
| elastic-agent-builder | `elastic_mcp.py enable --kibana-url {setting:…}` | `diagnose --json` (+live) | — |
| forward | — (credentials phase suffices) | `forward-mcp-check.py --env-file {envFile} --json` | — |
| ipfabric | — | new `ipfabric_check.py --env-file {envFile} --json` | — |
| checkpoint | `checkpoint-enable.sh --non-interactive --prune-only` | build-artifact check (`--json`) | — |
| twitter | — | `twitter_install.sh --non-interactive --check` | OAuth 2 browser flow (optional) |
| chrome-devtools | `chrome-devtools-enable.sh --non-interactive --detect --json` (engine registers the result) | same detect | install Chrome |
| navigator | `navigator_enable.py enable --home {home}` | `diagnose --json` | install NAVIGATOR and run `navigator-setup` |
| holddown | `holddown_enable.py enable --home {home}` | `diagnose --json` | install Holddown and create its policy |
| proxmox | `proxmox_enable.py enable` (`realUserSession`) | `diagnose --json` | linger; two-person `migrate-system` (sudo, operator) |
| unifi | `unifi_enable.py enable` (`realUserSession`) | `diagnose --json` | same as proxmox |
| qualys | — | `qualys_netclaw.py diagnose --home {home} --json` | `qualys-cli configure` in a login session |
| netscaler | `netscaler_mcp.py --env-file {envFile} tls-init` | `diagnose --json` | `netscaler-mcp.sh up` (Docker) |
| twilio | engine Comms Twilio (unchanged) | existing comms evidence | voice whitelist via the existing operator path |
