# Cluster A — BGP daemon / federation (`mcp-servers/protocol-mcp/**`)

Assessed at HEAD e26176c7 on branch `211-security-audit`. Live proof ran a real `bgp-daemon-v2.py` on
127.0.0.1 with a throwaway `HOME`/`OPENCLAW_STATE_DIR` under the session scratch directory (`NETCLAW_DRY_RUN=true`,
BGP 11179, API 18179, AS65100). The "before" run used a `git archive HEAD` copy. The "after" run used this working tree.
Transcripts:

- `../evidence/A-live-bgp-daemon.txt`: F-003, F-006, F-015 and F-053 against the real daemon, before and after.
  Also covers a configured-peer run and the `NETCLAW_MESH_OPEN=true` opt-in run.
- `../evidence/A-nctun-harness.txt`: F-006 and F-030. macOS will not open `utun` without root, so the takeover is
  shown on a real `BGPAgent` listener over loopback TCP with a fake TUN device. The harness source is included.

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-003 | High | FIXED | `bgp-daemon-v2.py:54-56` default `NETCLAW_MESH_OPEN=false` (old behaviour = explicit `true`, startup WARNING); `peering-setup.sh` prompt now defaults to "n"; `.env.example` documents it | `tests/n2n/test_211_mesh_tunnel.py`; `evidence/A-live-bgp-daemon.txt` (HEAD: AS65200 auto-accepted, 203.0.113.0/24 in Loc-RIB; after: rejected, Loc-RIB empty) |
| F-006 | High | FIXED (review round 2) | The claim must come from a lower AS whose session has exchanged OPENs (OpenConfirm or Established) **and advertised tunnel capability**. When both ends are upgraded, it is authenticated by **HMAC over the session's two OPEN nonces** (new capability 202) with an explicit ACK/NACK. Legacy peers: a direct, same-source, non-loopback claim only; loopback or relay needs the `NETCLAW_TUNNEL_ANY_SOURCE` opt-in and then never displaces a healthy tunnel | `test_211_mesh_tunnel.py` (17 tests); `evidence/A-live-bgp-daemon.txt` (two real daemons: the legitimate HMAC verifies, an attacker on the same 127.0.0.1 gets challenge→NACK); `evidence/A-nctun-harness.txt` |
| F-030 | Medium | FIXED | No TUN without an authorised claim. `TunnelManager` cap (`NETCLAW_MAX_TUNNELS`, 64) is **reserve-before-await** on both the accept and initiate paths | `test_tunnel_count_capped_and_reserved`, `test_concurrent_claims_respect_cap`; live: 50 unseen ASNs → 0 TUN opens (HEAD: 50) |
| F-015 | Medium | ALREADY-FIXED | none (spec 209 `daemon_api_auth.py`) | `bgp-daemon-v2.py:1859` key required before listen, `handle_http` gate; live: every unauthenticated or wrong-key call gets 401, browser gets 403 |
| F-053 | Low | ALREADY-FIXED | none (spec 209) | `daemon_api_auth.py:23-24,161`, `bgp-daemon-v2.py` header loop. Live: 845 KB header gets 431, 1 GB Content-Length gets 413 (or 401 unauthenticated), daemon still serves |
| F-029 | Medium | FIXED | `invocation.py` `handle_replicate_batch`: offset/limit must be real ints (offset ≥ 0, limit ≥ 1), else -32602. Limit clamped to `REPLICATE_MAX_PAGE=500` | `tests/n2n/test_211_federation_hardening.py` (clamp + 7 bad-paging cases) |
| F-042 | Low | ACCEPTED | doc note in `docs/N2N-FEDERATION-GUIDE.md` §2 | TOFU by design; key-change alert `service.py:409-413`; owner decision below |
| F-054 | Low | FIXED | `invocation.py` `_defenseclaw_inspect` denies on timeout or CLI error and kills a timed-out CLI. `controls.security_mode()` returns `unreadable` for a config that exists but cannot be parsed, and that is denied; posture stays not-enforced | `test_211_federation_hardening.py` (error, timeout, unreadable, absent=hobby) |
| F-063 | Low | FIXED | `server.py` `ospf_adjust_cost` refuses an interface other than the connector's, and a cost outside 1-65535 | `mcp-servers/protocol-mcp/tests/test_211_ospf_adjust_cost.py` |
| F-065 | Low | FIXED | `gait.py` `ensure_repo` creates the dir 0700 and the trail 0600, and tightens owned loose ones; `emit` appends with `O_NOFOLLOW`, 0600 | `test_211_federation_hardening.py` (umask 022 emit → 0700/0600; tighten 0755/0644) |
| F-067 | Low | FIXED | `inventory.py` `_assert_no_secrets` also refuses well-known credential formats in any advertised string | `test_211_federation_hardening.py` (6 formats blocked, 3 ordinary descriptions pass) |
| F-076 | Low | FALSE-POSITIVE | explicit parentheses + comment only (no behaviour change) | `protected_contract.py:131-141`; local display names are operator-chosen (`protected_owner.py:173`, `local_accounts.py:143,165`); `test_principal_grouping` |
| C#1 `_execution_permit` None | — | FALSE-POSITIVE | none | `hermes-hud-mcp/protected_agent.py:13,45,64`: a scoped agent with no permit fails in `__init__` (`check_receiver` → `'Bearer '+None` raises). Unscoped turns use the broker key by design (`federation_tools.py:29-30`) |
| C#2 record "failed" default | — | FALSE-POSITIVE | none | Candidate `hermes-hud-mcp/protected_agent.py:82-84` (cluster F component). n2n errors raise before this point (`hermes_runtime.py:25,30-32`); a non-object result is only a ledger label. Optional hardening is for F |
| C#6 requestId twice | — | FALSE-POSITIVE | none | `hermes-hud-mcp/federation_server.py:34` passes `requestId` as both request and idempotency nonce of `bridge.submit(conversation, request, nonce, …)` (`bridge.py:66`). Intentional; federation also needs a permit (`bridge.py:67`) |
| C#17 edge_service dict guard | — | FIXED | `ha/edge_service.py:24-27` non-object `challenge` → `device_ingress_mismatch` 403 instead of `AttributeError` | `test_211_federation_hardening.py::test_edge_dispatch_non_object_challenge_refused` |
| C#18 protected-inference TOCTOU | — | FALSE-POSITIVE | none | `protected_docker.py:905-913`: socket in a `private_directory` (0700), bind-mounted **readonly** at `/broker`. Nothing in the relay container can swap it after `trusted_socket()` |
| C#22 state-count check silent | — | FIXED | `scripts/patch-claw-certs.sh` `counts()`: absent DB = zeros (not created); DB opened `mode=ro`; unreadable or corrupt DB → stderr + exit 2 before any change (was `{}`=`{}` "state preserved") | `test_211_federation_hardening.py` (absent / tables / corrupt) |
| C#25 confirmAndResolve default | — | FALSE-POSITIVE (handed to F) | none | Dart, cluster F scope. `approval_confirmation.dart:23-45`: the `'biometric'` default applies only to the test `authenticate` seam; production uses `PersonConfirmer`. The method is audit-only (`protected_contract.py:98-100`) |

