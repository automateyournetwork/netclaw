# Quickstart: UniFi Network integration (spec 305)

Linux x86_64 (WSL2 x86_64 included). Installs rustunifimcp 0.9.1, pinned with its sha256 in `config/external-binaries.json`. Controller: UniFi Network 10.5.67 or UniFi OS Server 5.1.37 or later, with a certificate that verifies (see below). Examples use reserved values only.

## 1. Controller side (once)

Create a local API key for NetClaw in the controller, following the controller's own documentation, with the least access that meets your goal (read-only for step 2). Never reuse a super-admin credential. A self-signed controller needs its CA in `UNIFI_CA_PATH`, and the certificate's names must match the address in `UNIFI_ENDPOINT`; the server has no skip-verify option.

## 2. Install (read-only default)

```bash
./scripts/install.sh --add "unifi"          # verified binary, nothing started
# in the runtime .env: UNIFI_ENDPOINT=https://unifi.example.org  UNIFI_API_KEY=...  (UNIFI_CA_PATH if private CA)
./scripts/integrations/unifi-enable.sh enable
./scripts/integrations/unifi-enable.sh diagnose --live
```

Ask NetClaw: "UniFi status", "list my UniFi sites", "devices on site default", "site health report". Expected: live answers; any configuration write is refused. Read-only keeps the private API off by default, so most resource kinds (everything but devices and clients), all statistics, parts of the four workflows, `locate` and backups are unavailable and NetClaw says so. To get them without writes, set `UNIFI_ALLOW_PRIVATE_API=true` explicitly. Lab and two-person turn it on automatically.

## 3. Lab writes (single operator, lab controllers only)

```bash
# in .env: UNIFI_WRITE_MODE=lab   (optional: UNIFI_AGENT_SITES=default to narrow the operational tools; UNIFI_APPROVAL_TIMEOUT_SECS, default 900)
./scripts/integrations/unifi-enable.sh enable
```

The private API is now on (derived from the mode). Ask for a change to a harmless object on a lab controller, which must be staged and applied inside the 900 s window. NetClaw reads the object, records a baseline, creates and stages a set (approved as a lab-mode waiver), shows the diff and preview (including "apply is not atomic"), validates, applies and re-reads to verify. Everything lands in GAIT.

## 4. Two-person writes (system unit)

```bash
# in .env: UNIFI_WRITE_MODE=two-person
./scripts/integrations/unifi-enable.sh migrate-system    # sudo once; fresh token store; blanks UNIFI_API_KEY; then restart the gateway
```

Restart the NetClaw gateway afterwards: the migration mints a new agent bearer. Open change sets and tokens from the user unit are not carried over; re-plan and mint approvers. Mint a human approver (secret printed once; copy it to your password manager from your own terminal, never into a NetClaw directory or `.env`):

```bash
sudo -u unifimcp /usr/local/bin/rustunifimcp token add --tokens-file /var/lib/unifimcp/tokens.json \
  --name approver-<you> --devices unifi --actor-type human --tools unifi_get_change_set,unifi_approve_change_set
sudo systemctl kill -s HUP rustunifimcp.service
```

Per change (NetClaw stages after an approved ServiceNow CR for production; you approve within the approval window, 900 s from staging by default (`UNIFI_APPROVAL_TIMEOUT_SECS`); NetClaw applies and verifies):

```bash
./scripts/integrations/unifi-approve.sh <controller> <change_set_id>
```

Back to lab: set `UNIFI_WRITE_MODE=lab`, restore `UNIFI_API_KEY` in `.env`, `./scripts/integrations/unifi-enable.sh migrate-user`.

## 5. Direct-commit tools (opt-in)

`UNIFI_ALLOW_DIRECT_COMMIT=true` (lab or two-person), configure, restart. Off: `restart`, `adopt`, `upgrade`, `port_action`, `block`, `unblock` and `reconnect` are refused by the server (`unifi_client_action` is not offered to the agent at all); NetClaw names the flag. `locate` and backup `trigger` and `list` need no flag, only the private API.

## Upgrade and remove

```bash
cp ~/.openclaw/unifi/changesets.json ~/.openclaw/unifi/changesets.json.pre-upgrade   # use ~/.hermes/unifi on Hermes
# bump version and sha256 for `unifi` in config/external-binaries.json, then:
./scripts/install.sh --add "unifi" && ./scripts/integrations/unifi-enable.sh restart
./scripts/integrations/unifi-enable.sh remove            # keeps config and credentials; add --purge to delete them
```

## Live acceptance (disposable test VM, NetClaw on Hermes, lab controller)

Against a lab controller with at least one adopted device, never a production site. Evidence, in order: SC-001 timing; tampered-tarball abort; read-only answers (status, sites, devices, clients, health report, topology); lab-mode change of a harmless object (for example a spare port-forward rule or a test network) with GAIT record, stale-plan refusal and expiry; `migrate-system` then `diagnose` (the agent's account cannot read the token store); two-person self-approval refusal, then helper approval and apply; direct-commit off and on with a disposable client (and `locate` and a backup listing working with it off); writes refused on a 0.8.0 binary. Also record the three live checks of T041 to T043. Results go in `verification.md`, with `NEEDS_LIVE_CREDENTIALS` shown elsewhere.
