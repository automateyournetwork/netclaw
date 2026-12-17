# Cisco IQ read qualification

2026-12-16 · [Issue #465](https://github.com/automateyournetwork/netclaw/issues/465) · [Reproduction](quickstart.md) · [Measurements](measurements.json)

All 18 local engineering tasks passed. The current evidence covers a real OpenClaw Gateway with scripted responses and synthetic Cisco data. No authorized Cisco tenant was supplied. The reporter's [operational findings](https://github.com/automateyournetwork/netclaw/issues/465) remain distinct from this run.

## Regression and compatibility checks

- The full checkout started at 192 Cisco IQ checks. Before the example changes the recursive test identified seven missing selections in three workflows. All corrected examples, including the virtual inventory example, passed. Regressions cover nested selection, limits, CEL, ordinary versus metric members, JSON export options and complete predicates. Only a previously approved append to the missing selection can qualify for automatic repair.
- `bash tests/cisco-iq/run-tests.sh` passed 243 tests across 15 suites. The loopback HTTP and SSE tests exercise paged catalogs, protocol negotiation and response identity, absent or ambiguous configuration, credential rotation, malformed account evidence, budget exhaustion, correction authorization, child continuation, duplicate rows and incomplete results.
- `bash tests/netapi/run-tests.sh` passed 66 checks. `python3 scripts/run-contract-tests.py --suite cisco-iq` and the equivalent `netapi` run passed offline. Both live gates reported `NEEDS_LIVE_CREDENTIALS`. No key, alternate transport, customer copy or mutation probe was used.
- Python and Node catalog generation, skill limits and metadata, inventory counts, catalog coverage, MCP reconciliation, spec artifacts, release preparation checks and tests, Bash syntax, Ruff F/E9 and `git diff --check` passed. The [manufacturer review](research.md) records all five download hashes and accounts for each historical route. The existing matrix lists all 166 current reads and the 13 historical-only entries.

- The first CI run caught stale installer audit hashes after three Cisco IQ help lines changed. Verified all 125 function hashes against the base, confirmed only the Cisco IQ function differed, and renewed its hash and the whole script hash in `config/components/effects.json`. The original failing check, all 156 Genie Worlds Python checks, and both `setup-installer` and `netconverter` suites passed locally after the correction.

## Native client and deployment

OpenClaw 2026.10.35 (eff307f), Node 26.15.0 and Python 3.12 ran with temporary homes on macOS. See [the harness](../../tests/cisco-iq/gateway_acceptance.py). Both Gateways used authentication, an isolated workspace and a deterministic local OpenAI-compatible provider. Neither received an owner's configuration or a model credential.

1. The first Gateway tested the actual skill loader and native bundled MCP. A preview and selective copy installed the eight upstream files byte for byte. The existing local skill remained visible on both agents. The specialist gained Cisco IQ and Border did not. The Border Code Mode catalog exposed zero MCP tools. The upgrade suite also checked rollback and preservation of unrelated files and permissions.
2. The runtime cap caused real saved references for a skill (11,749 saved bytes) and discovery (86,082 saved bytes). Same-reply loads recovered the full skill and the exact target beyond the preview among 400 entities. Discovery ran once. A new reply under the same session key could not reuse the old reference. This demonstrates one scope boundary, without inferring the cause of the reported failure.
3. The second Gateway exposed a test adapter for the trusted read owner as its only MCP capability. One Code Mode batch made three concurrent nested calls. All saw the same final status. A single allowance covered every actual backend tool invocation, including account confirmation. Handshake and tool enumeration are separate protocol operations. No raw provider credentials, independent registrations or alternative read paths were exposed to the guest.

| Gateway case | Backend calls | Result |
|---|---:|---|
| Mixed estate | 50 | 26 logical reads, 49 source pages, no retries |
| One call permitted | 1 | Account confirmation only |
| Wrong account | 1 | No business read |
| Throttled | 8 | First error stopped the run |
| Local failure already recorded by the owner | 0 | No attempted recovery through MCP |

The ordinary OpenClaw guest can catch a local error. A native per-invocation hook or concurrency cap cannot enforce a cumulative budget across arbitrary agents. The guest test adapter is a fixture. For enforcement use the [trusted read command](../../docs/CISCO-IQ.md) with one owner and no alternative execution authority. A caller able to start fresh commands or use other credentials is outside that boundary.

## Mixed evidence and costs

The [scale test](../../tests/cisco-iq/test_scale.py) covered discovery, descriptions, paged physical and virtual inventory, product and lifecycle relationships, service evidence, findings, advisories, CVEs and grouped buckets. Of 360 requested identities, 324 matched unique visible rows. Of the 324, 180 had evaluation evidence and 144 were incomplete, including null and ERROR-only cases. The other 36 were unresolved. A + B + C equals 360. There were 252 findings. Empty evidence did not establish absence of coverage or successful assessment. Retrieval time and page provenance were retained. Source freshness remained unknown.

The normal Gateway case presented 677 bytes of compact evidence from 146,130 bytes of serialized local results. Two scripted responses took 1,118 ms of Gateway time. Serialized input and output estimates were 7,282 and 133 tokens. The native reference exercise took five scripted responses and 932 ms, with 21,391 input and 418 output tokens. Both cache figures are zero because this provider has no cache. Counts use tiktoken 0.14.0, cl100k_base, on compact request messages plus tool definitions and assistant responses. These are reproducible context estimates. They cannot measure billing, wire size, live latency, model decisions, prompt-cache behavior or a production delegation speedup.

The direct run used 50 calls. Approved same-scope throttle recovery used 51 including one retry. A five-call allowance stopped at five. A repeated cursor and duplicate identity each stopped at nine, truncation at eight and an incorrect binding at one. Failed runs withheld the full-coverage conclusion. The measurement file records durations and counts for every case.

## Outstanding tenant validation

An authorized operator can follow the [operator guide](../../docs/CISCO-IQ.md) to qualify a dedicated read-only key against one expected account. Verify effective key permissions, advertised roots and exact description shapes, the nested response representation, positive coverage, findings and lifecycle examples with approved records. Require discovery and description before a direct Product query. Repeat the original Border-to-specialist workflow only under an authorized tenant policy. Record redacted counts and gaps. Never infer permissions or successful tenant acceptance from this fixture.
