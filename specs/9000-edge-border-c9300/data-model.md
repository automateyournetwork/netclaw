# Data Model: NetClaw Edge Border on a Catalyst 9300

Persistent state lives on the SSD-backed volume `/var/lib/netclaw`. No new database server; SQLite and files as elsewhere in NetClaw. Fields are conceptual; types are indicative.

## Edge Border
| Field | Notes |
|---|---|
| border_id | Stable identity (also the federation identity later) |
| version, image_digest | From the installed tarball |
| device_ref | The host switch (hostname, serial, IOS-XE version) |
| state | `installing` → `running` → `degraded` / `stopped` (see transitions) |
| resource_budget | cpu units, memory MB, storage GB as granted |
| mgmt_address | Container address in the management network |

States: `installing → running`; `running → degraded` (feed gap, model unreachable, resource pressure, IOx changed by someone else) `→ running`; `running → stopped → running`; any → `removed` (via the documented removal).

## Listening Feed
| Field | Notes |
|---|---|
| feed_id, kind | `syslog` / `snmp-trap` / `mib-poll` / `telemetry` |
| source | switch address or subscription path |
| status, last_received_at | `ok` / `stalled` / `shed` |
| gap_started_at, gap_seconds | Gap detection (FR-006) |
| shed_count, shed_floor | Overload shedding record (FR-008) |

## Device Event
`event_id`, `received_at`, `device_time`, `time_uncertain` (NTP off), `source_feed`, `severity`, `category`, `component` (interface/linecard), `message`, `dedup_hash`. Retention 24 h; oldest low-severity trimmed first when storage is tight.

## Operator Session
`session_id`, `device_user`, `auth_source` (`local`/`tacacs`/`radius`, as reported by the switch), `privilege` (0-15), `role` (`refused`/`read-only`/`approver`), `source_ip`, `issued_at`, `idle_expires_at`. Failed attempts are tracked per source for rate limiting (`attempts`, `blocked_until`). No password is ever stored.

## Change Proposal
| Field | Notes |
|---|---|
| proposal_id, operator | who proposed (session) |
| operation | `create` / `update` / `delete` and target path |
| diff | exact intended difference |
| protected | true for application-hosting, management path, AAA (FR-017) |
| state | `proposed → approved → locked → snapshotted → applied → verified` or `→ failed → rolled_back`; also `refused`, `expired` |
| approver | may equal operator (privilege 15, per clarification) |
| snapshot_id, verify_evidence | links below |

## Configuration Snapshot
`snapshot_id`, `taken_at`, `device_path` (on `usbflash1:`), `sha256`, `proposal_id`. Used for `configure replace` and for the install removal.

## Audit Record
Append-only: `ts`, `actor` (device user + session), `approver`, `action`, `target`, `outcome`, `proposal_id`, `border_id`. Written to the GAIT repo; never edited (constitution IV).

## Install Manifest
`manifest_id`, `created_at`, `owner` (`netclaw-edge`), `entries[]` each with `config_lines`, `purpose`, `removal_lines`, `applied_at`, `pre_state` (what was there before). The installer refuses to remove or alter anything outside its entries and refuses to override entries since changed by someone else (FR-025).

## Risk and Member (iN2N pattern, spec 056)
`risk_id`, `members[]` (`edge-pyats`: state `idle`/`running`/`stopped`, `last_job`, `ceilings`). Job: `job_id`, `kind` (`capture`/`compare`/`healthcheck`), `started_at`, `deadline`, `peak_memory_mb`, `result_ref`.

## Relationships
Border 1-* Listening Feed 1-* Device Event; Operator Session 1-* Change Proposal 1-1 Snapshot; Change Proposal 1-* Audit Record; Install Manifest 1-* entries; Risk 1-* Member 1-* Job (jobs supply Change Proposal verify evidence).