## Deployment defaults (FR-006)

The tables below were checked before changing any default.

| Install path | BGP bind | `NETCLAW_MESH_OPEN` | Daemon API key |
|--------------|----------|---------------------|----------------|
| Fresh install, no env (HEAD) | `0.0.0.0:1179` | **true** (code default) | auto-created `netclaw-federation/daemon-api.env`, 0600 (spec 209) |
| HA / registry (selected transport) | forced `127.0.0.1` (`bgp-daemon-v2.py:1812`) | as env | same |
| `scripts/lib/setup_risk.py:39`, `enterprise-setup.py:229`, `protected_role.py:184`, `labs/cloud/r20a/site.py:78` | `127.0.0.1` | explicit `false` | same |
| `scripts/peering-setup.sh` (mesh wizard) | `0.0.0.0` | explicit, from prompt | same |

Every installer path writes `NETCLAW_MESH_OPEN` explicitly, so the new code default only changes installs that never
set it. Those installs now refuse unconfigured ASes. Peers listed in `NETCLAW_BGP_PEERS` (including
`accept_any_source` mesh peers) are still accepted. Any deployment that wants open mesh sets
`NETCLAW_MESH_OPEN=true`; the daemon then logs a startup WARNING. `.env.example` documents the three new or changed
variables. The owner's exported live environment (`env_exported.unpacked/**`, not edited) already sets
`NETCLAW_MESH_OPEN='true'` explicitly, so it keeps its current behaviour.

