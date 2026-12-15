# solarwinds-mcp (spec 229)

Read-only MCP access to SolarWinds Orion (NPM, and the NCM inventory) through the SolarWinds
Information Service (SWIS) JSON API. Skill: `solarwinds-npm-ops`.

## What the account needs

An Orion account used only by this server (Settings > All Settings > Manage Accounts), with no
administrator rights and with node management, unmanage, alert management and report management
switched off. Orion account limitations apply to SWIS too, so limiting the account to some nodes
limits what NetClaw can see. A Windows (AD) account is written `DOMAIN\user`.

SWIS listens on port 17774 with a self-signed certificate. Export that certificate (or the CA that
signed your replacement certificate) as a PEM file and set `SOLARWINDS_CA_BUNDLE` to its path. TLS is
verified by default; `SOLARWINDS_VERIFY_TLS=false` is for an isolated lab only and is reported by
`solarwinds_health`.

The certificate SWIS installs for itself usually cannot pass ordinary verification even when it is in
the bundle: it names no host (`CN=SolarWinds-Orion`, no subject alternative name) and older installs
have a 1024-bit key that current OpenSSL rejects. So when verification fails and the certificate the
server presents is exactly one of the certificates in `SOLARWINDS_CA_BUNDLE`, the server pins it by
SHA-256 fingerprint: every connection must present that same certificate. A different certificate
still fails, and the password is not sent on a connection that failed.

```
SOLARWINDS_HOST=orion.example.com
SOLARWINDS_USERNAME=EXAMPLE\svc-netclaw
SOLARWINDS_PASSWORD=...
SOLARWINDS_CA_BUNDLE=/path/to/swis.pem
```

Check what the account can read, without printing any node data:

```
python3 mcp-servers/solarwinds-mcp/probe.py
```

## Tools

| Tool | Answers |
|---|---|
| `solarwinds_health` | Reachable, credentials work, nodes visible, latency, TLS verified |
| `solarwinds_query` | Any read-only SWQL `SELECT`, with `@name` parameters |
| `solarwinds_list_entities` | Entities (tables) whose name contains a text |
| `solarwinds_describe_entity` | The columns of an entity |

## How read-only is enforced

- `solarwinds_mcp/swis.py` has one network method: it POSTs a SWQL statement to
  `https://<host>:17774/SolarWinds/InformationService/v3/Json/Query`. The URL is fixed when the client is
  built; there is no code path to the Invoke, Create, Update, Delete, BulkUpdate or BulkDelete endpoints,
  and redirects are never followed.
- `solarwinds_mcp/guard.py` checks every statement before it leaves: one `SELECT`, no `;`, no comments,
  no verbs (`INSERT`, `UPDATE`, `DELETE`, `INVOKE`, `INTO`...), no `SELECT *`, and no entity, navigation
  property or column that holds credentials, settings, accounts or NCM device configurations
  (`Orion.Credential*`, `Orion.Accounts`, `*Settings`, `Cirrus.ConfigArchive`, `Community`, `*Password*`...).
  Caller queries get `TOP n` (at most `SOLARWINDS_QUERY_MAX_ROWS`).
- Answers are redacted by field name (`guard.redact`) and by value (`_compat.scrub`: config secrets,
  private keys, password hashes), and cut at `SOLARWINDS_QUERY_MAX_CHARS`.
- The read-only Orion account is the backstop.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SOLARWINDS_HOST` | | Main Orion server, without `https://` (`host:port` also works) |
| `SOLARWINDS_PORT` | 17774 | SWIS port |
| `SOLARWINDS_USERNAME`, `SOLARWINDS_PASSWORD` | | The read-only Orion account (HTTP Basic) |
| `SOLARWINDS_CA_BUNDLE` | system CAs | PEM that signs the SWIS certificate |
| `SOLARWINDS_VERIFY_TLS` | true | `false` only in a lab |
| `SOLARWINDS_TIMEOUT` | 120 | Seconds per request |
| `SOLARWINDS_QUERY_MAX_ROWS` | 5000 | Largest `TOP n` / `max_rows` |
| `SOLARWINDS_QUERY_MAX_CHARS` | 200000 | Answer size cap, in characters of JSON |

## Tests

Offline, with a fake SWIS: `python3 -m pytest tests/solarwinds` (contract suite `solarwinds`).
The contributor [ran the probe, all four tools and all nine skill recipes on SolarWinds Platform 2026.2.3](../../specs/229-solarwinds-readonly-mcp/live-results.md).
