# Research: Cisco IQ Contract Drift (spec 213)

## R1. Sources and how they were read

| Source | Access on 2026-12-11 | Used for |
|---|---|---|
| `https://iq.cisco.com/apidocs/mcp-server` (official guide) | HTTP 403 to automation (same as 2026-11-11) | Not read directly. Its sections "Key Permissions", "Tools", "Connecting" and "Checking the Connection" are quoted verbatim in issue #391 (read by the issue author in a browser on 2026-12-08). Those quotes are the contract. |
| `https://iq.cisco.com/model/openapi/en/iq-{assessment,asset,product,system,iam}.openapi-en.yaml` | HTTP 200, unauthenticated | Cross-check of the region header: every spec's `servers` list names the global host and says "Requests with an Authorization header must send the X-IQ-Region header (US, EMEA, or APJC)". |

SHA-256 of the downloaded specs (2026-12-11, for reproducibility; not vendored):

| File | SHA-256 |
|---|---|
| iq-assessment.openapi-en.yaml | `3bf1eee9105a55b65b1b6c540f3822681c02534f0d1f5de837cfd90efeccefba` |
| iq-asset.openapi-en.yaml | `2e14b6499cd2a409262f544149f2cff6bf31c9162f6a956f6510825227e8160a` |
| iq-product.openapi-en.yaml | `21855526024b860d7434d81cdbe220936690085cd1fc06b69fd39e2f238750d8` |
| iq-system.openapi-en.yaml | `c51ada9d7c507f393c506a06be45a88f2b2af0f404d6f4d6a09d6c6cb789ac4a` |
| iq-iam.openapi-en.yaml | `400a648e3809ce325c77f11f5118fdcd0e14f71da567e8b028c6a456ebd8b199` |

## R2. Key ownership (Drift 1)

- Decision: replace the inverted rule with the documented one. Quote (issue #391, "Key Permissions"): "For an agent that runs without a person, use a service-account-owned key with one of the supported roles. Service-account-owned keys receive only `discover`, `describe`, `query`." Also: the key acts as its owner, under one role Cisco IQ selects if the owner has several ("Use an owner that has exactly the role that the agent needs"), and the owner and key are checked on each call, including in an open session.
- Role/tool matrix (issue #391): Customer Account Administrator and Partner Partner Administrator get `mutate` only with a user-owned key; every other supported role, and every service-account-owned key, gets `discover`, `describe`, `query`.
- Consequence for `ZERO_TOOLS`: no supported role yields zero tools. The hint now says so and points at owner/role checks and at `policy-check --live`, never at the key type.
- Alternatives rejected: keep "user principal" as a "recommended" option. Rejected: the guide recommends the service account for unattended agents, and a user-owned key with an administrator role would expose `mutate`.

## R3. HTTP status table (Drift 4) and the 2026-12-11 probe

Documented table (issue #391, "Checking the Connection"): 400 = global host without a valid `X-IQ-Region` (body `{"error":"Missing required region signal"}`); 401 = key malformed/unknown/expired/revoked/deactivated, or owner/account inactive or owner has no role, or wrong region, or more than one `Authorization` header; 403 = no `Authorization` header. With an `Authorization` header, a 401 carries `WWW-Authenticate: Bearer realm="Cisco IQ", error="invalid_token"`.

Allowed unauthenticated probe, 2026-12-11T21:31Z, no credential sent, one POST each:

| Request | Observed |
|---|---|
| `POST https://us-west-2.iq.cisco.com/mcp`, MCP `initialize`, no `Authorization` | 401, `application/problem+json`, `www-authenticate: Bearer realm="Cisco IQ", Session realm="Cisco IQ"`, body code `UNAUTHENTICATED`, `problemId: authn.authorize_credential_invalid` |
| same, `eu-central-1` and `ap-southeast-2` | 401, same `www-authenticate` |
| `POST https://iq.cisco.com/mcp`, no `Authorization`, no `X-IQ-Region` | 401, `www-authenticate: Session realm="Cisco IQ"` (not 400: the 400 applies to requests that carry the key) |
| `POST https://iq.cisco.com/mcp`, `X-IQ-Region: US`, no `Authorization` | 401, `www-authenticate: Bearer realm="Cisco IQ", Session realm="Cisco IQ"` |

Finding: the documented 403-without-header was **not** reproduced; the hosts answered 401 with no `error="invalid_token"`. Decision: map statuses exactly as documented (403 -> `AUTH_HEADER_MISSING`), and additionally use the presence of `error="invalid_token"` in a 401: present means the key was received and rejected; absent means the server did not see a usable Bearer credential (the observed missing-header shape), so diagnose suggests checking that the header reaches Cisco IQ. The observed deviation is recorded in verification.md and the docs.

## R4. Policy (Drifts 2 and 3)

- Decision: `allow` = `discover`, `describe`, `query` with `verified: true`, `source` = the guide's Tools section via issue #391, `verified_at: 2026-12-08`. New `deny` list with `mutate` (by name; deny wins). Verb pattern gains `mutate` and `deactivate` (the guide describes `mutate` as "create, update, delete, or deactivate"). `run` and `apply` move to a second pattern anchored at the start of the name, so `get_run_history` is no longer a false positive while `run_job` is still denied.
- `apply` is also the aggregation member of a `query` body. Request members are not tool names, so they were never matched; the change is about tool names only.
- Alternative rejected: delete `run`/`apply` outright. Scoping keeps the conservative default for unknown future tool names.

## R5. Transport member

Spec 201 (commit 60ac3d81, release 1.27.1) found that OpenClaw uses legacy SSE when a remote `mcpServers` entry has only a `url`. The guide says Cisco IQ is Streamable HTTP ("Claude Code and Visual Studio Code (VS Code) call this server type `http`"). Decision: write `"transport": "streamable-http"` in `enable` and `update`. Not exercised against a live gateway (no key).

## R6. Global host

Documented (issue #391): `iq.cisco.com` "also works if the client sends the `X-IQ-Region: {region}` header with each request that carries the API key" with values `US`, `EMEA`, `APJC`. Cross-checked in all five OpenAPI `servers` blocks. Decision: `--host global` adds `X-IQ-Region` derived from the mandatory region; diagnose checks that the header is present and valid before any network call.

## R7. Key prefix

Documented: "The token starts with `iqb_`." Decision: warning only on `enable`/`rotate`; diagnose reports `key_prefix_ok` as a boolean. The prefix check reads the key in memory and prints nothing derived from it.
