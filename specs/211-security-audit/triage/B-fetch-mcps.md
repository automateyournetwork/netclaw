# Cluster B: fetch and credential-holding MCP servers

Scope: `redfish-mcp`, `rag-mcp`, `nsm-mcp`, `n2n-mcp`, `catc-mcp`, `anta-mcp`, `halo-mcp`,
`azure-network-mcp`, and their tests. Every item was checked against HEAD `e26176c7`. BEFORE
proofs ran a byte-exact HEAD copy (`git show` / `git archive HEAD`) from a scratch directory.
AFTER proofs ran the working tree. All live fixtures listened on 127.0.0.1 only.

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-004 | High | FIXED | `redfish-mcp/client.py`: an `endpoint` other than the `REDFISH_URL` origin is refused before any request unless `REDFISH_ALLOWED_ENDPOINTS` lists it. A URL entry matches the exact origin. A bare host, IP or CIDR entry matches HTTPS only. | `tests/redfish/test_211_endpoint_allowlist.py` (wired into `run-tests.sh`), `tests/unit/test_redfish_tls.py` updated; `evidence/B-redfish-live.txt` |
| F-008 | High | FIXED | `rag-mcp/ingestion/url_fetcher.py`: destination policy is applied after DNS to every resolved address. Redirects are followed manually (at most 10) and re-checked on each hop. The connected peer address is re-checked against DNS rebinding. IPv4 embedded in IPv6 (mapped, 6to4, Teredo, NAT64) is judged as IPv4. Fetching through an environment proxy is refused unless `RAG_URL_ALLOW_PROXY=true`. Metadata, link-local, multicast and unspecified addresses are always refused. Loopback and private addresses need `RAG_URL_ALLOW_PRIVATE=true`. `RAG_URL_ALLOWED_NETS` permits named CIDRs. `local_https.py` no longer passes `--location`, raises `LocalRedirect` for each hop, and pins curl with `--resolve`. | `tests/unit/test_rag_211_ssrf_paths.py`, `tests/unit/test_rag_url.py` updated; `evidence/B-rag-ssrf-live.txt` |
| F-010 | High | FIXED | `filename_for_url` treats `\` as a separator and reduces the name to `[A-Za-z0-9._-]`, so no `:` alternate data stream is possible. `_ingest_fetched` checks that the staged file stays inside its staging directory. | `test_rag_211_ssrf_paths.py::test_intake_name_is_a_single_portable_component` (checked with `PureWindowsPath`) |
| F-011 | Medium | FIXED | `_do_snapshot` checks content against `RAG_MAX_DOC_MB`, by characters and by UTF-8 bytes, before scrubbing. An oversized payload returns `SIZE_LIMIT_EXCEEDED`. | `test_rag_211_ssrf_paths.py::test_rag_snapshot_oversize_refused_before_scrub` |
| F-016 | Medium | FIXED | New `rag-mcp/ingestion/path_policy.py` (`resolve_for_ingest`), called from `_do_ingest`. After review it refuses any hidden path component under `$HOME` except `~/.openclaw/workspace`, refuses `~/Library` and system trees, and refuses key/credential file names anywhere (incl. leading-dot names such as `.credentials.json`, `.npmrc`, `auth.json`, keychains). The RAG data dir stays allowed. When `RAG_INGEST_ALLOWED_ROOTS` is set, only those roots are allowed, and they may be hidden. `_do_ingest` parses exactly the fully resolved path that was judged, so a parent-directory symlink cannot swap targets. Refusals return `PATH_REFUSED`. | `test_rag_211_ssrf_paths.py` (credential-file, symlink, allowed-document and server-wiring cases) |
| F-021 | Medium | FIXED | `n2n-mcp/server.py`: `_seg()` validates every identifier placed in a daemon path (peer, task, grant, approval, collection). The new source hash is appended to `config/hermes-hud-tool-policy.json`. | `tests/n2n/test_211_mcp_path_segments.py` (real daemon `handle_http` on loopback); `evidence/B-n2n-live.txt` |
| F-025 | Medium | FIXED | `nsm-mcp/runner.py::read_zeek_log` accepts only names that Zeek wrote in this run directory. | `tests/nsm/test_211_log_containment.py` (wired into `run-tests.sh`); `evidence/B-nsm-live.txt` |
| F-073 | Low | FIXED | `catc-mcp/server.py`: each path parameter becomes one `quote(safe="")` segment. Empty, `.` and `..` are refused without a request. | `tests/catc/test_211_path_params.py` (wired into `run-tests.sh`, fake appliance on loopback); `evidence/B-catc-live.txt` |
| App C #27 | (note) | FIXED | New `anta-mcp/allowlist.py`. `anta_run_tests` refuses any host that `ANTA_ALLOWED_HOSTS` does not list (hostnames, IPs or CIDRs). An unset list refuses every run. `*` is the explicit opt-in to any host. | `tests/anta/test_211_host_allowlist.py` (wired into `run-tests.sh`, raw TCP listener); `evidence/B-anta-live.txt` |
| App C #9 | (note) | FALSE-POSITIVE | none | see evidence block |
| App C #12 | (note) | FALSE-POSITIVE | none | `evidence/B-halo-live.txt` |
| App C #13 | (note) | ACCEPTED | none (owner decision requested) | see evidence block |
| App C #16 | (note) | FALSE-POSITIVE | none | `evidence/B-halo-live.txt` |
| App C #7 | (note) | FIXED | `azure-network-mcp`: new `models.responses.enum_text()` returns an SDK enum's `.value`. It replaces `str(sdk_field)` in all ten tool modules. NSG direction, access and protocol now compare correctly. | `tests/azure/test_211_nsg_enum_and_scope.py` (fails on HEAD, passes now); `evidence/B-azure-live.txt` (real SDK 33.2.0) |
| App C #8 | (note) | FIXED | `clients/azure_client.py::check_subscription_id`: a subscription id must be a GUID. Optional `AZURE_ALLOWED_SUBSCRIPTION_IDS` scopes queries to listed ids plus the default. With it unset, Azure RBAC remains the scope, as before. | `tests/azure/test_211_nsg_enum_and_scope.py::test_subscription_ids_are_guid_shaped_and_optionally_scoped` |

## Evidence

### F-004 Redfish credentials to any endpoint
- **Report:** all 6 tools pass the caller's `endpoint` to `RedfishClient`, which sends Basic Auth preemptively.
- **HEAD:** `redfish-mcp/server.py:57-58` `_client(endpoint)` → `RedfishClient(base_url=endpoint)`. `client.py:52-73` sets `auth=(user, password)` from the environment for any base URL. Only redirects are refused (`follow_redirects=False`).
- **Proof (before):** `redfish_status(endpoint="http://127.0.0.1:18732")` delivered `Authorization: Basic root:calvin-BMC-secret` to the listener.
- **Decision:** real and reachable from any tool call, so fixed.
- **Change:** `endpoint_refusal()` in `client.py`. The configured `REDFISH_URL` and calls without `endpoint` are unchanged. HTTP downgrade and port changes against an allowed host are refused. Documented in `redfish-mcp/README.md` and `.env.example`.
- **Proof (after):** the listener receives nothing. Listing the listener in `REDFISH_ALLOWED_ENDPOINTS` restores delivery.

### F-008 rag_ingest_url SSRF
- **Report:** `fetch()` follows redirects with no host or IP limit, so internal services and metadata end up in the corpus.
- **HEAD:** `url_fetcher.py:35-55` calls `httpx.stream(..., follow_redirects=verify_ssl)` with no destination check. `local_https.py` passes curl `--location --max-redirs 20` for private hosts.
- **Proof (before):** `127.0.0.1/secret`, `localhost/secret` and a 302 to loopback were all fetched. A 302 to `169.254.169.254` was attempted and timed out only because this host has no metadata service.
- **Decision:** real, so fixed. Private-network ingestion is a documented feature (spec 194, appliance OpenAPI over local HTTPS), so it remains available through the explicit `RAG_URL_ALLOW_PRIVATE=true`. Metadata and link-local addresses stay blocked even then.
- **Change:**
  - `check_destination()` resolves the host and checks every address.
  - Redirects are followed manually, and each hop is checked again.
  - `_check_connected_peer()` re-checks `network_stream.server_addr`. It is skipped when an environment proxy is the peer by design.
  - curl is pinned with `--resolve` and no longer follows redirects itself.
  - Docs updated: `rag-mcp/README.md`, `workspace/skills/rag/SKILL.md`, `.env.example`.
- **Proof (after):** every loopback and metadata URL is refused by default. With the opt-in, loopback works, but the redirect to metadata is still refused at the second hop.
- **Review follow-up:**
  - The first pass skipped the connected-peer check whenever proxy variables were set, so the proxy could reach internal or rebinding targets unchecked. Fetching through an environment proxy now fails closed, and `RAG_URL_ALLOW_PROXY=true` is the operator opt-in that makes the proxy the egress control. `NO_PROXY` hosts are fetched directly and fully checked.
  - The first pass did not unwrap IPv4 embedded in IPv6: `2002:a9fe:a9fe::1` (6to4 for 169.254.169.254) passed on Python 3.10. 6to4, Teredo and NAT64 now unwrap like `ipv4_mapped`. Verified on Python 3.10.14, 3.12 and 3.14.

### F-010 Backslash traversal in the intake filename
- **Report:** `filename_for_url` splits only on `/`.
- **HEAD:** `url_fetcher.py:96-112`. The name is joined to a staging directory at `rag_mcp_server.py:376-380`.
- **Decision:** real on native Windows only. The project's documented targets are macOS and WSL2, where it is unreachable. The fix is cheap and has no behaviour cost, so it is made.
- **Change:** normalise `\` to `/` before taking the last segment, restrict to a portable character set, and assert staging containment.
- **Proof:** the regression test runs `PureWindowsPath(intake) / name` and confirms the parent is still the intake directory.

### F-011 rag_snapshot unbounded content
- **HEAD:** `_do_snapshot` checked only for blank content before `scrub()`, chunking and embedding.
- **Decision:** real. The fix reuses the existing `RAG_MAX_DOC_MB` cap, as the other ingestion paths do.
- **Proof:** an oversized ASCII payload and an oversized multibyte payload both return `SIZE_LIMIT_EXCEEDED`. A monkeypatched `scrub()` confirms scrubbing is never called.

### F-016 rag_ingest of local secret files
- **HEAD:** `_do_ingest` (`rag_mcp_server.py:193-256`) parses any path and copies it with `shutil.copy2`, following symlinks. The parser's extension allowlist (`parsers.py:565`) already refuses `id_rsa`, `.env` and `*.pem` by name. It does not refuse JSON credential files (`~/.docker/config.json`, gcloud `application_default_credentials.json`, `~/.openclaw/openclaw.json`) or a document-named symlink to any secret.
- **Decision:** real for those cases, so fixed. Confining ingestion to `INTAKE_DIR`, as the report suggested, would break the documented `rag_ingest(file_path)` of user documents. The fix instead refuses credential stores and key names, on the resolved path, and offers optional `RAG_INGEST_ALLOWED_ROOTS`.
- **Review follow-up:** the first-pass enumerated denylist missed real credential stores; the review confirmed `~/.claude/.credentials.json` and `~/.config/github-copilot/apps.json` were allowed. The policy now refuses every hidden path component under `$HOME`, except `~/.openclaw/workspace` and operator-named roots, plus `~/Library`. Key/credential names, including leading-dot forms, are refused anywhere. The first pass re-resolved only a symlinked last component; `_do_ingest` now always parses the resolved path that `resolve_for_ingest` judged. **Behaviour change:** documents in dot-directories or `~/Library` (e.g. iCloud Drive) need `RAG_INGEST_ALLOWED_ROOTS`.
- **Not changed:** secret scrubbing of documents. It would redact example configurations in vendor guides.
- **Proof:** test matrix in `test_rag_211_ssrf_paths.py`, including server-level `PATH_REFUSED` and allowed `~/.openclaw/workspace` and RAG data-dir paths.

### F-021 n2n-mcp peer interpolated into the daemon path
- **HEAD:** `n2n-mcp/server.py` built `f"/n2n/peers/{peer}/inventory"` and five similar paths. The daemon splits the raw path on `/` (`bgp-daemon-v2.py:250`).
- **Proof (before, real daemon gate):**
  - `peer="x/../../members"` was routed to `/n2n/members/inventory`.
  - `peer="as1?query=x"` was routed to `/n2n/peers/as1`.
  - `../../status` was routed to `/status/inventory`.
- **Decision:** real. Impact is limited: the request is a local, key-authenticated GET or DELETE on the same daemon. Fixed by strict segment validation.
- **Hash pin:** `config/hermes-hud-tool-policy.json` pins reviewed n2n-mcp source hashes. The new hash is appended, otherwise the protected Hermes profile drops n2n-mcp, as `test_hermes_internal_149` showed. If `n2n-mcp/server.py` changes again, the hash must be refreshed.

### F-025 nsm_protocol_log path escape
- **HEAD:** `runner.py:113-117` used `os.path.join(out_dir, f"{name}.log")` on the raw `log` argument.
- **Proof (before):** `read_zeek_log(run, "../../secret")` and the absolute-path form both returned rows from an outside `.log` file.
- **Change:** the name must be in `zeek_logs(out_dir)` and match `[A-Za-z0-9_.-]+`. A refusal lists the available logs, preserving the existing UX.

### F-073 catc-mcp unencoded path parameters
- **HEAD:** `catc-mcp/server.py:145-155` used `uri.replace("{k}", str(v))`.
- **Proof (before), against a fake appliance:**
  - `deviceUuid="../../../../system/api/v1/users"` produced a GET of `/dna/system/api/v1/users/detail` carrying `X-Auth-Token`.
  - `abc?category=X#` truncated the path.
  - `..` collapsed the path to `/dna/intent/api/v1/detail`.
