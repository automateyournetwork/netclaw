# Upgrading to NetClaw 2.0

**Who can upgrade:** installs made by the 1.12 or later installer upgrade directly and keep all their data.

**Older installs:** upgrade to 1.12 first. The upgrade tool refuses older installs with `unsupported_source_version` and changes nothing.

## How

```bash
git pull                                            # or check out the 2.0 source beside your 1.x tree
python3 scripts/netclaw-upgrade.py plan             # dry run: what will be snapshotted and changed
python3 scripts/netclaw-upgrade.py upgrade --yes
./scripts/install.sh                                # then rebuild the component environments (below)
```

**Rebuild the component environments.** `netclaw-upgrade.py` snapshots, switches the source and migrates your stores; it reinstalls nothing. Your existing component environments keep their 1.x packages, including certifi 2026.7.22 (which trusts the compromised emSign roots) and fastmcp 4.0.11, until the installer runs again. Re-run `./scripts/install.sh` from the 2.0 tree:

- On a terminal, choose **Add / update**, the first option whenever a component manifest exists. Your installed components (from `netclaw-components.conf` in your runtime home) are preselected. Confirm, and the installer runs each component's install step again.
- Scripted: `./scripts/install.sh --add "$(grep -v '^#' ~/.openclaw/netclaw-components.conf | tr '\n' ' ')"` (use `~/.hermes/...` and `--runtime hermes` for Hermes). `--add` merges into the manifest and keeps what is already there.

Each install step reuses its existing environment and reinstalls the component's requirements against the 2.0 pins, which raises fastmcp to 4.1.2 and certifi to 2026.10.18 or later. On Hermes, the HUD companion (`hermes-hud`) is reinstalled with the security-floor overrides. An installed OpenClaw or Hermes binary is kept as it is, and existing `.env` values are kept unless you answer a setup question differently. A few components ask their setup questions again (Check Point, IP Fabric, N2N and, if `ANTA_ALLOWED_HOSTS` is not set, ANTA); give the same answers. The GAIT runtime (`<runtime home>/gait-venv`) is detected as outdated and replaced with a verified fastmcp 4.1.2 generation. The 2.0 VS Code extension's GAIT setup asserts fastmcp 4.1.2 and stages the same replacement, so a GAIT runtime installed from VS Code can also be upgraded there.

**The snapshot:** before changing anything, the tool takes a private, verified snapshot of every store under `~/.local/share/netclaw/upgrade/<stamp>/`. That includes the federation database, the identity and HUD state, memory, RAG, GAIT, `openclaw.json`, `.env` and the component list.

**The verify step:** after the upgrade, the counts of conversations, memory, knowledge, audit and GAIT commits must be the same or higher.

**If an upgrade stops partway:** run `resume` to continue, or `rollback` to go back.

```bash
python3 scripts/netclaw-upgrade.py rollback         # restores the snapshot and the previous source
```

Rollback never deletes anything: your current home is set aside as `<home>.pre-rollback-<stamp>`.

**Rehearsed:** upgrade and rollback from v1.12.0 and from 1.27.1, with every record kept ([evidence](../specs/210-r20b-closure-2-0/evidence/)).

## What changes in 2.0