---

## F-003 · Anyone can peer with BGP and inject routes — FIXED

**Report claim.** BGP binds `0.0.0.0:1179` and `NETCLAW_MESH_OPEN` defaults to true. Any host can OPEN with any AS
and inject prefixes.

**HEAD.** `bgp-daemon-v2.py:51,54` (old) has `BGP_LISTEN_HOST` default `0.0.0.0` and `MESH_OPEN` default `"true"`.
`agent.py:496-499` auto-creates a passive session for any unknown AS (`_auto_create_mesh_session`).

**Live proof (HEAD).** An OPEN from unconfigured AS65200 got OPEN and KEEPALIVE back, and the session reached
Established as `mesh-as65200`. An UPDATE for 203.0.113.0/24 then landed in Loc-RIB as best (`"best": true`,
AS path [65200]).

**Change.** The default is now `false`. The old behaviour is kept behind an explicit `NETCLAW_MESH_OPEN=true`, which
logs a WARNING naming the bind. The peering wizard prompt now reads "…from any unconfigured AS (unauthenticated)?"
and defaults to "n". `.env.example` documents the variable.

**Live proof (after).** The same OPEN is rejected ("No configured session for 127.0.0.1, rejecting"). The peers list
stays empty and Loc-RIB has no 203.0.113.0/24. With `NETCLAW_MESH_OPEN=true` the old behaviour returns (transcript
included).

**Residual, owner decision.** BGP itself is still unauthenticated. A peer configured with `accept_any_source`
(which the wizard writes for every remote peer) is matched by AS number alone. Anyone who knows that AS can take the
slot while the real peer is not connected. TCP-MD5/TCP-AO or an import prefix filter would close this; neither is
implemented. Both are protocol features beyond this spec. The routing port is documented as private
(`peering-setup.sh`: "Keep this routing port private").

## F-006 · 9-byte NCTUN header hijacks a peer's tunnel — FIXED (two rounds)

**Report claim.** `NCTUN` + 4-byte AS on port 1179 tears down the real peer's tunnel and binds a new TUN to the
attacker's socket.

**HEAD.** `agent.py:418-434` (old) handed any claimed AS to `accept_tunnel`. `_setup_tunnel` tore down the existing
tunnel first, then opened a TUN and enabled IP forwarding.

**Round 1 (superseded).** Required an Established session from the same source IP.

**Independent review of round 1 found three problems:**
1. Behind HA, registry or ngrok every source is 127.0.0.1, so the address check is a no-op. The session's tunnel
   capability was not checked either.
2. Refusals were silent, and the initiator could not detect a remote FIN, so it marked a dead tunnel `running` and
   later `initiate_tunnel` calls short-circuited.
3. The cap was check-then-await, and `initiate_tunnel` was uncapped.

**Round 2 (current).** `BGPAgent._authorize_tunnel_claim` (`agent.py`) works as follows.
- **Pre-checks.** The claimed AS must be lower than ours, and there must be a session with that AS that:
  - has exchanged OPENs (OpenConfirm or Established),
  - is on a live socket,
  - **advertised the tunnel capability** (`peer_tunnel_endpoint`).
- **Authenticated handshake.** Applies when both ends advertised the new capability `CAP_NETCLAW_TUNNEL_AUTH = 202`,
  which carries a fresh 16-byte nonce per OPEN (`session._send_open`).
  - The acceptor sends `0x02` + a 16-byte challenge.
  - The initiator answers `HMAC-SHA256(lowerAS_nonce‖higherAS_nonce, "NCTUN-AUTH-1"‖challenge‖initiator_as‖acceptor_as)`.
  - The acceptor checks it in constant time against every candidate session, then sends `0x01` ACK (written before
    any frame) or `0x00` NACK.
  - The key exists only at the two ends of that BGP session. An off-path attacker, including anyone reaching the
    daemon through a loopback relay, cannot answer.
  - An authenticated claim may replace a live tunnel; that is the session peer reconnecting.
