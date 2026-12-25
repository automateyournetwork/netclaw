# Verification: UniFi Network integration (spec 305)

All commands and results below were recorded by actually running them. Private addresses, hostnames and secrets
are left out.

## Pin (T004)

| Version | sha256 | Release |
|---|---|---|
| 0.9.1 (pinned) | `e11f24ade0464a1520a728281f1520b8d2bd09268ee9e398a97e6911ea4834dd` | https://github.com/mechubsec/rustunifimcp/releases/tag/v0.9.1 |

Checked by hand on 2026-12-24 before it was committed:
- `sha256sum -c rustunifimcp_0.9.1_amd64.tar.gz.sha256`: OK.
- `cosign verify-blob --bundle rustunifimcp_0.9.1_amd64.tar.gz.cosign.bundle --certificate-oidc-issuer https://token.actions.githubusercontent.com --certificate-identity-regexp '^https://github\.com/mechubsec/mecmcp/\.github/workflows/reusable-sign-release-tarball\.yml@[0-9a-f]{40}$' --certificate-github-workflow-repository mechubsec/rustunifimcp --certificate-github-workflow-ref refs/tags/v0.9.1 rustunifimcp_0.9.1_amd64.tar.gz`: Verified OK. The two `--certificate-github-workflow-*` flags are the stricter check proposed as a follow-up to spec 286's helper; the helper itself does not pass them yet.
- The extracted `rustunifimcp` hashes to `288004b38eb4c0f6aedae2e7b5d7d1b3e62847a55e2c8186d40a159ff1a401cc`, equal to `binary_sha256` in `BUILD-INFO`.

## Live read-only (T020)

Run on 2026-12-24 on the disposable NetClaw test VM (Ubuntu 26.04, Hermes runtime), upgraded 2.13.0 to 2.19.0 and
switched to this branch. Controller: a freshly installed UniFi OS Server 5.1.42 whose Network app reported 10.6.109,
no adopted devices, private API off (the read-only default). Its self-signed certificate names only `unifi.local`, so
the test VM maps that name to the controller in `/etc/hosts` and pins the certificate through `UNIFI_CA_PATH`.

| Step | Command | Result |
|---|---|---|
| Install | `./scripts/install.sh --runtime hermes --add "unifi"` | unifi step ok in 15 s: `Verified OK` (cosign), `installed unifi 0.9.1`, no BUILD-INFO warning. Installer exit 1 from the known Hermes gaps in #559 (no merge into an existing `mcp_servers` block; readiness needs Hermes's python) |
| Configure | `UNIFI_ENDPOINT`, `UNIFI_CONTROLLER_NAME`, `UNIFI_CA_PATH`, `UNIFI_API_KEY` in `.env`, then `./scripts/unifi-enable.sh configure` and `start` | `configured read-only UniFi MCP on 127.0.0.1:30033`, unit active |
| Diagnose | `./scripts/unifi-enable.sh diagnose --live` | exit 0: `live: 0.9.1 answered, 13 tools`, `controller lab-test 10.6.109 reachable`. 8 s after `configure` began |
| Registration | `unifi-mcp` merged into Hermes `config.yaml` by hand (#559); `installer-readiness.py --components unifi` with Hermes's python; `hermes mcp test unifi-mcp` | readiness ok, registration verified; Hermes connected in 154 ms and discovered the 13 tools |

Read tools, called as the agent token over loopback:

| Tool | Result |
|---|---|
| `unifimcp_status` | `server_version 0.9.1`, `lab_mode false`, one controller, reachable, `10.6.109` |
| `unifi_list_sites` | one site, `default` |
| `unifi_list_resources` kind `device` / `station` | `[]` / `[]` (no adopted devices or clients) |
| `unifi_list_resources` kind `network` | refused: needs `allow_private_api`, as the skill documents |
| `unifi_site_health_report`, `unifi_topology_report` | `partial: true`, `omitted` names the private API; no invented data |

Every call returned in under 0.1 s. The server log at start states that direct-commit tools are disabled.

Broken key: the controller key file was overwritten, the unit restarted. `diagnose --live` exited 5 with
`HALT: controller lab-test is not reachable from the server`; `unifi_list_sites` returned the controller's 401 as an
error, not data. Restoring the key returned `diagnose ok`. The halt message now also names a rejected key, and the
installer's next step now says `enable` (it said `configure`, which does not start the server); both fixed in 787292f6.

Agent turn: `hermes chat -Q -q "list my UniFi sites"` with the VM's local model (`qwen4-35b`, about 25k prompt
tokens with 354 tools registered). The agent read the `unifi-ops` skill, found the tools with `tool_search`, called
`unifimcp_status` then `unifi_list_sites`, and answered correctly: controller `lab-test`, Network 10.6.109,
reachable, one site `Default` with its id. 446 s, 6 model calls; the first three (cold prompt cache) took 73 to 181 s
each, the last three 4 to 7 s. Both tool calls took under 0.1 s. A first attempt at "UniFi status" was cut off by a
600 s timeout during its fourth model call, after `unifimcp_status` had already returned. Rerun without a timeout
("UniFi status: which controllers are configured, are they reachable, and what versions?"): 536 s, tools
`unifimcp_status` and `unifi_list_controllers`, answered correctly (one controller, reachable, 10.6.109, above the
10.5.67 minimum) and noted unprompted that the private API is off, so some reports come back omitted.

