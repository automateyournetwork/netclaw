# Operator qualification

Use a fresh or upgraded standalone protected Border with a matching installation ID, protected profile and persisted Risk role. Start its protected HTTPS HUD and private operator bridge. Select the same HTTPS origin and installation ID in VS Code and Mobile. The trusted local commands below use the installation's n2n Python and scripts/protected-owner.py with --home pointing to that Border.

## Establish named access

1. On a new Border run `bootstrap-local --name alice --display-name Alice`. Enter a password of 15–256 characters at the private prompt. On an existing owner installation, obtain an unspent owner ticket using the existing trusted CLI. Bootstrap also prompts for that ticket. The claim retains the original subject and display name. Previously issued tickets and sessions become unusable.
2. Run `add --administrator alice --name bob --display-name Bob`. Enter Alice's password and Bob's new password. Add `--admin` only for a named identity administrator. Select **Named account** in HUD, VS Code or Mobile. Credentials go to the verified Border origin. Clients retain only the issued session through their existing storage.
3. Run `revoke-account --administrator alice --name bob` to invalidate all current Bob sessions. Bob can sign in again. Run `disable --administrator alice --name bob` to also deny subsequent sign-in. The next session check or protected operation enforces the change. The original owner alone keeps the legacy installation history namespace.
4. A password can be supplied using an explicit owner-private file in an owner-private directory. The administrator and new-account password options are separate. Avoid credentials in command arguments, transcripts, incident text and shell history.

## Recover identity administration

1. Before an outage, enroll a named custodian using `enroll-custodian --administrator alice --name nightshift --output /private/path/nightshift.factor`. Prepare a new destination in a directory owned by the operator with mode 0700. The CLI creates the credential with mode 0600. Transfer custody through the customer's approved independent secret store.
2. The `restrict --administrator alice` command requires an enrolled custodian, disables ordinary password sign-in and revokes existing sessions. This exercises the local policy that a later SSO deployment can use.
3. During an outage, reach the Border through its trusted local console or a separately managed private host access path. Run `open-recovery --name nightshift --factor-file /private/path/nightshift.factor --scope restore-admin --reason INC-1234 --output /private/path/grant`. The factor is single-use. The grant expires in five minutes.
4. Run `restore-admin --name alice --grant-file /private/path/grant` and enter a new password. Only an existing administrator is eligible. Alice retains her subject, her old sessions are revoked, and she has a five-minute window to sign in under the restricted policy. Other accounts retain their previous restriction. Alice can explicitly restore the ordinary policy using `allow --administrator alice`.
5. Run `rotate-custodian --administrator alice --name nightshift --output /private/path/new.factor`. This also invalidates the custodian's outstanding grants. Use `revoke-custodian` when custody ends. Inspect `audit --administrator alice`; use `--after` to page by event sequence. `flush-audit --administrator alice` projects pending events into this Border's GAIT trail.

## Notify the customer auditor

An installation administrator may configure the private file `netclaw-federation/identity-notifications.json` before starting the protected service. Its schema has version 1, the exact `installation_id`, a single HTTPS `endpoint` and absolute owner-private `ca_file`, `certificate_file` and `key_file` paths. The version field is `schemaVersion`. Use customer-issued mutual TLS identities. The receiver must durably deduplicate the installation and sequence in `event_id`, also sent as `Idempotency-Key`, and return HTTP 200 or 201 with the exact JSON object `{"accepted":"<event_id>"}`. The Border retries pending delivery after connectivity returns and advances its local cursor only on a matching receipt. New destination configuration has an independent cursor.

## Member and outage checks

Managed Risk members run the outbound worker alone. A Hermes worker has a loopback permission broker and a separate authenticated machine companion. Test the native HUD launch, even for an upgraded service definition, and trusted owner commands against each member home. Inspect the member's broker descriptor for absence of an operator key. A full Border outage leaves members cold under R14. Account recovery requires a reachable authoritative Border and an independently held custodian factor.

An existing installation must stop its legacy member HUD and native gateway before switching binaries. Inspect its service manager and listeners after restart. The normal focused standalone installation retains its own local UI.

## Manage users from the supported clients

After the trusted first-administrator bootstrap, connect to the protected Border and sign in with your named account.

| Client | Where to manage users |
| --- | --- |
| HUD | Open the protected sign-in view, sign in and select **Manage Border accounts**. Select an account to edit its display name or role, change its status, reset its password or revoke sessions. |
| VS Code | Connect to the Border, use **Sign in**, then select **Manage Border accounts** from Operations or the Command Palette. Pick the account and confirm the action in the native prompt. |
| Mobile | Open the cloud Border screen, verify its origin and installation, and sign in. Expand **Manage Border accounts** and use the selected account's action menu. |

Operators can change their own password with their current password. A password or role change requires a fresh sign-in. An administrator can reset an ordinary operator's password. Current and former administrators use their own current password or the trusted custodian procedure. A login name and subject stay stable when a display name changes.

## High availability

Provision every Border from the same signed manifest with `identity_policy` set to `named-local-v1`. Set the schema-2 Border profile and protected HUD configuration to `access: {"mode":"named-local"}`. Use a distinct trusted HTTPS hostname per Border. On first connection verify the enrollment anchor obtained from your organization. The account, role, disabled state and recovery custody belong to the group. A client selecting another verified Border signs in afresh there. Loss of quorum blocks human authentication and recovery. An on-prem Risk member continues to follow R14's cold-state rules.

Run the same trusted `bootstrap-local` or custodian commands at an eligible HA Border with quorum. Group GAIT workers project committed events with a stable group/generation/sequence identifier. Auditors deduplicate by that identifier. To enable mTLS notifications on the group, provision the private `netclaw-federation/group-identity-notifications.json` on a serving Border with `schemaVersion` 1, signed `cluster_id`, `generation`, `endpoint`, `ca_file`, `certificate_file` and `key_file`. The receiver acknowledges the exact group event ID. Inspect the receiver backlog and local GAIT records after reconnection. A disaster restore into a replacement generation keeps human identity fenced because an older snapshot cannot prove later revocations.