- **Backward compatible.**
  - The handshake bytes are sent only when *both* sides advertised 202. A legacy peer never sees them, and a legacy
    BGP speaker ignores the unknown capability.
  - Legacy claims are accepted only when the claim's source equals the session's source and is **not loopback**
    (direct mode); such a claim may replace a live tunnel.
  - Loopback or other-source legacy claims need `NETCLAW_TUNNEL_ANY_SOURCE=true` (relay opt-in, documented in
    `.env.example` and the daemon). Those never displace a healthy tunnel unless the session was re-established.
- **Initiator** (`TunnelManager.initiate_tunnel`):
  - v2: requires the explicit ACK. NACK or EOF counts as failure and is retried.
  - Legacy: a remote FIN during the 0.5 s pause (`reader.at_eof()`) counts as refusal.
  - The "already active" short-circuit now uses `_healthy()` (both forwarders alive, socket open) instead of
    `running`, so a dead tunnel is rebuilt.
- **OpenConfirm counts as authorising.** Live, the passive mesh side sits in OpenConfirm while the initiator is
  already Established and dialling. This is pre-existing FSM timing, identical on HEAD (`A-live-bgp-daemon.txt`).
  Requiring Established would have regressed tunnel bring-up: the initiator gives up after 3 × 10 s. Both nonces and
  the capability are known once OPENs are exchanged.

**Live proof.** Two real daemons over loopback, as behind a relay: A = AS65050 initiator, B = AS65100 acceptor.
- **HEAD:** an attacker claim for AS65050 and 50 unseen ASNs all reached "Accepting tunnel" and a TUN open.
- **After:** B received capabilities `[…, 201, 202]`.
  - A's HMAC verified and B reached "Accepting tunnel". The TUN open fails only for lack of root, so B NACKs and A logs
    "refused by remote" (no dead `running` tunnel).
  - The attacker on the same 127.0.0.1 got the challenge, then NACK ("bad proof").
  - The 50 unseen ASNs were refused before any TUN work.
- The unit-level harness (fake TUN) shows HEAD rebinding the tunnel to the attacker; after the fix it is refused and
  the legitimate tunnel is kept.
- `test_211_mesh_tunnel.py` runs the full v2 handshake over TCP:
  - ACK, with both ends bound;
  - a wrong key gets NACK and no TUN;
  - the preamble alone gets challenge then NACK;
  - legacy FIN detection;
  - a dead tunnel does not short-circuit initiation;
  - replacement rules;
  - a fresh nonce on every OPEN.

**Residual.** BGP itself is cleartext. An on-path attacker who can read the OPENs can derive the key, but that
attacker can already hijack the TCP session.

## F-030 · TUN / descriptor exhaustion by new ASNs — FIXED

**HEAD.** 50 claims with unseen ASNs opened 50 TUN devices (harness and live).

**Change.** No TUN without an authorised claim (F-006). `TunnelManager._reserve()` reserves a slot synchronously
(`len(tunnels)+len(reserved) < max_tunnels`) before any await, on both `accept_tunnel` and `initiate_tunnel`, and
releases it in `finally`. The cap is `NETCLAW_MAX_TUNNELS` (default 64).

**After.** 0 TUN opens from the 50 claims. `test_concurrent_claims_respect_cap`: 5 concurrent claims with slow
setup and a cap of 2 → exactly 2 bound. `initiate_tunnel` at the cap returns False without dialling.

## F-015 · Unauthenticated localhost daemon API — ALREADY-FIXED

**HEAD.** Spec 209 FR-001 (`bgp/federation/daemon_api_auth.py`):
- `main()` refuses to start without a safe owner-private key (`bgp-daemon-v2.py:1857-1862`). The key file is created
  on first start in **every** install mode (`daemon_api_auth.ensure`).
- `handle_http` runs `check_headers` before any route: Host pin, browser headers refused, constant-time key compare.

**Live.** With no key, `POST /inject`, `/add_peer`, `/n2n/enroll/token`, `/n2n/trust` and `GET /rib` all return 401.
A wrong key returns 401, and a browser `Origin` with the right key returns 403. The prefix was not injected.