SC-001: install 15 s, configure to `diagnose ok` 8 s, first correct live answer 446 s; about 7.8 minutes of
machine time, under the 10-minute target. Not counted: creating the controller API key in the UniFi UI, and the
manual Hermes registration merge that #559 needs (an OpenClaw install does not). The time is dominated by the local
model's cold prompt; the integration's own steps take under 30 s.

Not covered by this run: real devices and clients (the controller has none adopted), and the bad-key halt through a
full agent turn (checked with `diagnose` and a direct tool call).

## Live lab mode (T026)

Same VM and controller as T020, branch at e856fe63. `UNIFI_WRITE_MODE=lab`, `configure`: the unit gained
`--lab-mode`; `diagnose --live` ok with 20 tools and `unifimcp_status.lab_mode` true; `status` shows private API on
and a 900 s window. The agent token in the store holds 20 tools, no `unifi_approve_change_set`, no
`unifi_add_controller`, no self-approval and no site grant.

Lifecycle, called as the agent token over loopback, on a harmless object (a firewall address group `netclaw-t026`
holding a documentation-range address, RFC 5737):

| Step | Result |
|---|---|
| `unifi_create_change_set` | `draft`, held in memory until staged |
| `unifi_stage_change` (one create) | `approved`, `approval_waiver: "lab-mode"`, `expires_at_unix` 900 s out; no approve call |
| `unifi_diff_change_set` | `before: null`, `after` the group |
| `unifi_validate_change_set` | `valid: true`, "client-side only" |
| `unifi_get_change_set` | `approver: null`, `approval_waiver: "lab_mode"`, `plan_digest`, `expected_preimage_fingerprint`; stored `preview` carries `atomic_apply: false`, `guaranteed_rollback: false` |
| `unifi_apply_change_set` | `applied`, 1 succeeded, 0 failed |
| fresh `unifi_list_resources` kind `firewall_group` | the group with the staged member |

Stale plan: a second set staged an update, then the same group was changed directly through the controller's
Integration API (HTTP 200). Apply returned `refused_stale`, `never_attempted: 1`; a fresh read showed the out-of-band
value, untouched.

Expiry: with `UNIFI_APPROVAL_TIMEOUT_SECS=60` (unit and running process both showed `--approval-timeout-secs 60`), a
set staged and applied 75 s later was refused: "apply refused: the approval window closed at …; nothing was
written". The set's state became `failed`, not `expired`. The window was put back to 900 and `diagnose` passed.

Combined token: `rustunifimcp token add --tools unifi_stage_change,unifi_approve_change_set` without
`--allow-self-approval` exits 1 ("refusing to grant a token both …") and writes nothing. NetClaw lists
`--allow-self-approval` only among the forbidden flags and never passes it.

Upstream observations: `unifi_stage_change` spells the waiver `lab-mode` and `unifi_get_change_set` spells it
`lab_mode`; an expired apply leaves the set `failed`. The skill now matches what the server returns (e856fe63).

Agent-driven change (SC-004), stopped by the operator after 45 minutes: `hermes chat -q` asked NetClaw to set the
group's only member, following `unifi-ops` with a GAIT record and pre-approving the apply. With the VM's local model
each step took 3 to 4 minutes, so the run was stopped before apply. What it did, from the server audit and the
session store:

- GAIT `gait_branch`, `gait_checkout`, then a baseline `gait_record_turn` (commit recorded). `gait_pin` failed twice
  with `GaitRepo.pin_commit() got an unexpected keyword argument 'last'`: a mismatch between the GAIT MCP server and
  the installed `gait` library, not part of this spec.
- Observe: `unifi_list_controllers`, `unifimcp_status`, `unifi_list_sites`, `unifi_list_resources`,
  `unifi_get_resource`.
- `unifi_create_change_set`, then `unifi_stage_change` refused because the body carried `_id` ("not writable for
  kind 'firewall_group'; allowed fields are: name, group_type, group_members"); the agent dropped it and the second
  stage was `approved` with the lab waiver.
- Stopped before diff and apply. The staged set was then cancelled (`cancelled`), and a fresh read showed the group
  unchanged.

SC-004 is therefore met for the lifecycle by the direct run above, and for the agent only up to staging: the agent
followed observe, baseline, create and stage as the skill says, but no agent apply was observed. With this model the
stage-to-apply part (about five more model calls) would also run close to the 900 s window.
