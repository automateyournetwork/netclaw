# Quickstart: Proxmox VE integration (spec 286)

Linux x86_64 (WSL2 x86_64 included). Needs rustproxmoxmcp 1.1.2 released and its sha256 filled in `config/external-binaries.json`.

## 1. Proxmox side (once per cluster)

Read-only start: create an `@pve` service user with a token and the audit-only privileges (`VM.Audit,Sys.Audit,Datastore.Audit`). For writes use the `ProxmoxMcp` role from the server README. Never `root@pam`. Tag anything that must never change `protected`.

## 2. Install (read-only default)

```bash
./scripts/install.sh --add "proxmox"        # on an existing install (--components would replace the set); verified binary, nothing started
# put PROXMOX_ENDPOINT, PROXMOX_TOKEN_ID, PROXMOX_TOKEN_SECRET (and PROXMOX_CA_PATH if private CA) in the runtime .env
./scripts/integrations/proxmox-enable.sh enable
./scripts/integrations/proxmox-enable.sh diagnose --live
```

Ask NetClaw: "cluster health", "list guests on <cluster>", "firewall rules for guest 600". Expected: live answers; any write request is refused.

## 3. Lab writes (single operator)

```bash
# in .env: PROXMOX_WRITE_MODE=lab   (optional: PROXMOX_AGENT_GUESTS=tag:disposable to narrow the token; also narrows guest reads)
./scripts/integrations/proxmox-enable.sh enable
```

Ask: "snapshot-rollback guest 905" on a disposable guest: baseline, plan, preview shown, apply, verify, GAIT record. A guest tagged `protected` is refused.

## 4. Two-person writes (system unit)

Two-person needs the service under a separate OS user so the agent cannot read or edit the token store.

```bash
# in .env: PROXMOX_WRITE_MODE=two-person  (optional: PROXMOX_AGENT_GUESTS=tag:disposable)
./scripts/integrations/proxmox-enable.sh migrate-system      # sudo once; blanks PROXMOX_TOKEN_SECRET in .env; runs diagnose
```

Mint a human approver token (secret printed once; copy it to your password manager from your own terminal, never into a NetClaw directory or `.env`):

```bash
sudo -u proxmoxmcp /usr/local/bin/rust-proxmoxmcp token add --tokens-file /var/lib/proxmoxmcp/tokens.json \
  --name approver-<you> --devices '*' --guests '*' --actions read,low,destructive --actor-type human \
  --tools get_proxmox_change_set,approve_proxmox_change_set,get_firewall_change_set,approve_firewall_change,get_ha_rule_change_set,approve_ha_rule_change,<op tools>
sudo systemctl kill -s HUP rust-proxmoxmcp.service
```

Per change set (NetClaw plans after an approved ServiceNow CR for production; you approve; NetClaw applies and verifies):

```bash
./scripts/integrations/proxmox-approve.sh guest <cluster> <vmid> <change_set_id>
```

Back to lab: set `PROXMOX_WRITE_MODE=lab`, put `PROXMOX_TOKEN_SECRET` back in `.env`, `./scripts/integrations/proxmox-enable.sh migrate-user`.

## 5. Direct-commit tools (opt-in)

`PROXMOX_ALLOW_DIRECT_COMMIT=true`, configure, restart. Off: the server refuses `stop_vm` and friends and NetClaw says which flag enables them.

## Upgrade and remove

```bash
cp ~/.openclaw/proxmox/changeset-state.json ~/.openclaw/proxmox/changeset-state.json.pre-upgrade   # FR-016
# bump the pin (version, sha256) in config/external-binaries.json, then:
./scripts/install.sh --add "proxmox" && ./scripts/integrations/proxmox-enable.sh restart
./scripts/integrations/proxmox-enable.sh remove          # keeps config and credentials; add --purge to delete them
```

## Live acceptance (VM 637 netclaw-test, Hermes)

Run against disposable guests on the contributor's cluster only; resolve each VMID to name and tags first. Evidence: SC-001 timing, tampered-tarball abort, protected-guest refusal, lab apply with GAIT record, migrate-system and `diagnose` (agent cannot read `tokens.json`), two-person self-approval refusal then helper approval for guest, firewall and HA change sets, direct-commit off/on, writes refused on a 1.0.0 binary, user-unit sandbox directives (research D4). Record results in `verification.md`.