## F-053 · Unbounded header / body buffering — ALREADY-FIXED

**HEAD.**
- `handle_http` stops reading headers past `MAX_HEADER_BYTES` (64 KiB, checked before each 64 KiB read, so at most
  about 128 KiB is buffered) and returns 431.
- `check_headers` rejects `Content-Length > MAX_BODY` (4 MiB) with 413 before reading the body. It also rejects any
  body length before authentication (401 first).

**Live.** An 845 KB header with no terminator got 431 and the daemon closed the socket. A 1 GB Content-Length got
413 with the key and 401 without it. `/status` still answered 200 afterwards.

## F-029 · Unbounded `replicate_batch` page — FIXED

**HEAD.** `invocation.py:550-551` (old) used `int(params.get("offset"))` and `int(params.get("limit"))` straight into
`get_chunks_page`. A `knowledge_replica` grant holder could ask for `limit=2147483647`.

**Change.**
- offset and limit must be real `int`s (bools, floats and strings are refused), with offset ≥ 0 and limit ≥ 1;
  anything else gets -32602.
- limit is clamped to `REPLICATE_MAX_PAGE` (500). Our own client asks for `N2N_REPLICATION_BATCH_SIZE` (default 200)
  and advances by what it received (`replication.py:144-163`), so clamping is transparent to it.

## F-042 · TOFU first-contact impersonation — ACCEPTED

**HEAD.** It works as the report describes. `risk.py:315-329` `check_peer_pin` pins the first possession-proven
cert for a consented identity. The precondition is local consent: `accept_channel` closes strangers.

`N2N_CERT_MODE=enforce` does **not** close this window. It only refuses keyless tier-0 peers, and an attacker can
present a key of their own.

If an attacker wins the race, the legitimate peer is refused with a pin mismatch. That raises
`notify_key_change` (`service.py:409-413`), so the attack is noisy, not silent.

