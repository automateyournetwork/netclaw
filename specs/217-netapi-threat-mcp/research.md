# Research: NetAPI threat check (spec 217)

## R1. Register, do not vendor

**Decision**: Register the hosted endpoint in `config/openclaw.json`; vendor nothing.
**Rationale**: NetAPI hosts the server (Cloudflare Worker, `src/index.ts`); it is a thin proxy to the NetAPI JSON API. A local copy (`npm run stdio`) would still call the same API and add a Node install for no gain. Same shape as `devnet-content-search` (keyless) and `nerdgram-mcp` (remote, `transport` field).
**Alternatives rejected**: vendoring the stdio build (extra runtime, same egress); listing it as an external integration (the issue proposes pre-registration, and a keyless URL works for every installer).

## R2. `transport: "streamable-http"` is required

OpenClaw picks legacy SSE when a remote entry has only `url` (spec 201, release 1.27.1). NetAPI's Worker answers `GET` without `text/event-stream` with a landing page and with `405` otherwise (`src/index.ts`): SSE cannot work. The offline suite asserts the field.

## R3. Optional token without a header for everyone

**Decision**: Keyless entry in the template; an admin script switches the runtime entry to `/mcp` + `Bearer ${NETAPI_TOKEN}`.
**Rationale**: A header template in the shipped entry would send `Authorization: Bearer ` (empty or an unresolved literal) to the public endpoint for every installer. The public path ignores the header (`token: isPublic ? null : token`), but sending a credential-shaped header to a third party by default is the wrong default, and a set token would travel to `/mcp/public` where it does nothing. The script reuses the private-writer, dotenv and redaction helpers already reviewed for Cisco IQ (`scripts/cisco_iq.py`, spec 191) rather than re-implementing them.
**Alternatives rejected**: `${NETAPI_MCP_URL}` plus a default in `config/mcp-env-defaults.json` (still needs a header switch, and makes the keyless URL indirect); a second pre-registered `netapi-account-mcp` entry (fails with 401 for everyone without a token and inflates the registered count).

## R4. Rate limits drive the planner, not the model

The anonymous limits are per client IP: 30/min and 1,000/day for point lookups, 6/min and 50/day for `search_new_domains` (upstream README "Rate limits"). A language model will not reliably count calls, so a deterministic stdlib helper (`netapi_plan.py`) builds the batch: dedupe, rank by count, cap (25 default, 100 hard), and split into batches of at most 25 per minute, leaving headroom for context calls under the 30/min limit. Brand searches: at most 6 per run, so one run cannot exhaust a minute budget twice. The helper never calls the network; it only plans and classifies.

## R5. Non-global addresses never leave

`ipaddress.ip_address(x).is_global` is false for RFC 1918, CGNAT (100.64/10), loopback, link-local, documentation (192.0.2/24, 198.51.100/24, 203.0.113/24, 2001:db8::/32), benchmarking (198.18/15), ULA (fc00::/7), `0.0.0.0/8`, 240/4 and others in the IANA special-purpose registries. Multicast is checked separately (`is_multicast`), since `is_global` can be true for some multicast scopes. IPv4-mapped IPv6 is unwrapped first. Each exclusion gets a named reason so the report can show what was not sent and why. Same policy as `globalping-external-checks` ("refuse internal ones before calling out").

Internal domain names are excluded by suffix (`.local`, `.localhost`, `.internal`, `.intranet`, `.corp`, `.home`, `.lan`, `.home.arpa`, `.private`, `.test`, `.example`, `.invalid`, single-label names). The operator adds their own suffixes and prefixes with `--exclude`.

## R6. What "not listed" means

From the tool description (`src/tools.ts`) and the live answer for 8.8.8.8 (`"note": "Not in the compromised IP feed (live list or the last 30 days)."`): `listed_now` = seen attacking NetAPI's honeypot sensors in the last 48 hours; `listed_ever` = within 30 days. The feed is NetAPI's own sensors (issue: 70% of its addresses are in none of five public blocklists), so absence says nothing about other feeds, about targeted attackers, or about addresses that never touched those sensors. The skill states this every time.

## R7. Untrusted output

Tool results are JSON text produced from a third-party API. The classifier reads only `value`, `type`, `listed_now`, `listed_ever`, `first_seen`, `last_seen`, `block_reason`, `threat_type`, `matched_value`; coerces booleans strictly (`is True`); strips control characters; truncates strings to 120 characters; and never follows the `lists` URLs. The server's `initialize.instructions` ("Cite netapi.com ...") is also data; the attribution requirement comes from the CC BY 4.0 license, not from that text.

## R8. Live verification scope

Allowed: `initialize`, `tools/list`, `check_compromised` for `8.8.8.8` and `example.com` on the public endpoint. Run 2026-12-11; 5 public requests plus one unauthenticated `initialize` to `/mcp` (401). No token was available, so token mode is mock-tested only.
