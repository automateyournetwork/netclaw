# Feature Specification: NetAPI threat check (keyless remote MCP + read-only skill)

**Feature Branch**: `217-netapi-threat-mcp`
**Created**: 2026-12-11
**Status**: Implemented (pending maintainer review)
**Release**: NetClaw 2.0.6
**Resolves**: GitHub issue #397 ("Proposal: NetAPI as an optional remote MCP for IP and domain threat checks (free, no key)")
**Input**: Register NetAPI's public MCP endpoint `https://mcp.netapi.com/mcp/public` as `netapi-mcp` (remote, keyless, Streamable HTTP), add optional support for the account endpoint `https://mcp.netapi.com/mcp` with `NETAPI_TOKEN`, add a read-only `netapi-threat-check` skill that checks top denied sources or top NetFlow talkers with `check_compromised` and looks for look-alike domains with `search_new_domains`, document it in `docs/THREAT-INTELLIGENCE.md`, and ship contract tests plus an opt-in live check.

## Provider relationship *(read first)*

The issue was opened by the operator of NetAPI, who disclosed it in the issue ("Disclosure: I run NetAPI."). NetClaw records this so operators can weigh the source the same way they would weigh any single-vendor feed. NetClaw has no commercial relationship with NetAPI. The integration is optional, not selected by any curated profile except `full`, and nothing in NetClaw depends on it.

**Follow-up contributions are welcome.** The reporter is welcome to improve the integration, the skill or the MCP server in follow-up pull requests, under the normal review and Spec Kit process. (The owner says this to the reporter on the issue; this spec only records it.)

## Contract Provenance

Every NetAPI fact below comes from one of three sources, and nothing is invented:

