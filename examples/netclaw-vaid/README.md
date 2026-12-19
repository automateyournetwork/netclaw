# NetClaw + VAID: carrying Border authority past NetClaw's edge

A runnable example built for [John Capobianco](https://www.linkedin.com/) (Head of
AI and DevRel, Itential), who asked publicly for exactly this: an engineer
delegates a specific change to an agent, the agent delegates to a sub-agent, the
original authority is revoked before execution, and an independent auditor
verifies offline.

[NetClaw](https://github.com/automateyournetwork/netclaw) (Apache-2.0) already
does most of that *inside its own federation*: it attenuates each delegation hop
(`parent_sha256`) and can revoke within its own members. What it has no way to do
is hand that authority to a peer that does not run NetClaw at all. **That is the
one thing this example adds** — carrying a real NetClaw Border assertion's
authority past NetClaw's own edge, to an independently operated MCP server that
holds only public keys.

> **In NetClaw (spec 237, 2.1.14).** Adapted from
> [`solara-associates/vaid` `examples/netclaw-vaid`](https://github.com/solara-associates/vaid/tree/main/examples/netclaw-vaid)
> (Apache-2.0, see `NOTICE`). It is an optional example. It is not wired into the
> Border, adds no protocol change, and no NetClaw install step runs it. Changes from upstream:
> it imports this repository's code instead of cloning a pinned commit, and the server-side
> decision is in `gate.py`, which fails closed, verifies the whole chain and checks revocation on
> every link (tests in `tests/`). The sections below are upstream's text; where they mention a pinned commit
> or `netclaw_checkout.py` cloning, read "this repository".

## The sequence

```mermaid
sequenceDiagram
    participant B as NetClaw Border
    participant A as Adapter (this example)
    participant Agent as Agent (root VAID)
    participant Sub as Sub-agent (child VAID)
    participant MCP as Independent MCP server<br/>(no NetClaw, public keys only)
    participant Aud as Offline auditor<br/>(no network, no keys)

    B->>A: real, signed netclaw.named.assertion.v1<br/>(diagnose / subnet_calculator / one CIDR)
    A->>A: verify (NetClaw's own P-256 check)
    A->>Agent: mint root VAID<br/>scope <= assertion, expiry <= assertion.expires_ms
    Agent->>Sub: mint_child — narrower scope, same binding
    Sub--xAgent: widen attempt refused (mint_child denies)
    Sub->>MCP: present child VAID + root for chain
    MCP->>MCP: verify_chain (offline) + live revocation check
    MCP-->>Sub: allowed
    Agent--xAgent: root VAID revoked
    Sub->>MCP: next request
    MCP->>MCP: revocation check now REVOKED
    MCP-->>Sub: refused at its next check
    Agent->>Aud: export audit bundle
    Aud->>Aud: verify chain, scope/cap narrowing,<br/>expiry, Border-assertion binding
    Aud-->>Agent: proved X, could NOT prove revocation
```

## Run it

```bash
cd examples/netclaw-vaid
python -m pip install vaid-mint==0.12.0 vaid-pop==0.3.0 cryptography pytest
python run.py
python -m pytest tests
python auditor.py netclaw_vaid_audit_bundle.json
```

The VAID versions are the ones this example was tested with. Inside this
repository the example imports NetClaw's own in-tree code (no clone, no cache), so
it calls the real `sign`/`verify` directly; nothing here reimplements NetClaw's
canonicalization or signing. Set `NETCLAW_ROOT` to use another checkout. See
`netclaw_checkout.py`.

## What this proves

- **A real NetClaw Border assertion.** Every byte of the envelope in Step 1 is
  produced and signed by NetClaw's own
  `bgp/federation/protected_contract.py:sign()` at the pinned commit — ECDSA
  P-256-SHA256 over a domain-separated, canonicalized payload. This example
  never reimplements NetClaw's format.
- **A VAID genuinely bound to that assertion.** The root VAID's scope is a
  direct projection of the assertion's own `resources`, its expiry is clamped
  to the assertion's `expires_ms` (<=60s), and the assertion's NetClaw-computed
  SHA-256 is carried in the VAID's signed `capability_set`. An independent
  auditor recomputes that same digest with NetClaw's own `sha256()` and
  compares it — the binding is to this exact assertion, not a claim about one.
- **Attenuation past NetClaw's edge.** The sub-agent's VAID is strictly
  narrower than the agent's (fewer `scope_boundary` entries), and an attempt to
  widen it back is refused by VAID's own `mint_child` — the same attenuation
  rule NetClaw enforces inside its own federation, now enforced by a party
  that never ran NetClaw's code.
- **Verification with no cooperation from NetClaw or the mint.** The
  independently operated MCP server in Step 4 verifies the sub-agent's chain
  with nothing but the issuer's PUBLIC kernel key (`verify_chain`) — it never
  runs NetClaw and never holds a private key.
- **Revocation propagates without enumeration.** Revoking the root (Step 5)
  revokes every VAID attenuated from it; the sub-agent's child is never
  revoked directly.

## What this does NOT prove

- **Offline-provable revocation.** VAID's `RevocationCheck` seam
  (`docs/spec/revocation.md` R.4) is pluggable and is consulted **live** at
  verification time. Only its default, the reference issuer's in-memory
  revocation list used here, is non-durable. There is no signed or exportable
  revocation state for an offline party to check. The independently operated MCP
  server in Step 4/6 can check revocation only because it holds a live
  connection to the issuer's revocation status — the same thing a CRL/OCSP
  check is for an X.509 certificate. The standalone auditor in Step 7 has
  neither network nor that connection, and says so plainly rather than
  claiming a verdict it cannot reach: a `ChainVerification.ATTENUATED` result
  means *genuinely issued and contained*, not *currently unrevoked*.
- **"Refused instantly."** The sub-agent's VAID does not change when the root
  is revoked — it is refused **at its next check**, by the next party that
  consults revocation. A request already in flight at the moment of revocation
  is not interrupted.
- **A "specific change."** John's prompt describes delegating a *change*.
  NetClaw's named-execution path admits exactly one operation today —
  `diagnose` on `subnet_calculator`, read-only
  (`bgp/federation/named_delegation.py`, gated by
  `NETCLAW_R17_NAMED_EXECUTION`). This example uses that real path as its main
  scenario rather than inventing a write path NetClaw does not support. Any
  change-shaped variant is explicitly out of scope here and is never presented
  as NetClaw behaviour.
- **A VAID protocol change.** The binding to the assertion's digest is carried
  in `capability_set` — an ordinary string, inside the VAID's existing signed
  bytes — because VAID has no dedicated field for an externally-produced
  digest today. See "API note" below.

## Attribution

NetClaw is [github.com/automateyournetwork/netclaw](https://github.com/automateyournetwork/netclaw),
licensed Apache-2.0, pinned here to commit
`8ea69773214946702dbad7c20e22e6641bd04abc`. This example calls, unmodified:

- `mcp-servers/protocol-mcp/bgp/federation/protected_contract.py` — `sign`,
  `verify`, `encode`, `sha256`, `key_id`
- `mcp-servers/protocol-mcp/bgp/federation/named_delegation.py` — the
  `netclaw.named.assertion.v1` schema (`validate_wire`, `ASSERTION`, `TOOL`,
  `TTL_MS`)

Nothing in NetClaw is modified, vendored into this repository, or redistributed;
`netclaw_checkout.py` fetches the pinned commit at build/test time, the same as
any other pinned dependency.

## API note (not a defect — reported, not fixed here)

`vaid_mint.mint.MintService.mint_root()` has no `not_after` parameter, so it
cannot bind a root VAID's expiry to an external ceiling like the Border
assertion's `expires_ms`. This example calls
`ReferenceIssuer.issue_vaid_with_key(..., not_after=...)` directly instead — the
same primitive `mint_child` already uses internally for the identical reason.
Per this example's build constraints, this is reported for Allan's awareness and
is **not** changed in `vaid-mint` by this example.