- **Change:** `quote(value, safe="")`, and refusal of empty, `.` and `..`.

### Appendix C #27: anta_run_tests host allowlist
- **HEAD:** `anta-mcp/server.py:138-202` passes the caller's `host` to `AsyncEOSDevice` with environment credentials. There is no inventory.
- **Proof (before):** the listener received a TLS ClientHello, the start of an eAPI login carrying `ANTA_USERNAME`/`ANTA_PASSWORD`.
- **Decision:** real, so fixed fail-closed per the brief. **Behaviour change:** existing installs must set `ANTA_ALLOWED_HOSTS`, or `*` to keep the old behaviour. The installer step prints the requirement. Documented in `.env.example` and the anta README. The owner may prefer a different default; see the owner decisions section.

### Appendix C #9: azure `rate_limiter.format_error_response`
- **HEAD:** `azure-network-mcp/utils/rate_limiter.py:108-110` serialises `translate_azure_error(error)` with `json.dumps`. `details=str(error)` reflects the Azure SDK message back to the same MCP caller that made the request.
- **Decision:** FALSE-POSITIVE. The output is JSON-escaped, so there is no injection. The caller already holds every input. Azure SDK error text carries no client secret. Nothing crosses a trust boundary.

### Appendix C #12: halo asset_id / site_id validation
- **HEAD:** `halo_mcp_server.py:252,384` declares `asset_id: Optional[int]` and `site_id: Optional[int]`. FastMCP and pydantic reject non-integers at the MCP boundary. Both values are only query parameters, which httpx encodes.
- **Proof:** in-memory FastMCP client calls with `"42&client_id=1"`, `"../x"` and `"7/../Agent"` were all rejected with `int_parsing`. See `evidence/B-halo-live.txt`.
- **Decision:** FALSE-POSITIVE.

