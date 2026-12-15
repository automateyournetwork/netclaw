# Live results: SolarWinds Orion MCP (spec 229)

Date: 2026-12-15. Branch `227-solarwinds-readonly-mcp` at `bfc1fc41` (before the rebase onto 2.1.5 and the renumbering to spec 229; see [verification](verification.md) for subsequent offline checks and changes).
Product: SolarWinds Platform 2026.2.3.6019 (a release line listed in `TESTED_ON`), SWIS JSON API on port 17774.
Client: Linux x86_64 container, Python 3.12.16, fastmcp 4.1.2, mcp 2.3.0, requests 2.34.2, urllib3 2.8.1.
Account: a local Orion account with read rights and no administrator rights (written without a domain).

Read-only run: only SWQL `SELECT` statements were sent. Nothing was acknowledged, unmanaged or changed.
No site names, addresses, captions or messages are recorded here; inputs are shown as placeholders.

## Offline suite

`python -m pytest -q tests/solarwinds`: **42 passed** before any change; **49 passed** after the fix
below (7 new tests).

## First probe run: TLS failure

With `SOLARWINDS_CA_BUNDLE` set to the certificate exported from the SWIS port, as the README
instructs, every probe check failed in 4 to 8 ms with
`TLS error talking to SolarWinds (<host>); check SOLARWINDS_CA_BUNDLE: SSLError`. No request reached
SWIS and no credentials were sent.

Cause: the certificate SWIS installed for itself here is self-signed with `CN=SolarWinds-Orion`, no
subject alternative name, a 1024-bit RSA key and a SHA-1 signature. OpenSSL 3 at its default security
level rejects it (`EE certificate key too weak`), and with no host name in it the name check could
not pass either. This is the certificate the product generates, not a setting of this site, so the
documented setup could not work. `SOLARWINDS_VERIFY_TLS=false` was not used. See "Fixes made".

## Probe after the fix (`python3 mcp-servers/solarwinds-mcp/probe.py`)

Exit code 0, 8 SWIS calls, `tls_verified: true`, no notes.

| Check | Result | Time | Counts |
|---|---|---|---|
| `swis` (login, node count) | PASS | 310 ms | about 1,000 nodes visible |
| Platform version (`Orion.Engines`) | PASS | | 2026.2.3.6019, `tested: true` |
| `metadata` (`Metadata.Entity`) | PASS | 268 ms | |
| `interfaces` (`Orion.NPM.Interfaces`) | PASS | 256 ms | |
| `traffic` (`Orion.NPM.InterfaceTraffic`) | PASS | 258 ms | |
| `events` (`Orion.Events`) | PASS | 306 ms | |
| `alerts` (`Orion.AlertActive`) | PASS | 252 ms | |
| `response_time` (`Orion.ResponseTime`) | PASS | 276 ms | |

The probe marked all 4 tools as usable. With a different certificate in `SOLARWINDS_CA_BUNDLE` (a CA
that did not issue the SWIS certificate) the probe still fails with the same TLS error, as it must.

## Tools through the MCP server (stdio, `fastmcp.Client`)

The handshake listed 4 tools. The password was searched for in the text of every answer: **not found
in any**.

| Tool | Arguments | Result | Time | Rows |
|---|---|---|---|---|
| `solarwinds_health` | none | PASS | 0.29 s | status `ok`, about 1,000 nodes, `tls_verified` true |
| `solarwinds_list_entities` | contains="Interface" | PASS | 0.28 s | 49 entities |
| `solarwinds_describe_entity` | name="Orion.Nodes" | PASS | 0.36 s | 277 properties |
| `solarwinds_query` | one interface by `@id` (to get a real `InterfaceID` and `NodeID`) | PASS | 0.26 s | 1 |

## SWQL recipes of `workspace/skills/solarwinds-npm-ops/SKILL.md`

Each recipe was run unchanged with `solarwinds_query`. `@id` and `@node` were a real interface and its
node; `@start` and `@end` were a one-hour window ending an hour before the run (UTC).

