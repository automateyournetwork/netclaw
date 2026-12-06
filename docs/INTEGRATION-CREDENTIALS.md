# Integration credentials stay at the member

Spec 209 (FR-023, FR-024). A Border holds no NetBox or Cisco ISE credential. When the Border needs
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

The Border refuses to start (`integration_secret_on_border`) if either file contains a `token_file`,
`credential_file` or `ca_file` key.

## Member configuration

The member keeps the credentials, readable only by its own account (`0600`, in a `0700` directory):

- `resource-netbox.json`: `{origin, instance, ca_file, token_file, groups}`, the form a Border used before.
- `named-ise.json`: `{origin, ca_file, credential_file}`. The credential file holds
  `{"username": ..., "password": ...}` for a read-only ISE monitoring account.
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

## Not covered yet

The ServiceNow change-record read (`named-servicenow.json`) that the Border uses to permit a change
still uses a token on the Border. It is listed as an open risk in the spec 209 verification record.
