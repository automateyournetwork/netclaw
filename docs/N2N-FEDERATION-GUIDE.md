# Federating with a NetClaw — onboarding guide

So you want to peer your NetClaw with someone else's (eN2N federation). This is
the short, current guide as of **feature 060 (Claw Certification)**: federation
is now **TLS-encrypted and certificate-authenticated by default**. Cleartext
peering is refused in production — you and your peer each need a claw credential
(one command) before the channel will open.

## 0. Prerequisites

- A running NetClaw with the mesh daemon (`netclaw-mesh.service`) up.
- A way to be reached: typically an ngrok TCP tunnel to your mesh port (the
  endpoint may change freely — identity does not depend on it).
- Your BGP identity `as<ASN>-<router-id>` (e.g. `as65001-4.4.4.4`).

## 1. Get a claw credential (once)

```bash
cd ~/netclaw && git pull && scripts/patch-claw-certs.sh
```

Fresh installs get this automatically (the `claw-certs` component). You now have
a pinned-model self-signed credential under `~/.openclaw/n2n/keys/` and secured
channels are enabled (`N2N_CERT_MODE`).

**Two trust models** — pick per what you have:

- **Pinned (default, no domain):** your key is pinned by the peer on first
  contact (trust-on-first-use), confirmed out of band — exactly like today's
  consent, plus cryptographic continuity after. Nothing else to set up.
