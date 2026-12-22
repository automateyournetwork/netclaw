# Data model: Proxmox VE integration (spec 286)

No database. State is a pin file, a few 0600 files, and `.env` values. Files live under `<runtime-home>/proxmox/` for read-only and lab (user unit); in two-person they live in `/etc/proxmoxmcp` and `/var/lib/proxmoxmcp`, owned by the `proxmoxmcp` system user, with a root-owned `/usr/local/bin/rust-proxmoxmcp` (research D4).

## External server pin (`config/external-binaries.json`, committed)

| Field | Rule |
|---|---|
| `schema` | `1` |
| `servers.<id>.repo` | `owner/name`, GitHub release host only |
| `version` | exact `MAJOR.MINOR.PATCH`; Proxmox `1.1.1` |
| `assetTemplate` | `rust-proxmoxmcp_{version}_amd64.tar.gz`; `.sha256` and `.cosign.bundle` are appended |
| `sha256` | 64 hex; **empty means "unreleased": install refuses** |
| `binaryMember` | path of the executable inside the tarball, `rust-proxmoxmcp_{version}_amd64/rust-proxmoxmcp` |
| `signature.issuer` | `https://token.actions.githubusercontent.com` |
| `signature.identityRegexp` | the mecmcp reusable-workflow regexp (research D1) |
| `platform` | `{os: linux, arch: x86_64}` |
| `minWriteVersion` | `1.1.0` (Proxmox only) |
| `tools.cosign` | `{minMajor: 3, fallbackVersion: 3.1.7, fallbackSha256: 51c91d…53afe}` shared by every entry |

State: `<runtime-home>/proxmox/bin/<version>/rust-proxmoxmcp`, symlink `bin/current`, and `bin/installed.json` `{id, version, sha256, verifiedAt, cosign: {path, version}}` written last. Transitions: absent, installed(v), installed(v) plus staged(v2) discarded on failure, removed (binary, symlink and unit gone; `clusters.json`, secrets, `tokens.json`, state and audit kept unless `--purge`).

## Integration configuration (`.env`, names only in `.env.example`)

| Variable | Default | Notes |
|---|---|---|
| `PROXMOX_CLUSTER_NAME` | `pve` | inventory name used in every tool call |
| `PROXMOX_ENDPOINT` | none | `https://host:8006`, required |
| `PROXMOX_TOKEN_ID` | none | `user@realm!tokenid`; never `root@pam` (configure refuses it) |
| `PROXMOX_TOKEN_SECRET` | none | private; rendered to `secrets/<cluster>.token` (0600). **Blanked by `migrate-system`; two-person refuses while it is set** |
| `PROXMOX_CA_PATH` | empty | PEM for a private CA; there is no skip-verify option |
| `PROXMOX_PROTECTED_TAGS` / `PROXMOX_PROTECTED_VMIDS` | `protected` / empty | written to the cluster entry; always includes `protected` |
| `PROXMOX_CLUSTERS_FILE` | empty | operator-managed multi-cluster file; overrides the single-cluster variables |
| `PROXMOX_WRITE_MODE` | `read-only` | `read-only`, `lab`, `two-person` (requires the system form) |
| `PROXMOX_AGENT_GUESTS` | empty (`*`) | guest selector for the agent token; optional, default every guest; narrowing also narrows guest-level reads (one selector per token) |
| `PROXMOX_ALLOW_DIRECT_COMMIT` | `false` | maps to `--allow-direct-commit` and to direct tools in the token |
| `PROXMOX_MCP_PORT` | `30031` | loopback port |
| `PROXMOX_MCP_TOKEN` | generated | agent bearer, private, written by configure |
| `PROXMOX_MCP_BIN` | empty | optional operator binary (version gate still applies) |

The approver token is **not** a variable. `configure` refuses to continue if `.env` contains a key named like `PROXMOX_APPROVER_*`.

## Rendered cluster entry (`clusters.json`, mode 0600)

`{"version":1,"devices":{"<name>":{"endpoint","token_id","token_secret_file","ca_pem_path"?,"protected_vmids":[…],"protected_tags":["protected",…]}}}`. No secret value in this file.

