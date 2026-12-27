# Edge Border hardening

Three production hardening items for the Catalyst Edge Border (spec 9000). All are code and unit tests only so far:
**none has been run against a real switch, a real TACACS+/RADIUS server, a real change-request system or a real SNMPv3 sender.**
See "What is verified" at the end.

| Item | Module | Switch |
|---|---|---|
| SNMPv3 authPriv trap/inform receiver | `mcp-servers/catalyst-edge-mcp/snmpv3.py` | opt-in manifest block `snmpv3` |
| TACACS+ / RADIUS dashboard sign-in | `auth_backends.py` | none |
| Production change-request hook | `cr_hook.py` + `change_engine.py` | none |

## 1. SNMPv3 traps (replaces SNMPv2c)

SNMPv2c is off by default. The trap listener (`SNMPTRAP_PORT`, default 162/udp) now speaks only SNMPv3 USM at **authPriv**:
HMAC-SHA-224/256/384/512 (RFC 7860) and AES-128-CFB (RFC 3826). MD5, SHA-1, DES, authNoPriv, noAuth, v1 and v2c are dropped
and counted (`rt.snmpv3.stats`), never answered, so there is no username or protocol oracle.

**Users** live in a private file in the app's data directory, never in the repo: `<NETCLAW_EDGE_DATA>/snmpv3-users.json`,
mode `0600` (a group- or world-readable file disables the listener, fail closed):

```json
{"users": [{"name": "netclaw", "auth_protocol": "sha256", "auth_password": "…8+ chars…",
            "priv_protocol": "aes128", "priv_password": "…8+ chars…", "engine_id": "optional hex pin"}]}
```

Deliver it the same way as `edge.env` (`scripts/catalyst_edge.py put`, then restart); do not put it in the running config.

**Engine IDs.** For traps the sender is the authoritative engine, so its engine ID is learned from the first message that
authenticates (keys are localized to it on the fly); set `engine_id` on a user to pin it to one switch. For informs the
receiver is authoritative: it answers an unauthenticated discovery request with a Report carrying its own engine ID, boots and
time, and answers the authenticated inform with a signed, encrypted Response. Its engine ID is RFC 3411 format 4 (text) from
`NETCLAW_EDGE_ID`; `snmpEngineBoots` is persisted in `snmpv3-engine.json` and incremented on every start.

**Replay and time.** After the digest verifies, a message is refused if its boots went backwards, its engine time is more than
150 s behind the estimate for that sender, or the same (user, engine, msgID, boots, time) was already seen.

**v2c escape hatch.** `NETCLAW_EDGE_SNMP_V2C=1` re-enables the old v2c parser, and only when there is no v3 users file. Do not use it on a managed network.

**Switch side** (manifest id `snmpv3`, never applied by default; `scripts/catalyst_edge.py install --with-snmpv3`, and `remove --with-snmpv3`):

```
snmp-server group NETCLAW-V3 v3 priv
snmp-server user netclaw NETCLAW-V3 v3 auth sha256 <SNMPV3_AUTH_PASSWORD> priv aes 128 <SNMPV3_PRIV_PASSWORD>
snmp-server enable traps snmp linkdown linkup
snmp-server host <app-ip> vrf Mgmt-vrf traps version 3 priv netclaw udp-port 162
! informs instead of traps (optional):  snmp-server host <app-ip> vrf Mgmt-vrf informs version 3 priv netclaw udp-port 162
```

The passwords come from `C9K_SNMPV3_AUTH_PASSWORD` and `C9K_SNMPV3_PRIV_PASSWORD` in the operator's private env at apply time
(the manifest only holds placeholders; weak or missing values abort). Removal lines are in the manifest. **The exact IOS XE
syntax (`auth sha256`, `priv aes 128`, `udp-port`) has not been checked on a live switch**; run `snmp-server user ? v3 auth ?` first.

## 2. TACACS+ and RADIUS sign-in

`NETCLAW_EDGE_AUTH` selects the credential check behind the existing dashboard sign-in; the rate limiter, sessions, audit and
role mapping are unchanged. **Privilege 15 is `approver`, 1 to 14 read-only, 0 refused.**

| Value | What happens |
|---|---|
| `local` (default) | Log in to the switch over SSH; the switch's own AAA decides (works with whatever AAA the switch uses). |
| `tacacs` | RFC 8907 straight from the app: authentication (ASCII login, or PAP with `NETCLAW_EDGE_TACACS_PAP=1`), then authorization for `priv-lvl`. |
| `radius` | RFC 2865 Access-Request with Message-Authenticator (RFC 3579). Privilege from Cisco-AVPair `shell:priv-lvl=N`, else Service-Type Administrative = 15, else 1. |