- **Domain-verified (optional):** bind your identity to a DNS name you own so
  peers verify you against public trust (Let's Encrypt). Works behind changing
  tunnels — issuance is DNS-01, no inbound reachability, no A record. See §4.

## 2. Exchange identities out of band

Confirm with your peer, over a channel you trust (Slack/Signal/in person):

- each side's `as<ASN>-<router-id>`
- each side's reachable `host:port` (ngrok endpoint)
- (domain-verified only) each side's claw domain

This out-of-band confirmation is the trust root — the certificate then makes it
un-spoofable on the wire.

> **First-contact window (pinned model).** The pin is taken on the first
> possession-proven hello for a consented identity. Whoever completes that first
> hello is pinned; if it was not your peer, the real peer is refused with a
> *pinned key changed* alert — treat that alert as a possible impersonation and
> re-verify out of band. The domain-verified model has no such window; with the
> pinned model, keep it short by consenting only when the peer is about to dial,
> and run `N2N_CERT_MODE=enforce` so keyless (tier-0) claims are refused
> outright (security assessment NCA-2026-11-16, F-042).

## 3. Dial and federate

The lower-AS side dials; the higher-AS side waits for inbound. To dial a peer:

```bash
curl -s -X POST http://127.0.0.1:8179/n2n/connect -H 'Content-Type: application/json' \
  -d '{"peer":"as65007-7.7.7.7","host":"<their-host>","port":<their-port>,
       "display_name":"Nick"}'          # add "claw_domain":"..." if they are domain-verified
```

The channel upgrades to TLS, both sides prove key possession (channel-bound
signed nonce), and pin each other's key. Consent + per-peer authorization work
exactly as before — default-deny; grant tools/skills explicitly.

Verify:

```bash
curl -s http://127.0.0.1:8179/n2n/certs   | python3 -m json.tool   # trust model, fingerprint, expiry
curl -s http://127.0.0.1:8179/n2n/health  | python3 -m json.tool   # channel state
```

Both should show your peer `verified`. If a peer hasn't run §1, they're refused
with `peer requires certificate-secured federation — run scripts/patch-claw-certs.sh`;
send them this guide.

## 4. Optional: domain-verified identity

If you control a DNS name, bind your claw to it so peers validate you via public
trust. Provider-agnostic via `lego` (Cloudflare, Route53, GoDaddy, acme-dns
delegation). The full GoDaddy walkthrough (including the new-style Personal
Access Token path with NetClaw's exec hook) and the universal acme-dns fallback
are in [the reference-deployment quickstart](../specs/060-claw-cert-security/quickstart.md).
Short version:

```bash
# example: Cloudflare
#   ~/.openclaw/.env:
#     N2N_CLAW_DOMAIN=claw.yourdomain.com
#     N2N_ACME_DNS_PROVIDER=cloudflare
#     CLOUDFLARE_DNS_API_TOKEN=<zone-scoped token>
scripts/patch-claw-certs.sh --domain claw.yourdomain.com --dns-provider cloudflare
```

Certificates renew automatically at ~2/3 of lifetime with a dual-trust overlap —
no channel ever drops for expiry, nothing to remember.

## 5. Rotation, health, and what your peers see

- The HUD (and `/n2n/posture` → `channel_security`) shows every channel's trust
  model, credential fingerprint, days-to-expiry (amber <30, red <14), and
  renewal state; heartbeats keep this fresh between reconnects.
- If your pinned key ever changes outside a rotation window, peers refuse and
  flag you for out-of-band re-verification (this is the anti-impersonation
  guarantee working).

That's it. Pinned mode gets two claws federating securely in a couple of minutes
with no domain; domain-verified is a superset for operators who want public-trust
identity.

## 6. Wire hardening (feature 063)

A live two-operator packet capture confirmed the 060 channel is fully encrypted
with zero JSON-RPC leakage. Feature 063 hardens the four follow-ups that capture
surfaced. What it means for you as a peer:

- **Endpoint auto-persist (automatic, no config).** When you dial a peer and the
  authenticated channel comes up, that current address is remembered. After a
  restart or an ngrok address rotation the reconnect supervisor re-dials the
  *current* endpoint — **you no longer need to re-dial every time an address
  changes.** A failed dial never overwrites a known-good address.
- **Post-quantum posture (`N2N_PQ_MODE`).** Default `opportunistic`: your claw
  offers the X25519MLKEM768 hybrid where the stack supports it and accepts a
  classical fallback, so a channel gets PQ only when *both* peers can. The
  `/n2n/certs` and `/n2n/posture` views now show each channel's `tls_version`,
  `cipher`, `kex_group`, and `pq: available|unavailable` — honestly. **Real PQ and
  ECH need OpenSSL ≥ 3.5 / Python ≥ 3.13**; on the common Python-3.10/OpenSSL-3.0.2
  host `pq_available` is `false` and `kex_group` is unreadable — that is expected,
  not a fault. `N2N_PQ_MODE=require` fails fast at startup on a stack that can't do
  PQ rather than silently refusing every peer.
- **Mesh-layer TLS (P2, a coordinated flag day).** The BGP mesh/keepalive session
  that rides alongside NCFED can now be brought under NetClaw's own TLS + auth on
  untrusted paths, gated by the **same `N2N_CERT_MODE` flag** as the eN2N channel.
  This is a wire change for mesh peers — enable it on **all** mesh peers together,
  exactly like the 060 rollout; an un-upgraded mesh peer is refused with an
  actionable reason in `enforce` mode, never silently downgraded.
- **Accepted residuals (documented by design).** Two identity signals remain
  observable to a passive on-path observer and are accepted on purpose: (a) the
  13-byte NCFED preamble carries AS + router-id in the clear so the shared
  listening port can discriminate NCFED from BGP/NCTUN *before* TLS — structural,
  cannot move inside TLS without breaking port discrimination; (b) the TLS SNI
  carries the claw domain until an ECH-capable stack is available (an ECH-ready
  seam is in place and activates automatically once `ssl` exposes ECH). Both are
  reported in `/n2n/posture` so operators can see the exposure rather than assume
  it away.

### Dispatch overload and interrupted calls

Federation dispatch shares a process-wide admission limit of 64 active handlers
and 32 MiB of retained raw messages across connections. A peer that exceeds either
limit is disconnected before another handler is started. Existing authorized
handlers retain their slots until they finish, including after a disconnect;
reconnecting cannot reset that budget. This limit covers federation dispatch,
not all downstream provider workloads.

An RPC deadline covers both sending and waiting for a response. Timeout or
connection loss reports an unknown operation outcome and releases the local
pending call. It does not prove a remote write was cancelled. Check the actual
state before retrying a potentially completed write.

## 7. BGP mesh admission and transport hardening (spec 211)

These settings protect the BGP mesh session that carries routes and NCTUN tunnels. They are
separate from the NCFED channel above. Set them in the runtime `.env` that the mesh daemon reads
(`~/.openclaw/.env`), then restart `netclaw-mesh.service`.

| Setting | Default | Effect |
|---|---|---|
| `NETCLAW_MESH_OPEN` | `false` | `true` auto-accepts a BGP OPEN from **any** unconfigured AS (the pre-2.0 default). The daemon logs a startup warning. Leave it `false` and list your peers in `NETCLAW_BGP_PEERS`. The installers write the value explicitly, so an install that already set `true` keeps it |
| `NETCLAW_TUNNEL_ANY_SOURCE` | `false` | For legacy (pre-211) peers behind a relay only: accept an unauthenticated NCTUN claim from loopback or another source. Upgraded peers prove each claim with a session-keyed HMAC (capability 202) and never need this |
| `NETCLAW_MAX_TUNNELS` | `64` | Cap on concurrently held data-plane tunnels (TUN devices) |
| `NETCLAW_BGP_MAX_PREFIX_DEFAULT` | `0` (unlimited) | Max-prefix for peers without their own `max_prefix`, and for open-mesh sessions |
| `NETCLAW_BGP_MAX_PREFIX_RESTART` | `0` | Seconds an over-limit peer is refused before it may re-establish |
| `NETCLAW_BGP_MD5_<peer ip>` | unset | TCP-MD5 key for a literal-IP peer, `.` and `:` written as `_` (for example `NETCLAW_BGP_MD5_10_0_0_2`) |

Per-peer keys in a `NETCLAW_BGP_PEERS` entry (or a `POST /add_peer` body). All are optional;
leaving them out keeps the historical behaviour:

```json
[{"ip": "10.0.0.2", "as": 65002,
  "import_prefixes": ["10.50.0.0/16 le 24", {"prefix": "192.0.2.0/24"}],
  "max_prefix": 200, "max_prefix_restart": 300,
  "md5_password_env": "MESH_PEER_65002_MD5"}]
```

- **`import_prefixes`**: an allow-list, each entry `"PREFIX [ge N] [le M]"` or `{"prefix","ge","le"}`.
  Anything else from that peer is dropped before the Adj-RIB-In.
- **`max_prefix`**: when the peer exceeds it, the session is torn down with NOTIFICATION Cease,
  subcode 1 (RFC 4486), and its routes are discarded. `max_prefix_restart` sets the hold-down.
- **TCP-MD5 (RFC 2385)**: `md5_password_env` (preferred) names the variable that holds the key;
  `md5_password` puts the key inline (discouraged, it then lives in `NETCLAW_BGP_PEERS`). The key
  protects the listener and every outbound BGP, NCTUN and eN2N dial to that peer. **TCP-MD5 is
  Linux only and needs a literal peer IP.** If an MD5 key is configured on a platform without
  TCP-MD5 (macOS, or a kernel built without it), or for a `hostname` or `accept_any_source` peer,
  the daemon refuses to start and exits with status 2. It never falls back to an unsigned session.
  Remove the key for that peer to start it.
- A peer with `accept_any_source` matches by ASN only. The daemon logs "ASN matching is not
  authentication" for it; give such peers `import_prefixes` and `max_prefix`.
- TCP-AO and GTSM are not implemented. Relayed peers (ngrok) cannot use MD5 because the relay
  terminates TCP; rely on prefix limits, filters and NCFED's own authentication.

`./scripts/peering-setup.sh` asks for max-prefix and import prefixes when you add a peer and, on Linux,
for an MD5 key, which it writes to `NETCLAW_BGP_MD5_<ip>` in the private `.env`, never into the peer list.