### Appendix C #13: halo_create_change_request submit=True without server-side approval
- **HEAD:** `tools/tickets.py:173-300`. The preview is the default, and `submit=True` POSTs `/api/Tickets`.
- **Decision:** ACCEPTED. The one write creates a change *request* ticket, which then enters Halo's own CAB/approval workflow, so it changes no infrastructure. An MCP server cannot tell a human's approval from an agent's claim of one: any preview token would be echoed by the same agent. Human-in-the-loop for this tool belongs at the harness layer (OpenClaw/DefenseClaw tool approval, e.g. `defenseclaw tool block halo_create_change_request`) and in the Halo API client's scope.
- **Owner decision:** whether to require harness-level approval for this tool by default.

### Appendix C #16: HaloClient._build_params encoding
- **HEAD:** `tools/_common.py:36-38` only drops `None` values. Encoding is done by `httpx.AsyncClient.get(params=...)` (`clients/halo_client.py:213`). Path ids are guarded by `looks_like_id` or come from Halo's own resolver.
- **Proof:** `httpx` encodes `42&client_id=1` as `asset_id=42%26client_id%3D1` (`evidence/B-halo-live.txt`).
- **Decision:** FALSE-POSITIVE.

### Appendix C #7: Azure enum `__str__` against the "Inbound" literal
- **HEAD:** `tools/nsg.py:33-35` stores `str(rule.direction)`, and `nsg.py:129` plus `compliance/cis_azure.py:54-127` compare it with `"Inbound"`/`"Allow"`.
- **Proof (before, real SDK):** with azure-mgmt-network 33.2.0 on Python 3.12, `str(SecurityRuleDirection.INBOUND) == "SecurityRuleDirection.INBOUND"`. An Internet-open RDP rule produced only the flow-log finding, with no CIS 6.1. The inbound list in `azure_get_nsg_rules` was always empty.
- **Decision:** real. It is a correctness bug with security impact: the compliance audit passed silently. Fixed.
- **Change:** `enum_text()`, also applied to the other `str(sdk_enum)` fields in the tools, which displayed `"Class.MEMBER"`.