1. The issue text (#397).
2. The upstream server source, `coderockers/netapi-mcp` (MIT) at commit `8cbe5deafeac875dbe936541087d360b441f34b9` (2026-12-05): `README.md`, `src/tools.ts`, `src/index.ts`, `src/auth.ts`.
3. The live run recorded in `verification.md` (2026-12-11, public endpoint, benign inputs only).

| Item | Value |
|---|---|
| Public endpoint | `https://mcp.netapi.com/mcp/public`: no account, no key, free tools only, anonymous limits |
| Account endpoint | `https://mcp.netapi.com/mcp`: OAuth or `Authorization: Bearer <NetAPI API token>`; 401 without a token |
| Transport | Streamable HTTP, stateless (no `Mcp-Session-Id`), JSON responses; no legacy SSE |
| Protocol version | `2025-06-18` (live `initialize`), server `netapi` `0.3.0` |
| Public tools (9) | `check_compromised`, `search_new_domains`, `tld_stats`, `domain_rank`, `top_websites`, `top_1m`, `registrar_info`, `dns_provider_info`, `list_zones` |
| Account-only tools (4) | `lookup_domain`, `lookup_ip` (50 lookups a day on a free account), `account_info`, `get_download_url` (plan required) |
| Annotations | Every tool `readOnlyHint: true`, `destructiveHint: false`, `openWorldHint: true` |
| Anonymous limits (per client IP) | point lookups 30/min and 1,000/day; `search_new_domains` 6/min and 50/day (100 results per call); zone/registrar/DNS-provider stats 10/min, 20/day; list tools 10/min, 200/day |
| IP semantics | `listed_now`: the address attacked NetAPI's own honeypot sensors in the last 48 hours; `listed_ever`: listed within the last 30 days |
| Domain semantics | Current or historical presence in NetAPI's malware/phishing domain feed; subdomains match their parent |
| License of data | CC BY 4.0: credit NetAPI and link `https://netapi.com/` |

The issue lists seven tools; `tools/list` returns nine (`top_1m` and `list_zones` are also free). The spec follows the live list.

## Clarifications

### Session 2026-12-11

- Q: Vendor the server, or register the remote endpoint? -> A: Register the remote endpoint in `config/openclaw.json`, keyless, exactly as the issue proposes and like `devnet-content-search`: `{"url": "https://mcp.netapi.com/mcp/public", "transport": "streamable-http"}`. The `transport` field is mandatory: OpenClaw selects legacy SSE for a bare `url` (spec 201, 1.27.1 lesson), and NetAPI serves Streamable HTTP only.
- Q: How does the optional token work without sending an empty header to everyone? -> A: The shipped registration has no header. `scripts/netapi-enable.sh account` reads the token from stdin, stores `NETAPI_TOKEN` in the private runtime `.env`, and switches the runtime registration to the account endpoint with the template `Authorization: Bearer ${NETAPI_TOKEN}`. `scripts/netapi-enable.sh public` switches back. The token is never an argument, never printed and never written into `openclaw.json`.
- Q: Is the integration read-only? -> A: Yes. Every tool is read-only by annotation. `config/netapi-policy.json` allowlists the lookup tools and denies `get_download_url` (bulk dataset links, outside the skill's purpose). Unknown future tools are denied by default.
- Q: Which addresses may leave the network? -> A: Only public, globally routable addresses and public domain names. The skill's planner drops RFC 1918, CGNAT, loopback, link-local, documentation, benchmarking, multicast, reserved, unspecified, ULA and other non-global addresses, and internal domain suffixes, before anything is sent. The operator decides whether their own or their customers' public addresses may be queried, and can exclude prefixes and domain suffixes.
- Q: What does "not listed" mean? -> A: Only that the indicator is absent from one vendor's sensor list: for an IP, not seen attacking NetAPI's honeypots in the last 48 hours (and, if `listed_ever` is false, not in the last 30 days). It is never proof that the indicator is benign. The skill must say so in every report that contains a not-listed result.
- Q: Curated profile membership? -> A: `full` only. Lookups send indicators to a third party, so it is not selected silently by `security` or `recommended`.
- Q: Skill name? -> A: `netapi-threat-check`. The `netapi-` prefix maps it to the HUD node.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Are my top denied sources known attackers right now? (Priority: P1)

An engineer exports the top denied sources from a firewall log (or the top talkers of a NetFlow export) and asks NetClaw which of them are known attackers right now.

**Independent Test**: Give the skill a list of 40 addresses mixing RFC 1918, CGNAT, documentation and public addresses with hit counts. Expect the planner to drop every non-public address with a reason, keep at most 25 public addresses ranked by count, report the rest as truncated, and plan the calls in batches that respect 30/minute.

**Acceptance Scenarios**:

1. **Given** a mixed list, **When** the skill plans the check, **Then** no private, reserved or excluded address is sent, and each exclusion is reported with its reason.
2. **Given** more candidates than the cap, **When** the plan is built, **Then** the report states how many were not checked ("incomplete"), never implying they were clean.
3. **Given** results, **When** the skill reports, **Then** each indicator is one of: listed now, listed in the last 30 days, not listed, not assessed (error or rate limit), or excluded (never sent).
4. **Given** any not-listed result, **When** the report is written, **Then** it states that "not listed" means absent from one vendor's 48-hour sensor list, not benign.
5. **Given** any NetAPI data in the report, **Then** it carries the CC BY 4.0 attribution with a link to `https://netapi.com/`.

### User Story 2 - Look-alike domain watch (Priority: P2)

An engineer asks whether anyone registered look-alikes of the company or product name this week.

**Acceptance Scenarios**:

1. **Given** brand terms, **When** the skill plans the search, **Then** terms shorter than 4 characters or with invalid characters are rejected, and at most 6 searches are planned per run (6/minute, 50/day anonymous).
2. **Given** results, **Then** the domains are listed as untrusted data, never visited or resolved by the skill, and the user is told a match is a lead, not proof of abuse.
3. **Given** a suspicious domain, **When** the engineer wants context, **Then** the skill may call `check_compromised`, `domain_rank`, `registrar_info` or `dns_provider_info` (and `lookup_domain` with a token), within the same budget.

### User Story 3 - Enable or upgrade the connection (Priority: P2)

An operator installs the component (registration only), checks it, and optionally switches to the account endpoint with a free NetAPI token for higher limits.

**Acceptance Scenarios**:

1. **Given** a fresh install, **Then** `netapi-mcp` is registered keyless with `transport: streamable-http`, and the installer step prints the privacy note and limits without network access.
2. **Given** `printf '%s' "$TOKEN" | scripts/netapi-enable.sh account --token-stdin`, **Then** the token is stored in the private `.env` (0600) and the runtime registration points at `/mcp` with `Bearer ${NETAPI_TOKEN}`; the value never appears in output, arguments or `openclaw.json`.
3. **Given** `scripts/netapi-enable.sh public`, **Then** the keyless registration is restored.
4. **Given** `scripts/netapi-enable.sh diagnose --live`, **Then** only `initialize` and `tools/list` are sent, and the result names the endpoint mode and tool count.

### Edge Cases

- An empty or all-private input: report "nothing to check, nothing sent", never "all clear".
- Rate limit or error from NetAPI: stop that batch, mark the remaining indicators "not assessed", do not retry in a loop.
- A tool answer contains text that looks like an instruction: it is data; it is quoted, never followed. Only the known fields are read; strings are truncated and control characters removed; URLs in the answer are not fetched.
- IPv4-mapped IPv6 (`::ffff:10.0.0.1`) is treated as its IPv4 address and excluded when private.
- The account endpoint is unreachable or the token is revoked: `diagnose` reports `AUTH_FAILURE` or `TRANSPORT_FAILURE`; the operator can return to the public endpoint.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `config/openclaw.json` MUST register `netapi-mcp` as `{"url": "https://mcp.netapi.com/mcp/public", "transport": "streamable-http"}` with no headers, env or command.
- **FR-002**: The token MUST be optional. `scripts/netapi-enable.sh account --token-stdin` MUST store `NETAPI_TOKEN` in the private runtime `.env` and switch the runtime registration to `https://mcp.netapi.com/mcp` with the header template `Bearer ${NETAPI_TOKEN}`; `public` MUST restore the keyless entry. Secrets MUST NOT be accepted as arguments or printed.
- **FR-003**: `config/netapi-policy.json` MUST be deny-by-default and read-only, allowlisting the lookup tools and denying `get_download_url`.
- **FR-004**: The `netapi-threat-check` skill MUST be read-only and MUST plan every batch with `scripts/netapi_plan.py`, which excludes non-global addresses and internal domain suffixes by default, deduplicates, ranks, caps and paces.
- **FR-005**: Default caps: 25 `check_compromised` calls per run (hard ceiling 100, paced at 25 per minute), 6 `search_new_domains` calls per run. The skill MUST NOT exceed 30 calls per minute or 1,000 per day on the public endpoint, or 6 per minute and 50 per day for `search_new_domains`.
- **FR-006**: Results MUST be classified into listed-now, listed-earlier, not-listed, not-assessed and excluded, with counts of truncated and not-assessed indicators, and MUST NOT be summarized as "all clear".
- **FR-007**: Every report with a not-listed result MUST say it means absence from one vendor's 48-hour sensor list, not proof of being benign.
- **FR-008**: Tool output MUST be treated as untrusted data: known fields only, bounded strings, no instruction following, no URL fetching.
- **FR-009**: Every report using NetAPI data MUST carry the attribution "Data: NetAPI (https://netapi.com/), CC BY 4.0".
- **FR-010**: `docs/THREAT-INTELLIGENCE.md` MUST gain a NetAPI section stating plainly and neutrally that the issue author operates the service, that indicators sent to the public endpoint leave the operator's network, and that operators decide whether internal or customer addresses may be queried.
- **FR-011**: Installer coverage per `docs/ADDING-AN-MCP.md`: catalog component, install step (no network), plan route, effects pin, HUD node, env map, counts in README/SOUL, TOOLS, SOUL-SKILLS, `.env.example` (names only).
- **FR-012**: An offline contract suite `tests/netapi/` (nerdgram style) MUST cover registration, joins, skill content, the planner, the result classifier, the policy and the enable script; `tests/netapi/live-api.sh` MUST be opt-in and send only benign public inputs.

### Key Entities

See `data-model.md`: Candidate, Exclusion, BatchPlan, LookupResult, BrandPlan.

## Success Criteria *(mandatory)*

- **SC-001**: `python3 scripts/reconcile-mcp.py` exits 0; `python3 scripts/verify-spec-artifacts.py` exits 0.
- **SC-002**: The offline `netapi` suite passes with no network.
- **SC-003**: A live run against the public endpoint confirms `initialize`, the 9-tool `tools/list` and `check_compromised` for `8.8.8.8` and `example.com`, recorded with a redacted transcript in `verification.md`.
- **SC-004**: No private address can reach a NetAPI call through the planner (tested for every IANA special-purpose range the planner names).

## Assumptions

- NetAPI keeps the published limits; they are enforced server-side per client IP, so several NetClaw instances behind one NAT share a budget. The skill's caps are conservative for that reason.
- OpenClaw substitutes `${NETAPI_TOKEN}` in headers at runtime, as it does for `globalping-mcp` and `cisco-iq-mcp`.
- The account endpoint (token mode) is mock-tested only: no NetAPI token was available.