| Change | What you need to do |
|---|---|
| **Version numbers:** the Border/installer, the HUD and the VS Code extension are all 2.0.0, and Mobile is 2.0.0 (build 9) | Update your clients together. **Clients older than 2.0 cannot sign in to a multi-user (named) Border.** They were released before the version check and cannot show an upgrade message. VS Code 1.6.2 says the address "did not advertise an available open-lab cloud Border", or that the Border refused the request (HTTP 403). Mobile 1.0.4 says "The cloud Border refused access". Update every client to 2.0 before you turn on multi-user. Open-lab Borders were not re-verified with 1.x clients. **From 2.0 on**, the Border reports its version and the oldest client it accepts (`netclaw.version`, `netclaw.minimumClient` in `/api/runtime`). A client that is too old stops with "needs a newer NetClaw" and an **Update NetClaw** button. A 2.0 client connecting to a 1.x Border connects, and warns that the Border should be upgraded. |
| **`NETCLAW_HUD_LEGACY_LOCAL` removed:** the unauthenticated local HUD mode, kept in 1.x for transition, is gone. The HUD refuses to start if the variable is set (`legacy_local_removed`) | Remove the variable. Open the HUD with `netclaw hud open`, which uses the local HUD key ([LOCAL-ACCESS-KEYS.md](LOCAL-ACCESS-KEYS.md)) |
| **Retention defaults are 90 days** for conversations, personal memory (previously 30), audit and shared knowledge | Nothing, unless you need a different value: `scripts/retention-config.py write` ([RETENTION.md](RETENTION.md)) |
| **Audit is exported before it is pruned:** sealed GAIT segments go to a private archive as verified bundles, and NetClaw never deletes the archive | Decide how long to keep the archive. To keep everything locally instead, set `"export": "none"` |
| **Integration credentials live on the member:** NetBox, ISE and ServiceNow reads happen on the member. A Border holding an integration secret refuses to start (`integration_secret_on_border`) | Move those credentials to the member ([INTEGRATION-CREDENTIALS.md](INTEGRATION-CREDENTIALS.md)) |
| **Multi-user setup is guided:** `setup.sh` has a "NetClaw 2.0: multi-user and SSO" choice | Optional. Single-user installs need no multi-user setup, but see [Security defaults](#security-defaults-spec-211) |
| **Security defaults (spec 211):** several integrations refuse by default what 1.x allowed | Set only the variables you need ([Security defaults](#security-defaults-spec-211)) and rebuild the component environments |
| **Named member execution is on by default** (members run device tools as the signed-in person) | Nothing, or set `NETCLAW_R17_NAMED_EXECUTION=0` to turn it off ([Admin guide §7](ADMIN-GUIDE.md#7-named-member-execution)) |

## Security defaults (spec 211)

2.0 includes the remediation of security assessment NCA-2026-11-16 ([release notes](releases/2.0.0.md#security-hardening-spec-211-nca-2026-11-16)). Several integrations now refuse by default what 1.x allowed. The upgrade does not set any of these variables for you. Set them in the runtime `.env` (`~/.openclaw/.env` or `~/.hermes/.env`) only where you need the old behaviour, then restart the runtime or the affected service.

| What changed | What to set to keep the 1.x behaviour |
|---|---|
| BGP open-mesh auto-accept is off by default. Installs whose `.env` already has `NETCLAW_MESH_OPEN` keep that value | `NETCLAW_MESH_OPEN=true` |
| Unauthenticated or loopback NCTUN claims from legacy (pre-211) peers are refused | `NETCLAW_TUNNEL_ANY_SOURCE=true` |
| BGP per-peer `import_prefixes`, `max_prefix` and TCP-MD5 are new opt-ins ([federation guide §7](N2N-FEDERATION-GUIDE.md#7-bgp-mesh-admission-and-transport-hardening-spec-211)) | Nothing: they are off until you configure them |
| An MD5 key on a BGP peer where the platform has no TCP-MD5 (macOS, or a kernel without it), or on a `hostname` / `accept_any_source` peer, stops the mesh daemon (exit 2) | Remove the MD5 key (`md5_password_env`, `md5_password` or `NETCLAW_BGP_MD5_<ip>`) for that peer |
| Nautobot writes and golden-config jobs are refused | `ITSM_LAB_MODE=true` (lab only; also lifts the Aruba CX gate), or `ITSM_ENABLED=true` with ServiceNow |
| ANTA refuses every host | `ANTA_ALLOWED_HOSTS=<hostnames, IPs, CIDRs>`, or `ANTA_ALLOWED_HOSTS=*` |
| Redfish sends credentials only to the `REDFISH_URL` origin | `REDFISH_ALLOWED_ENDPOINTS=<origins, hosts or CIDRs>` |
| RAG URL ingest refuses private, loopback and proxied fetches | `RAG_URL_ALLOW_PRIVATE=true`, `RAG_URL_ALLOWED_NETS=<CIDRs>`, `RAG_URL_ALLOW_PROXY=true` |
| RAG local ingest refuses hidden paths under `$HOME` and `~/Library` | `RAG_INGEST_ALLOWED_ROOTS=<paths>` |
| Multivendor SSH refuses SHA-1 `ssh-rsa` signatures | `MULTIVENDOR_SSH_ALLOW_SHA1_RSA=true` |
| A plain-http NetBox/Nautobot source of truth on a non-loopback host is refused (multivendor) | `MULTIVENDOR_SOT_ALLOW_HTTP=true` |
| NSO defaults to https on port 443 | `NSO_SCHEME=http` and `NSO_PORT=8080` |
| `testbed/testbed.yaml` reads device credentials from the environment | `NETCLAW_USERNAME`, `NETCLAW_PASSWORD`, `NETCLAW_ENABLE_PASSWORD` |
| The FRR-SSH lab container needs a runtime password (12+ characters) | `NETOPS_PASSWORD` |
| Mobile 2.0 shows only a generic notice for an unsigned push; the content arrives by replay | Nothing: older Borders keep working through replay |
| The Hermes companion installs with security-floor overrides | `NETCLAW_SECURITY_OVERRIDES=off` (warns), or `NETCLAW_DEP_OVERRIDES=<file>` ([dependency policy](DEPENDENCY-POLICY.md)) |
| Components use fastmcp 4.1.2 and `certifi>=2026.10.18` | Nothing to set: re-run `./scripts/install.sh` (above) so existing environments get them |

## Single-user installs

A single-user install keeps its data, settings and workflows after the upgrade, and multi-user features stay opt-in. It still gets the security defaults above: Nautobot writes, ANTA runs, private-address RAG fetches and the other refused cases stop working until you set the matching variable. Check that table, and rebuild the component environments, before you rely on the install. Running NetClaw skills and MCP servers directly from Claude Code or Codex works the same way ([RAW-HARNESS.md](RAW-HARNESS.md)); the security defaults apply there too.