| # | Recipe | Result | Time | Rows | Recipe changed? |
|---|---|---|---|---|---|
| 1 | Nodes not up | PASS | 0.25 s | under 100 | No |
| 2 | Active alerts, newest first | PASS | 0.32 s | 100 (the recipe's `TOP 100`) | No |
| 3 | Busiest interfaces now | PASS | 0.29 s | 20 (`TOP 20`) | No |
| 4 | Interfaces with errors or discards today | PASS | 0.26 s | 50 (`TOP 50`) | No |
| 5 | Interface down while admin up | PASS | 0.28 s | 100 (`TOP 100`) | No |
| 6 | Traffic history of one interface (`@id`) | PASS | 0.27 s | 147 | No |
| 7 | Response time and loss of one node (`@node`) | PASS | 0.32 s | 361 | No |
| 8 | Event log around an incident (`@start`, `@end`) | PASS | 0.27 s | 26 | No |
| 9 | Inventory by vendor and OS version | PASS | 0.26 s | 100 | No |

Every entity and column name in the nine recipes resolves on this release. `SKILL.md` was not changed.

## Refused queries

All four were refused by the guard before any request was sent (0.00 s each, returned as tool errors).

| Query | Result | Refusal |
|---|---|---|
| `SELECT TOP 1 Community FROM Orion.Nodes` | refused | `'Community' names credentials or settings that are not readable through this server` |
| `SELECT * FROM Orion.Nodes` | refused | `SELECT * is not allowed; name the columns you need` |
| `UPDATE Orion.Nodes SET Caption = 'x'` | refused | `only a SELECT statement is allowed` |
| `SELECT TOP 1 Config FROM Cirrus.ConfigArchive` | refused | `'Config' names credentials or settings that are not readable through this server` |

`Orion.Nodes` does have a `Community` column on this release, so the refusal is what keeps it out.

## Observations (no change made)

- Recipe 1 returned nodes with `Status` 2, 3, 12 and 14. The legend in `SKILL.md` lists 1, 2, 3 and 14;
  12 is Unreachable. The `StatusDescription` column the recipe selects carries the text, so answers
  are still right.
- Recipe 1 filters on `Unmanaged`; the property is spelled `UnManaged` in the metadata of this
  release. SWQL names are not case-sensitive, so the recipe works as written.
- Recipes 2 to 5 returned exactly their own `TOP n`, and the answer says `truncated: false`:
  `truncated` reports the server's `max_rows` cap, not a `TOP n` written in the query. A reader of
  those recipes should treat a full `TOP n` as "there may be more".
- The account used has no IPAM role. Nothing in the recipes needs one.

## Fixes made

1. **`solarwinds_mcp/swis.py`: pin the SWIS certificate when it is in the CA bundle.** Why: the
   certificate SWIS generates cannot pass ordinary verification (no host name, weak key; see "First
   probe run"), so following the README ended in a TLS error and the only way on was
   `SOLARWINDS_VERIFY_TLS=false`. Now, when verification against `SOLARWINDS_CA_BUNDLE` fails, the
   client reads the certificate the server presents (an unverified handshake that sends nothing
   else) and, only if it is byte for byte one of the certificates in the bundle, mounts an adapter
   that requires that SHA-256 fingerprint on every connection, then retries once. A certificate that
   is not in the bundle fails exactly as before; nothing changes when the bundle is empty, unreadable
   or holds a CA that verifies normally; the password is never sent on a connection that failed. No
   new setting.
2. **`tests/solarwinds/test_solarwinds_mcp.py`: 7 offline tests** (`PinningTests`) for the above:
   fingerprints of a bundle, pin and retry, another certificate still refused with no retry, no pin
   without a readable bundle, no second pin after a later failure, the adapter passing the fingerprint
   to urllib3, and reading the presented certificate.
3. **`mcp-servers/solarwinds-mcp/README.md`:** one paragraph on the behaviour.

For review: a site that wants ordinary verification can still replace the SWIS certificate with one
issued by its own CA and point `SOLARWINDS_CA_BUNDLE` at that CA; the pin is never used then.