Settings (all in the app's private `edge.env`; nothing is ever read from the repo):

```
NETCLAW_EDGE_AUTH=tacacs|radius|local
NETCLAW_EDGE_TACACS_SERVERS="10.0.0.5 10.0.0.6:4949"     NETCLAW_EDGE_TACACS_SECRET=…   (or NETCLAW_EDGE_TACACS_SECRET_FILE, mode 600)
NETCLAW_EDGE_RADIUS_SERVERS="10.0.0.7 10.0.0.8:1812"     NETCLAW_EDGE_RADIUS_SECRET=…   (or NETCLAW_EDGE_RADIUS_SECRET_FILE)
NETCLAW_EDGE_AAA_TIMEOUT_S=3     NETCLAW_EDGE_AAA_SOURCE=<this app's address, sent as rem_addr / NAS-IP>
```

**Fail closed.** A bad `NETCLAW_EDGE_AUTH`, missing server list or missing secret stops the app at startup (it never falls back
to weaker auth). At run time, a timeout, refused connection, unauthentic reply (wrong response authenticator or
Message-Authenticator, mismatched TACACS+ session or sequence, unencrypted reply flag), malformed packet or any unexpected status
denies the login; an unreachable server set shows "authentication server is unreachable". TACACS+ "authenticated but authorization
failed" is a deny. An accepted login with no privilege attribute is read-only, never approver. Empty or control-character
credentials are rejected before they reach a protocol encoder. Servers are tried in order, with retries. Secrets and passwords
appear in no log, audit record or exception text.

Know the limits: TACACS+ obfuscation and the RADIUS User-Password hiding are MD5-based and not strong encryption. Keep both
on a private management network or inside a tunnel. TACACS+ uses one connection per exchange (no single-connect).

## 3. Production change-request hook

With `NETCLAW_EDGE_MODE=production` the engine refuses every write unless the hook is configured, and **before each apply** it
asks the CR system to approve that exact change. Lab mode never calls it. Proposing and approving stay local; rollback to the
snapshot is also local (restoring the pre-change state does not need a new CR).

```
NETCLAW_EDGE_CR_URL=https://cr.example.com/netclaw/approve    (https, port 443, no credentials in the URL)
NETCLAW_EDGE_CR_SECRET=…16+ bytes…   (or NETCLAW_EDGE_CR_SECRET_FILE, mode 600)     NETCLAW_EDGE_CR_TIMEOUT_S=10
NETCLAW_EDGE_CR_PROXY=http://127.0.0.1:3128    (default: the egress proxy on NETCLAW_EDGE_PROXY_PORT)
```

The call goes through the egress proxy, which is CONNECT-only, port 443 only and allow-listed at both ends: add the CR host to
`NETCLAW_EDGE_EGRESS_ALLOW` (and the workstation tunnel's allow list) or the call fails and the change is refused.

**Change hash** = SHA-256 of the canonical JSON of `operation`, `target`, `netconf`, `cli`, `expect_present`, `expect_absent`
(not the human diff). It is computed at propose time, shown as `change_hash` on the proposal, and recomputed at apply; if the stored
proposal was altered in between, the apply is refused.

**Request** (POST, JSON body: `edge_id`, `change_id`, `change_hash`, `operation`, `target`, `protected`, `operator`, `approver`,
`requested_by`, `diff`, `nonce`, `timestamp`), headers `X-NetClaw-Timestamp`, `X-NetClaw-Nonce`,
`X-NetClaw-Signature: sha256=HMAC-SHA256(secret, "<timestamp>.<nonce>." + body)`.

**Approval** is HTTP 200 whose JSON body has `"status": "approved"`, the same `change_hash` and the same `nonce`, optionally
`cr_id` and `expires_at` (epoch seconds), and the header `X-NetClaw-Response-Signature: sha256=HMAC-SHA256(secret, "resp.<nonce>." + raw body)`.
Everything else refuses and leaves the change in `approved` so it can be retried once the CR is approved: not configured or
bad URL/secret, proxy or network error, timeout, non-200 (redirects are not followed), oversized or malformed body, missing or wrong
signature, different hash or nonce (a replayed or other-change answer), status `denied`, `pending` or anything but exactly `approved`,
and an expired approval. The audit trail records `cr.approved` with the CR id and the first 24 hex characters of the hash (the audit
redactor blanks longer opaque strings), and `apply refused` with the reason code; the secret is never recorded.

## What is verified (and what is not)

Unit tests in `tests/catalyst_edge/` (`test_snmpv3.py`, `test_auth_backends.py`, `test_cr_hook.py`, `test_hardening_wiring.py`):

- SNMPv3: RFC 3414 appendix A.3 key-derivation vectors (MD5 and SHA-1 primitives); synthetic authPriv notifications built independently of
  the receiver (SHA-256/384/512 + AES-128), discovery, inform and signed Response, and every rejection path above.
- TACACS+ and RADIUS against in-process fake servers whose crypto is written independently of the client.
- CR hook against a fake approver, covering each fail-closed case, plus the engine integration.

Not verified: any real SNMPv3 sender (the digest/AES framing follows RFC 3414/3826/7860 but has never been fed by IOS XE or net-snmp;
there is no pysnmp in the Border's environment, so the USM code is a small purpose-built implementation using `cryptography`), the IOS XE
command syntax above, a real TACACS+ daemon (e.g. tac_plus/ISE) or RADIUS server (vendor attribute handling, single-connect, ASCII vs PAP
policy), a real ITSM webhook, and the egress allow-listing end to end. Treat the first live run of each as a test, not a deployment.
