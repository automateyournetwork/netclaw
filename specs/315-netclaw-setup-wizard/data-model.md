# Data model: Spec 315

Sizes, file modes and locations follow the engine's existing conventions: 0700 directories, 0600 files, `guarded_read`/`guarded_write`, and canonical JSON via `setup_schema.canonical`.

## ExistingInstallation (new, observation only)

Produced by `scripts/lib/setup_existing.py`. It is never persisted with secret content and never written back to the installation it describes.

| Field | Type | Notes |
|---|---|---|
| `kind` | `openclaw-app` \| `openclaw-cli` \| `netclaw-legacy` \| `netclaw-engine` \| `hermes` \| `unknown-openclaw` | `netclaw-engine` means the home has `.netclaw-setup-owner.json` |
| `home` | absolute path | Resolved without following a final symlink |
| `cli` | absolute path or null | App: `~/.openclaw/bin/openclaw`. Never on PATH by assumption |
| `appBundle` | `{path, bundleId, version}` or null | From `Info.plist` via `plistlib` |
| `profile` | string or null | App wrapper default is `default` |
| `serviceLabels` | string[] | e.g. `ai.openclaw.gateway`, `application.ai.openclaw.mac.*`, `openclaw-gateway.service` |
| `gateway` | `{mode: local\|remote\|unknown, port: int\|null, remoteHost: string\|null}` | `port` is null only in remote mode. An absent port in local mode means 18789 |
| `reservedPorts` | `[{start, end, reason}]` | `[G, G+108]` and `[18799, 18799]` for OpenClaw. Empty for Hermes in this spec |
| `evidence` | string[] | Which probes matched. No values from config except the fields above |
| `managedBy` | `netclaw-engine` \| `none` | Only `netclaw-engine` installations can be amended |

Validation rules:

- A config file larger than 1 MiB, not a regular file, or unparsable gives `gateway.mode=unknown`, and the default band is reserved (fail closed).
- Any file path containing `token`, `secret`, `.env`, `auth` or a socket is never opened (FR-028). A unit test enumerates the opened paths.

## Claw Plan changes (schema 1, protocol 1.0 unchanged)

- New optional top-level property `revision`: `{previousRunId: run-<32hex>, previousPlanHash: <64hex>}`. Present only in plans produced by `netclaw setup add|remove`.
- No change to `claws[]` fields.
- Validator additions:
  - `runtimeHome` equal to, inside, or containing any `ExistingInstallation.home` whose `managedBy` is `none` → `home_belongs_to_existing_installation` (FR-022). The default `~/.openclaw` is reserved whenever an `openclaw-app` is present, even if the home is missing.
  - An endpoint inside any reserved band → `endpoint_reserved_by_existing_installation` (FR-023).
  - With `revision` present, immutable claw fields must equal those of the previous run's plan → `immutable_field_changed`.

## Lifecycle step (new catalog field)

Defined in [contracts/catalog-lifecycle.md](contracts/catalog-lifecycle.md). It derives effects with `phase: lifecycle` and the id `<claw>:lifecycle:<component>`. Effect state transitions are unchanged:

```
pending → running → verified | configuration_required | failed | unknown
```

`unknown` is terminal until observation, as today; it is never retried automatically.

The effect's artifacts are the files listed in the step's `adopts` that changed. Each is recorded `{path, sha256, before}` like any other owned write, so cleanup and amend see it.

## Run record (existing) — additions

- `revision`: copied from the plan. Null for a first install.
- `baseline`: the previous run's latest artifact map (path → artifact) for amend runs. Read-only, used for drift and cleanup.
- `carried`: ids of effects reused from the previous run without re-execution.

## Ownership marker `.netclaw-setup-owner.json`

| Schema | Fields |
|---|---|
| 1 (existing) | `{schema: 1, runId, installationId, planHash}` |
| 2 (new) | `{schema: 2, installationId, runId, planHash, runIds: [first, …, current]}` |

- `installationId` is the first run's `uuid5('netclaw:'+runId+':'+clawId)`, copied unchanged.
- Readers that check ownership compare `runId` with the current entry and accept either schema: `_targets`, `setup-service.py`, `claw-setup-services.mjs`, `observe_services` and the cleanup preview.
- Rewritten only by the final effect of an amend, with an expected revision.

## Draft (new)

Stored at `~/.local/state/netclaw/setup/drafts/<ref>.json`, with `<ref>.meta.json` beside it.

| Field | Notes |
|---|---|
| `ref` | `draft-<32 hex>`, random |
| `planHash` | `sha256(canonical(plan))` at save time |
| `origin` | `terminal` \| `assistant` \| `amend` |
| `createdAt` | UTC ISO-8601 |
| `reviewedRunId` | null until `netclaw setup review` applies it |

- At most 128 drafts; the oldest drafts with `reviewedRunId=null` are pruned first.
- Content is limited to 1 MiB and must pass `contains_literal` before saving.

## Assistant registration record (new)

Stored at `~/.local/state/netclaw/setup/assistant/<target-hash>.json`.

| Field | Notes |
|---|---|
| `target` | `ExistingInstallation` summary: kind, home, cli, version |
| `serverName` | Always `netclaw-setup` |
| `serverEntry` | The exact JSON passed to `mcp set` |
| `skillPath`, `skillSha256` | The installed skill directory and the hash of its `SKILL.md` |
| `configBackup` | `{path, sha256}` of the `openclaw.json` copy taken before registration |
| `venv` | Path and the requirements hash of the assistant venv |
| `state` | `registered` \| `removed` \| `unknown` |