### Appendix C #8: Azure subscription scoping
- **HEAD:** `clients/azure_client.py:68-76` accepts any caller `subscription_id`. Multi-subscription access is a documented feature (README "All tools accept an optional subscription_id"), bounded by the credential's Azure RBAC. The SDK URL-encodes the id.
- **Decision:** partly a design choice. Cheap hardening was added: a GUID shape check and the opt-in `AZURE_ALLOWED_SUBSCRIPTION_IDS`. The default behaviour is unchanged.

## Tests run

Counts are for my files and the suites they run in.

| Suite | Result |
|-------|--------|
| `run-contract-tests.py --suite redfish` | PASS. The live DMTF mockup is NEEDS_DOCKER, as before. 15 new checks pass. |
| `--suite anta` | PASS. Live device checks NEED_LIVE_CREDENTIALS, as before. 14 new checks pass. |
| `--suite nsm` | PASS. 6 new checks pass. |
| `--suite catc` | PASS. Live checks NEED_LIVE_CREDENTIALS, as before. 7 new checks pass. |
| `--suite azure` | PASS: 14 passed, 9 of them new. The new file run against HEAD source gives 5 failed and 1 passed, as expected. |
| unit (`tests/unit/test_rag_*.py`, `test_store_gait_audit.py`) | 178 passed after the review follow-up. The new file has 66 tests. |
| unit (`test_redfish_tls.py`) | Updated to configure `REDFISH_URL` (spec 211 requires an allowed endpoint). 117 passed and 1 skipped across all unit files that touch cluster B components. |
| `--suite unit` (full) | FAIL from pre-existing, environment-caused failures in files cluster B did not touch. `test_defenseclaw_enable.py` (7) fails with "Python 3.10+ required. Found: 3.9" on the host PATH. `test_dotenv_onboarding.py` (6) fails with "This runtime cannot start human onboarding". |
| `--suite n2n` (full) | 3763 passed, 17 skipped, 1 failed. The failure, `test_edge_capture.py::test_declined_capture_surfaces_as_explicit_failure`, is flaky under load and passed 5/5 on two isolated reruns. It is unrelated to n2n-mcp. |
| n2n (13 files touching n2n-mcp) | 257 passed and 8 skipped after the hash-pin update. The new file has 11 tests. |
| `scripts/reconcile-mcp.py` | Fails only on pre-existing items owned elsewhere: the humanrail `mcp` pin (cluster G) and environment startup checks. Skill-limits pass. |

## Notes for other clusters and the owner
- `docs/reference/interfaces.json` (generated by `scripts/build-hud-reference.py`) records the sha256 of `anta-mcp/server.py` and `catc-mcp/server.py`, among others. Regenerate it once all clusters finish. Regenerating now would capture a partial tree.
- No dependency pins needed changing. There are no requests for cluster G.
