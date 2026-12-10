# Integration credentials stay at the member

Spec 209 (FR-023, FR-024). A Border holds no NetBox, Cisco ISE or ServiceNow credential. When the Border needs
inventory, or a team-knowledge ISE observation, it signs a short request and sends it to the member
named in its configuration. The member checks the request against its own machine policy, reads with
its own token, and returns a signed result. The Border uses the result only after it verifies the
member's signature and re-checks the person's `diagnose` permission on the returned rows.

## Border configuration

`resource-netbox.json` in the Border state directory names the inventory and the member that reads it:

```json
{"origin": "https://netbox.example.net", "instance": "campus", "member": "risk/inventory-reader"}
```

An ISE knowledge profile in `team-knowledge-profiles.json` keeps its predicate (`policy_id`, `mac`,
`network_device`, `failure_code`, `condition_sha256`) and names the member in `member`. It has no
`ca_file` or `credential_file`.

`named-servicenow.json` names only the ServiceNow instance the change records must come from:

```json
{"origin": "https://itsm.example.net"}
```

The Border refuses to start (`integration_secret_on_border`) if any of these three files contains a
`token_file`, `credential_file` or `ca_file` key.

## Member configuration

The member keeps the credentials, readable only by its own account (`0600`, in a `0700` directory):

- `resource-netbox.json`: `{origin, instance, ca_file, token_file, groups}`, the form a Border used before.
- `named-ise.json`: `{origin, ca_file, credential_file}`. The credential file holds
  `{"username": ..., "password": ...}` for a read-only ISE monitoring account.
- `named-servicenow.json`: `{origin, ca_file, token_file}`, the form a Border used before. The token is
  a read-only ServiceNow account for `change_request`, `task_ci` and `incident`. The `origin` must be
  byte-for-byte the origin in the Border's file.
- Machine policy. A standalone member uses `named-device-policy.json`; an HA member uses the group's
  `named-change-policy.json`. Grant `read` on `{member, tool: netbox-inventory, integration: netbox}`
  and on `{member, tool: ise-authentication-observation, integration: ise}` to the people who may
  cause these reads.

## Limits

- A request is valid for at most 60 seconds and names one member, at most 128 devices, and the
  person it is made for.
- Team-knowledge verify, which triggers these reads, is limited to 1 per person per entry per 60
  seconds and 20 per person per 10 minutes. Over the limit, the answer is 429 `verify_rate_limited`.
  The member also allows at most 60 ISE observations per person per 10 minutes.
- Each verification is recorded in the named audit chain as `team_knowledge_verified`,
  `team_knowledge_verification_stale` or `team_knowledge_verification_unconfirmed`. It does not
  change a shared flag on the entry.

## Moving an existing Border

1. Copy the Border's `resource-netbox.json`, its CA file and its token file to the member's state
   directory. Do the same for each ISE profile's CA and credential files, and write `named-ise.json`.
2. Add the two `read` grants to the member's machine policy.
3. Replace the Border's `resource-netbox.json` with the three-field form. Remove `ca_file` and
   `credential_file` from each knowledge profile, and set `member`.
4. Delete the credential files from the Border host, then restart the Border.

## ServiceNow change records

A reviewed device change needs a current, approved ServiceNow change record. The member reads that
record with its own token at the claim and again immediately before the send, and signs what it read
(`netclaw.named.change-control.v1`) into the same permit request. The Border verifies the member's
signature and checks that the read belongs to this request, comes from the origin in its own
`named-servicenow.json`, and was made within 30 seconds of its own clock. It then applies the same
admission as before: Implement state, approved, the same number, type and configuration item, and
inside the change window. Anything else is refused. The member still makes its own check of the record
before it writes.

The member already holds the device credential for the change it executes, so trusting its signed
read of the change record does not widen what a compromised member could do.

A member from before this change sends no signed read, and the Border refuses its permit requests.
Upgrade members before Borders, or together with them.

## Moving ServiceNow off an existing Border

1. Copy the Border's `named-servicenow.json`, its CA file and its token file to each member that
   executes named changes, into that member's state directory (`0600` files in a `0700` directory).
   Update `ca_file` and `token_file` to the new paths.
2. Replace the Border's `named-servicenow.json` with `{"origin": "<the same origin>"}`.
3. Delete the ServiceNow CA and token files from the Border host, then restart the Border.