**Why ACCEPTED.** This is the documented pinned trust model ("pinned by the peer on first contact … confirmed out of
band", `docs/N2N-FEDERATION-GUIDE.md`). There are two real fixes:
- domain-verified trust, which exists today and has no window;
- an out-of-band fingerprint carried in the consent step, which would be a protocol and UX change.

A doc note now explains the window and the alert.

**Owner decision.** Should consent (`/n2n/consent`) accept an optional expected key fingerprint that pre-pins the
peer?

## F-054 · DefenseClaw block-list check fails open — FIXED

**HEAD.** `invocation.py:86-101` (old) returned `True` on timeout or any exception other than `FileNotFoundError`.
`controls.security_mode()` returned `hobby` for an unreadable config, which skipped the check entirely.

**Change.**
- A timeout or error now denies, and a timed-out CLI is killed.
- `security_mode()` still returns `hobby` for an **absent** config (installs without DefenseClaw are unchanged).
  It now returns `unreadable`, with a WARNING, for a config that exists but cannot be parsed. `_defenseclaw_inspect`
  denies in that case.
- `require_defenseclaw_mode()` now reports `security.mode is 'unreadable'`, so posture is honestly not-enforced.

## F-063 · `ospf_adjust_cost` ignores the interface — FIXED

**HEAD.** `server.py:341-342` (old) called `adjust_interface_cost(cost=cost)` and stamped the caller's interface name
on the result.

**Change.** Any `interface` other than the connector's configured one is refused (`get_interface_info()["interface_name"]`),
and so is a cost outside 1-65535. The result reports the real interface.

**Test.** `mcp-servers/protocol-mcp/tests/test_211_ospf_adjust_cost.py` (first-party-mcp suite).

## F-065 · GAIT trail umask permissions — FIXED

**HEAD.** Spec 209's `_audit_lock` creates a **new** gait dir 0700 on the `emit()` path. However, `ensure_repo`
(`gait.py:76,91` old) used a default-umask `mkdir`, and `trail.write_text` created the trail 0644. Any reader that
called `ensure_repo` first (`recent()`, posture probes) therefore created a 0755/0644 trail. Nothing ever tightened it.

**Change.**
- `ensure_repo` creates the dir with `mode=0o700` and the trail with `O_NOFOLLOW`, 0600.
- `_owner_private()` tightens an existing owned dir or trail; it never loosens and never follows a symlink.
- `_emit_unlocked` appends through `os.open(..., O_APPEND|O_NOFOLLOW, 0o600)`.

**Tests.** Under umask 022 the trail ends 0700/0600; a pre-existing 0755/0644 trail is tightened.

## F-067 · Inventory secret guard misses literal credentials — FIXED

**HEAD.** `inventory.py:363-409` only compares against values of secret-named env/.env keys.

**Change.** `_assert_no_secrets` also matches each advertised string against well-known credential formats:
- private-key PEM headers;
- AWS `AKIA`/`ASIA`;
- GitHub `gh*_` and `github_pat_`; GitLab `glpat-`;
- Slack `xox*-`;
- Anthropic/OpenAI `sk-`;
- Google `AIza`;
- three-part JWTs.

The patterns are format-specific with no entropy heuristic, so ordinary descriptions pass (tested). A hit aborts
the build (fail closed), the same as the existing env-value guard.

## F-076 · Operator precedence in `validate_principal` — FALSE-POSITIVE

`A and B or C and D and E or F and G and H` parses as `(A∧B) ∨ (C∧D∧E) ∨ (F∧G∧H)`, which is the intended rule.
Local principals (issuer `local`) carry the account's own display name:
- `protected_owner.init(display_name)` (`protected_owner.py:173`);
- `local_accounts.py:143,165` (`row['display']`).

So there is no "canonical owner label" to enforce. Only open-lab and device-key have fixed labels, and those are
enforced. The subject UUID, issuer and roles are still checked. Explicit parentheses and a comment were added for
readability; `test_principal_grouping` pins the semantics, and it passes on HEAD and after.

## Appendix C

- **#1 `_execution_permit`** (`hermes-hud-mcp/protected_agent.py:13`) — FALSE-POSITIVE.
  - When the execution scope is set, `__init__` calls `_receiver_check()` → `check_receiver(..., permit=None)`, and
    `'Bearer '+None` raises. Construction fails closed.
  - When scope is None (an interactive owner turn), `invoke_operator` uses the broker key route `/operator`
    (`federation_tools.py:29-30`) by design.
  - A cleaner `HudError('owner_invalid')` for a scope without a permit would be cosmetic. It is not edited here
    because cluster F owns `hermes-hud-mcp`.
- **#2 federation record "failed"** — FALSE-POSITIVE.
  - The only match is `protected_agent.py:82-84`: `failed=False` when a tool result is not a JSON object. It is not
    present in protocol-mcp at HEAD or at 726038b6 (`git grep`).
  - n2n federation errors never reach it: `call_stdio` raises `Refused` on `is_error` or an `error` object
    (`hermes_runtime.py:25,30-32`).
  - For other tools it is only the ledger's status label; the raw text is stored with it. F may harden it if wanted.
- **#6 requestId twice** (`federation_server.py:34`) — FALSE-POSITIVE. The positional arguments are `(conversation,
  request, nonce, …)` (`bridge.py:66`). Federation submissions are idempotent per requestId by design, and
  `bridge.py:67` additionally requires scope and permit.
- **#17** — FIXED (see table).
- **#18 `scripts/protected-inference.py`** — FALSE-POSITIVE.
  - `trusted_socket()` validates once and every request reconnects by path, but the path cannot be swapped:
    `protected_docker.py:905-913` binds the socket inside a `private_directory()` (0700) and mounts it
    `type=bind,…,dst=/broker,readonly`.
  - Only the owning host user can replace it, and that user already holds the broker.
- **#22** — FIXED (see table). The live effect at HEAD: a corrupt `federation.db` printed `{}` before and after, and
  the script reported "state preserved". `sqlite3.connect()` would also have **created** an empty DB at a missing
  path.
- **#25 `confirmAndResolve`** — FALSE-POSITIVE, handed to cluster F for the record (Dart, F scope).
  - `approval_confirmation.dart:28` `confirmationMethod='biometric'` is used only with the test `authenticate` seam;
    production calls `PersonConfirmer.confirm()`, which reports the method actually used.
  - The value is client-asserted and audit-only, "never used for authorization" (`protected_contract.py:98-100`).

## Tests run

| Suite / file | Result |
|--------------|--------|
| `tests/n2n/test_211_mesh_tunnel.py` | 17 passed after review round 2 (round-1 version: 7 of 9 failed on a HEAD copy) |
| `tests/n2n/test_211_federation_hardening.py` | 28 passed (22 fail on a HEAD copy; `test_principal_grouping` passes on both, by design) |
| `mcp-servers/protocol-mcp/tests/test_211_ospf_adjust_cost.py` | 6 passed |
| `run-contract-tests.py --suite first-party-mcp --prepare` | PASS (both rounds) |
| `run-contract-tests.py --suite n2n --prepare` | PASS (778 s round 1; 500 s after review round 2) |

## Requests for cluster G

None. No dependency pin changes were needed.

## F-003 residual: BGP transport authentication (owner decision 2026-12-10)

The owner asked for the residual to be addressed "the best you can inside the NCFED protocol draft".

- **Draft** (`docs/ietf/draft-capobianco-ncfed-00.md`, edited in place because -00 is not yet uploaded):
  - new section 15 specifies capability 202, the NCTUN v2 claim/challenge/ACK-NACK exchange, the key derivation and
    HMAC input, the authorising session states, the legacy fallback and the atomic tunnel bound;
  - new section 17.2, BGP transport authentication: ASN-only matching is not authentication; TCP-AO (RFC 5925)
    SHOULD be used, TCP-MD5 (RFC 2385) as fallback, never a silent unauthenticated fallback; GTSM (RFC 5082) for
    adjacent peers; per-peer import filters and max-prefix with Cease/1 (RFC 4486, RFC 7454) MUST be provided; open
    mesh MUST be off by default. It states that the 202 nonces travel in cleartext OPENs, so the claim binding stops
    only off-path attackers;
  - IANA: codes 200-202 are in the First Come First Served range (RFC 8810 retired the private-use range), not
    private use. Owner decision 2026-12-11: no registration; the draft requests no IANA action and states the collision risk.
- **Daemon (opt-in; no behaviour change when unset)**: `bgp/transport_security.py` plus `session.py`, `agent.py`,
  `speaker.py`, `tunnel.py`, `federation/service.py`, `bgp-daemon-v2.py`:
  - per-peer `import_prefixes` (with ge/le) and `max_prefix` (Cease/1, routes discarded, `max_prefix_restart`
    hold-down), plus `NETCLAW_BGP_MAX_PREFIX_DEFAULT` that also covers open-mesh peers;
  - TCP-MD5 per peer (`md5_password_env`, `md5_password`, `NETCLAW_BGP_MD5_<ip>`), Linux only, on the listener and
    on every outbound BGP, NCTUN and eN2N dial to that peer. Where the kernel lacks it, or the peer is `hostname` /
    `accept_any_source`, the daemon refuses to start (exit 2) rather than run unsigned;
  - every `accept_any_source` peer logs "ASN matching is not authentication"; the wizard asks for max-prefix,
    import prefixes and an MD5 key.
- **Live proof** (stock Debian 6.1 kernel with `CONFIG_TCP_MD5SIG=y` under QEMU, two unmodified daemons in separate
  network namespaces): no keys → Established; matching keys → Established, SYN/SYN-ACK carry the MD5 option;
  mismatched key → never Established, `TcpExtTCPMD5Failure` 0→5; key missing on either side → never Established
  (`TCPMD5NotFound` / `TCPMD5Unexpected` 0→5). On macOS and on a kernel without MD5, the daemon exits 2.
- **Tests**: `tests/n2n/test_211_transport_auth.py` (28 cases, including a real loopback session torn down with
  Cease/1 on max-prefix); n2n and first-party-mcp suites pass.
- **Not implemented**: TCP-AO and GTSM (no portable Python TCP-AO API; Linux TCP-AO needs kernel 6.7+). Relayed peers
  cannot use MD5 because the relay terminates TCP; they rely on prefix limits, filters and the underlay.

Evidence: `../evidence/A-transport-auth.txt`.