## Write mode (derived, never stored separately)

| `PROXMOX_WRITE_MODE` | direct flag | Unit flags | Agent token tools | Agent token actions |
|---|---|---|---|---|
| `read-only` | ignored | none | `*` (reads only; writes unreachable by wildcard) | `read` |
| `lab` | off | `--lab-mode` | `*` + change-set lifecycle | `read,low,destructive` on `PROXMOX_AGENT_GUESTS` (default `*`) |
| `lab` | on | `--lab-mode --allow-direct-commit` | above + direct tools | same |
| `two-person` (system unit only) | off/on | none / `--allow-direct-commit` | as `lab` (off/on) | same |

Change-set lifecycle tools in the agent token: `plan_proxmox_destroy`, `get_proxmox_change_set`, `apply_proxmox_change_set`, `plan_restore_new_vmid`, `apply_restore_new_vmid`, `plan_firewall_change`, `get_firewall_change_set`, `apply_firewall_change`, `plan_ha_rule_change`, `get_ha_rule_change_set`, `apply_ha_rule_change`. Direct tools (added only with the flag): `stop_vm, shutdown_vm, reset_vm, stop_container, restart_container, stop_task, update_container_resources, clone_vm, create_vm, create_container, resize_disk, create_backup, start_vm, start_container, create_snapshot, download_iso`. The first 12 are refused by rust-proxmoxmcp 1.1.0 without `--allow-direct-commit` (`gate_direct_commit`: the interrupting verbs, `stop_task`, `update_container_resources`, `clone_vm`, `create_vm`, `create_container`, `resize_disk`, `create_backup`); `start_vm`, `start_container`, `create_snapshot` and `download_iso` are not gated by the server and NetClaw keeps them behind the same switch (verified against the 1.1.0 source). Protection (the `protected` tag or protected VMIDs) refuses `stop_vm`, `shutdown_vm`, `reset_vm`, `stop_container`, `restart_container`, `stop_task`, `update_container_resources` and `create_backup` in `stop` or `suspend` mode (server `INTERRUPTING_TOOLS` and `backup_interrupts`); it allows `start_vm`, `start_container`, `create_snapshot`, `create_backup` (snapshot mode), `clone_vm`, `resize_disk` (grow only; a shrink is refused outright), `create_vm`, `create_container` and `download_iso`, because the server treats them as non-interrupting Low operations. Guest selectors cannot say "not protected", so `PROXMOX_AGENT_GUESTS` is the operator's lever. No `approve_*` tool is ever in the agent token. `--protectedtag` appears in no row.

## Token profiles (`tokens.json`, digests only)

| Name | `actor_type` | Where the secret lives | Scope |
|---|---|---|---|
| `netclaw-agent` | `agent` | `.env` `PROXMOX_MCP_TOKEN` | table above |
| operator-chosen approver | `human` | the operator's password manager; passed to the helper at run time | the matching `get_*` and `approve_*` tools for the kinds they approve, plus the tools for the operations approved, `actions read,low,destructive` |

## Change set (server-owned; NetClaw reads it)

States as the server reports them: `planned` (awaiting approval), `approved` (two-person approval, approver recorded) or `approved` with `approval_waiver=lab-mode` and `approver: null`, `applying`, `applied`, `failed`. Fields NetClaw records: `change_set_id`, `owner` (the agent token name), `cluster`, `vmid`, `actions`, stored preview text, plan digest, fingerprint at plan time. Stale-plan refusal at apply (guest fingerprint changed) is terminal for that change set: NetClaw re-observes and re-plans.

## GAIT record for a write (one turn per step, artifacts reference the evidence)

1. baseline: cluster, guest name, node, tags, status, config excerpt (credential-shaped text redacted), mode named to the operator;
2. plan: change set id, preview text, owner, CR number (two-person, production);
3. approval: waiver marker (lab) or approver name and time (two-person);
4. apply result and task id;
5. verification: expected vs observed state, pass or fail;
6. on failure: rollback plan id and outcome.
