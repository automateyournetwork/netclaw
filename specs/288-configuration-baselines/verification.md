# Configuration baseline qualification

**2026-12-21 · Local engineering review · [#533](https://github.com/automateyournetwork/netclaw/issues/533) remains open**

The ledger covers the original 114 criteria and ten from the [discovery addendum](https://github.com/automateyournetwork/netclaw/issues/533#issuecomment-7913089659). The current engineering assessment is **124 local and 0 partial** within the declared test scope. There is no independent acceptance claim. No package, client or source release follows from this report.

**Local** means a reproducible test demonstrates the stated behavior within the documented scope. **Partial** identifies a missing integration, capability or qualification even at this stage. Neither term is a customer PASS. These counts describe engineering demonstrations only. The enterprise operator still needs to verify the actual grants, production integrations, external workflows and data handling. The 14 previously partial rows now cite additional scoped evidence. No independent matrix has been changed. See the [deployment and capability guide](../../docs/CONFIGURATION-BASELINES.md).

## How to read the ledger

Each source link opens the implementation. Each E link opens the relevant check, with the test name in its title. The [ledger test](../../tests/baselines/test_acceptance.py) checks all 124 IDs, column values, source paths and referenced test names. The evidence categories describe different tests. A row can combine a unit test with a narrower integration test.

| Evidence | What ran |
|---|---|
| Unit or UI | Deterministic library or workspace fixtures, or the actual React component with an in-memory operator API |
| Git | Local private Git repository and a pinned commit, without a remote fetch |
| Analyzer | Real reachability analyzer and comparison against synthetic IOS XE configurations |
| Archive | Authorized callback fixtures and offline replay of contributor data |
| Gateway | Existing Itential NetBox service or a separate registered HTTPS workflow receiver on loopback with synthetic records |
| SDK | Real MCP stdio client and service in an isolated installation |
| Named | Actual standalone named authorization, audit and change controls with synthetic people. Where applicable, loopback HTTPS inventory, ITSM and RESTCONF peers |
| HUD | Built production HUD, temporary HTTPS origin and Chromium with three named sessions through the operator bridge |

**Protected** identifies direct browser or named-service evidence. Untested means no protected execution is claimed for that particular check. **Live** is None unless marked Replay. Replay uses previously collected observations with a test identity and clock. No live access is inferred from it. The local model used a synthetic prompt and an existing offline GGUF. All network services in the integration exercises were loopback fixtures. No live devices, hosted model, external jobs or production ITSM instances were used. No laboratory or production device configuration was changed.

## Representative outcomes

- The real HUD accepted a request for SSH version 2. A separately attested test identity approved the draft. The browser also exercised an offline model draft, a normal SSH request, a single due window and access to the recipient inbox. The administrator activated it and assessed an observed version 1. A scoped exception required another review. The original finding stayed available. An engineer with preparation rights received a denial for another tenant and had no execution control.
- The VPN example resolved a single authorized customer and VRF. BGP added the ASN question, and static routing removed it. The tests also cover two possible customers, an existing resource allocation, invalid input, wrong service selection, inadequate evidence and an invalid existing description.
- A second service used an actual R17 change adapter. The questionnaire generated an interface description, rejected an invalid value and mapped a valid proposal. The owner selected the matching captured template. An independent reviewer approved it. The test observed exactly one conditional PUT to an isolated HTTPS fixture, a changed ETag, successful readback and a fresh compliant assessment. A new policy revision before approval, claim or final send prevented all three attempted fixture changes. The existing R17 test covers a separately authorized reversal. The baseline UI cannot publish catalog templates or initiate a change.
- The installed Itential query service ran unchanged with mapped inputs and a local HTTPS inventory. Named vendor examples use controlled callbacks. The additional gateway suite used actual HTTPS with a pinned temporary certificate, three action-specific grants, job IDs, polling, restart and postcheck tests. A compatible receiver is required. A lost reply remains spent across restart. Status reads cannot replace a newer result, and provider success alone never marks a deployment verified.
- The [#481 contributor package](https://github.com/automateyournetwork/netclaw/issues/481#issuecomment-7917286636) was inspected as data. Offline replay used Genie 25.2 and the merged [Spec 287 parser handling](../287-reconcile-parser-evidence/verification.md). Under a test clock, two Case B checks matched the published next hop and egress using one local archive read and zero device, model or remote MCP calls. The refreshed replay also checked the observed static return tunnel interface from a second archived invocation. A rule requiring a return next-hop address was unknown. The two archive reads were reused without a live query. Native reachability stayed INDETERMINATE. The regression fixtures in this branch use synthetic data. No contributor transcript is included.
- A distinct analyzer test produced one blocked source and one permitted peer to the same destination and port. A noncompliant working configuration was excluded. The original verdict and recommendation remained unchanged. In a separate protected replay, desktop and mobile-width HUDs showed the route standard that blocked a recommendation. Replacing the standard with an independently approved matching version permitted review while keeping the operational verdict blocked.

## Reproduction

Run from this branch in a clean checkout with the repository prerequisites. The federation suite also needs the repository's pinned NetBox dependency. The optional browser qualification uses an installed Chromium and the existing browser-test environment.

```sh
python3 scripts/run-contract-tests.py --suite baselines --prepare
python3 scripts/run-contract-tests.py --suite n2n --prepare
python3 scripts/run-contract-tests.py --suite installer --prepare
python3 scripts/run-contract-tests.py --suite itential-gateway --prepare
npm --prefix ui/netclaw-visual ci
npm --prefix ui/netclaw-visual run build
npm --prefix ui/netclaw-visual test
.contract-test-envs/n2n/bin/python tests/baselines/qualify_hud.py \
  --browser-python .contract-test-envs/hud-browser/bin/python
.contract-test-envs/n2n/bin/python tests/n2n/qualify_reachability_hud.py --standards \
  --browser-python .contract-test-envs/hud-browser/bin/python
# Add --gguf /absolute/path/to/reviewed.gguf to qualify_hud.py for the optional local model exercise.
python3 scripts/verify-spec-artifacts.py
python3 scripts/verify-inventory-counts.py
python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability
```

## Local checks

- The baseline suite includes the registered stdio server with a real MCP client and a read-only private snapshot. Fresh installation discovered all seven tools in both protocol modes. A protected process refused the offline shortcut.
- The production frontend build completed with the existing large-chunk warning. The HUD suite had 753 passes and one skip. All 18 focused workspace and visibility checks and the authenticated Chromium run passed. Authentication used synthetic local accounts, a short-lived loopback certificate and an empty unrelated analysis grant list.
- Unit, contract, setup installer, installer, enterprise compatibility inventory, first-party MCP, FastMCP, skill limits, Itential gateway, reachability and protected reachability checks passed. The dependency, catalog, documentation, generated inventory and release metadata checks are separate from live qualification.
- All 229 baseline tests passed. The matrix links 134 distinct check symbols. An earlier focused R17 and baseline run passed 50 tests, covering authorization, the new catalog checks, RESTCONF, reviews, inventory, rollback and recovery. The complete federation suite passed again with these changes. The first isolated checkout needed the project’s reviewed NetBox dependency before running the complete suite. No installed owner service was used.
- All six MCP reconciliation surfaces, spec artifacts, inventory counts, generated catalogs, installer and testbed contracts, enterprise registry and release consistency passed. The installer discovery test now passes only the runtime bindings generated in its disposable installation. No package or client was published.
- The isolated reachability suite now collects without PYTHONPATH. The previous #538 Linux job reported an unknown member read before the signed permit. Tests reproduced that outcome using a group-writable interpreter. The contract runner now checks the interpreter with the equivalent minimal environment and selects a managed Python when needed. The exact previous runner environment could not be inspected. No production trust check changed. All 20 runner contracts passed. A separate offline uv exercise selected managed Python without modifying a group-writable test host.
- A network-isolated Linux amd64 container using Python 3.12.16 passed 71 focused named, SDK, evidence and workflow tests. The Mac hosted the container using emulation. This exercise makes no native x86 deployment claim. The Mac passed 45 focused federation checks after the discovery fix, plus the three managed pyATS tests on simulated SSH endpoints.
- Review [integration setup](../../docs/BASELINE-INTEGRATIONS.md) for capabilities, input formats, grants, limitations and the enrollment needed before live qualification.

## Remaining qualification

Continue with a protected deployment of the evidence adapters and one existing automation, then verify actor and tenant separation, receiver-side budgets, uncertain outcomes and delivery policy. Exercise the ten scenarios in [#533 part 5](https://github.com/automateyournetwork/netclaw/issues/533#issuecomment-7912997468) with separately authorized users. Validate archived and current sources under actual collection policies, including absent, stale, paged, contradictory and conflicting observations. Record independent findings separately. Keep [#472](https://github.com/automateyournetwork/netclaw/issues/472) and [#481](https://github.com/automateyournetwork/netclaw/issues/481) open for their original acceptance work.

## Draft and approve a standard

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC01 Draft a rule from a short request | Local | [policy] [workspace] | [E37] [E86] [E105] | HUD | Browser | None | Constrained wording. A free-form LLM interpreter is outside the test. |
| AC02 Convert plain text and Markdown to candidates | Local | [policy] [workspace] | [E37] [E38] [E75] | Unit | Untested | None | Other document types require an authorized converter. |
| AC03 Derive rules from an approved reference | Local | [workspace] [evidence] | [E76] [E11] [E21] | Unit | Untested | None | Requires a complete, recent, explicitly approved source record. |
| AC04 Keep source, line or observation references | Local | [policy] [workspace] | [E37] [E76] [E82] | Unit | Untested | None | Retain original material in the controlled source system. |
| AC05 Flag contradictory and ambiguous input | Local | [policy] [standards] | [E38] [E75] [E98] | UI | Untested | None | A human resolves each outstanding question. |
| AC06 Review before activation regardless of draft origin | Local | [workspace] [named] [policy] [assisted] | [E75] [E86] [E91] [E105] [E108] [E109] | HUD | Browser | None | A local model supplied two source-linked suggestions. A different named reviewer approved the draft in Chromium. No hosted model qualification. |
| AC07 Compare immutable approved versions | Local | [workspace] [standards] | [E74] [E82] | Unit | Untested | None | Diff covers changed fields in one logical standard. |
| AC08 Reactivate a prior reviewed revision | Local | [workspace] | [E74] [E83] | Unit | Untested | None | An expected-version check protects the active pointer. |

## Resolve policy

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC09 Document and validate structured JSON rules | Local | [schema] [policy] [guide] | [E34] [E36] [E39] | Unit | Untested | None | Use the supported fields and scalar types only. |
| AC10 Require scope, severity, mode and evidence | Local | [policy] | [E39] [E40] | Unit | Untested | None | A rule has one explicit evidence kind. |
| AC11 Combine organization, tenant, role and platform | Local | [policy] [workspace] | [E40] [E83] [E84] | Unit | Untested | None | Shared inheritance is selected by the installation. |
| AC12 Resolve precedence deterministically | Local | [policy] [guide] | [E40] [E41] | Unit | Untested | None | Obligations accumulate. No implicit overrides. |
| AC13 Find incompatible mandatory constraints | Local | [policy] | [E42] [E43] [E44] | Unit | Untested | None | Covers bounded operators and shared finite alternatives. |
| AC14 Preserve stronger inherited requirements | Local | [policy] | [E41] [E43] | Unit | Untested | None | Only a reviewed, scoped exception can excuse a mismatch. |
| AC15 Cite rule IDs and exact approved revisions | Local | [assessment] [service] | [E49] [E82] [E95] | Named | Named | None | A proposal digest is separate from a change approval. |

## Prepare a configuration

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC16 Resolve policy during an ordinary service request | Local | [service] [named] [reports] | [E49] [E87] [E95] [E111] [E112] [E130] | HUD | Browser | None | Supported ordinary SSH, HTTP, NTP and logging requests select rules automatically. Other intents require an approved service or clarification. |
| AC17 Request only missing values | Local | [service] [reports] | [E48] [E59] [E104] [E105] | HUD | Browser | None | Resolves known customers and explicit typed fields. |
| AC18 Use approved naming, templates and rules | Local | [service] [policy] | [E47] [E49] [E95] | Named | Named | None | Declarative facts and structured inputs only. |
| AC19 Check inventory and existing allocation conflicts | Local | [service] [evidence] | [E50] [E53] [E94] | Named | Named | None | A unique resource needs explicit allocation evidence. |
| AC20 Show dependencies, differences, checks and rollback | Local | [service] [reports] | [E49] [E100] [E105] | HUD | Browser | None | A reviewer must assess operational impact. |
| AC21 Separate preparation from deployment authority | Local | [service] [named] | [E49] [E87] [E95] [E105] | HUD | Browser | None | No execute action is exposed by the baseline UI. |
| AC22 Generate and validate a representative change | Local | [service] [gate] | [E95] | Named | Named | None | One local HTTPS description workflow. VPN generation stops at review. |

## Reuse evidence and automation

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC23 Consume authorized MCP observations | Local | [evidence] [providers] [named] | [E19] [E24] [E26] [E113] [E125] [E139] | Named | Named | Replay | Actual signed member and stdio MCP reads with a synthetic field provider. Register each enterprise source separately. |
| AC24 Preserve identity, provider, observation time and coverage | Local | [evidence] [assessment] | [E12] [E23] [E26] [E86] | Named | Named | None | Trusted sources must attest provenance. |
| AC25 Preserve pagination and incomplete scope | Local | [evidence] | [E13] [E21] [E22] [E26] | Archive | Untested | Replay | One targeted route cannot prove the table or policy. |
| AC26 Reuse inventory, discovery and memory evidence | Local | [evidence] [discovery] [providers] | [E8] [E24] [E25] [E115] [E116] [E120] | SDK | Untested | Replay | A real private memory MCP supplied a historical hint. Inventory and discovery use reviewed typed adapters. No historical fact can independently establish compliance. |
| AC27 Map validated inputs to an existing gateway service | Local | [workflow] [service] | [E62] [E73] | Gateway | Untested | None | The NetBox peer is a local HTTPS fixture. |
| AC28 Bind approved workflow and template versions | Local | [workflow] [service] | [E61] [E65] [E95] | Named | Named | None | Changes require fresh validation. |
| AC29 Reuse existing credentials through adapters | Local | [evidence] [workflow] | [E19] [E73] [E95] | Named | Named | None | No new permanent credential store. |

## Assess compliance

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC30 Decide supported rules deterministically | Local | [assessment] [policy] | [E1] [E95] | Named | Named | None | No model participates in the decision. |
| AC31 Distinguish five assessment states | Local | [assessment] | [E1] [E2] [E3] [E4] [E86] | Named | Named | None | An exception is visible as its own state. |
| AC32 Refuse false success on missing evidence | Local | [evidence] [assessment] | [E2] [E13] [E22] [E92] | Named | Named | None | Coverage must be explicit to prove absence. |
| AC33 Report unsupported methods | Local | [policy] [assessment] | [E1] [E39] | Unit | Untested | None | Unknown methods remain unassessed. |
| AC34 Cite expected and observed values per finding | Local | [assessment] [reports] | [E5] [E60] [E99] [E105] | HUD | Browser | None | Names use available approved component values. |
| AC35 Assess one resource or a bounded group | Local | [assessment] [workspace] | [E4] [E77] [E86] | Named | Named | None | The group test uses a synthetic population. |
| AC36 Report assessed and unassessed populations | Local | [assessment] [reports] | [E4] [E99] [E105] | HUD | Browser | None | Full coverage can still include violations. |
| AC37 Compare sets, prefixes and typed scalars | Local | [policy] | [E1] [E36] [E44] | Unit | Untested | None | No general equivalence for arbitrary configuration text. |

## Detect drift and produce events

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC38 Compare historical configuration observations | Local | [history] [workspace] | [E27] [E29] [E33] | Unit | Untested | None | A changed coverage set makes drift uncertain. |
| AC39 Separate compliant drift from new violations | Local | [history] | [E27] [E33] | Unit | Untested | None | Different evidence shapes are incomparable. |
| AC40 Distinguish a version change from device drift | Local | [history] | [E27] [E32] | Unit | Untested | None | Policy and device changes can coexist. |
| AC41 Retain original timestamps and policy versions | Local | [workspace] [history] | [E77] [E85] [E103] | UI | Untested | None | Bounded pages preserve prior records. |
| AC42 Authorize one scoped and rate-limited assessment window | Local | [history] [windows] | [E30] [E31] [E134] [E135] [E136] [E137] [E140] | HUD | Browser | None | A named runner can request one due window against stored observations. Private SQLite claims survive uncertain outcomes. No recurring schedule installed. |
| AC43 Filter new, changed, resolved and expired events | Local | [history] [workspace] [windows] [reports] | [E27] [E28] [E32] [E33] [E134] [E135] [E140] | HUD | Browser | None | Four event types verified across windows. A separate named recipient used the HUD inbox. No external delivery service. |

## Review exceptions

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC44 Propose and independently approve exceptions | Local | [workspace] [named] | [E77] [E86] [E105] | HUD | Browser | None | Scoped named users only. |
| AC45 Retain reason, reviewer, rule and expiry | Local | [workspace] [assessment] | [E3] [E77] [E86] | Named | Named | None | An expiry is bound to an exact revision. |
| AC46 Prevent cross-tenant and cross-resource reuse | Local | [assessment] [named] | [E3] [E86] [E89] | Named | Named | None | Requires both a tenant grant and device scope. |
| AC47 Expire suppression without altering old findings | Local | [assessment] [history] | [E3] [E28] [E77] | Unit | Untested | None | Uses trusted assessment time. |
| AC48 Prevent approval by the requester or an alias | Local | [named] [workspace] | [E74] [E86] [E91] | Named | Named | None | Distinct attested people and current grants are required. |

## Review remediation

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC49 Propose corrections for supported confirmed violations | Local | [assessment] | [E5] [E60] [E86] | Named | Named | None | Unknown evidence yields no fix. |
| AC50 Include impact, dependencies, verification and rollback | Local | [assessment] [reports] | [E5] [E60] [E105] | HUD | Browser | None | No script or side effect is generated. |
| AC51 Apply standards to an actual reachability recommendation | Local | [assessment] [named] [reach] [panel] | [E6] [E7] [E131] [E132] [E138] | HUD | Browser | None | Approved route policy joined the actual protected recommendation at disclosure. Exact prefix, source, VRF, context and cited intent required. Other recommendations still need typed proposals. |
| AC52 Keep path verdict and compliance independent | Local | [assessment] | [E6] [E7] | Analyzer | Untested | None | A compliant standard cannot prove a working path. |
| AC53 Reject a working but noncompliant comparison | Local | [assessment] | [E7] | Analyzer | Untested | None | Requires a usable matching analysis and scoped evidence. |
| AC54 Keep remediation advisory | Local | [assessment] [gate] | [E5] [E7] [E95] | Named | Named | None | A separate existing change process owns any effect. |

## Inspect and protect operator data

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC55 Browse permitted versions, rules, drafts and exceptions | Local | [dashboard] [standards] | [E82] [E96] [E105] | HUD | Browser | None | Standalone named operator workspace. |
| AC56 Create, review and manage standards in the HUD | Local | [standards] [named] | [E97] [E98] [E105] | HUD | Browser | None | Only approved revisions can be activated. |
| AC57 Display findings and supporting evidence | Local | [reports] | [E99] [E105] | HUD | Browser | None | Sanitized normalized facts only. |
| AC58 Inspect policy, validation and exceptions on proposals | Local | [reports] [service] | [E87] [E100] [E105] | HUD | Browser | None | No submission permission is implied. |
| AC59 Isolate tenants and clear stale responses | Local | [named] [dashboard] | [E86] [E88] [E89] [E101] [E102] [E105] | HUD | Browser | None | Authenticated local denial includes a 403 for a different tenant. |
| AC60 Publish only generic organizational rules | Local | [sources] [policy] [workspace] | [E83] [E84] | Unit | Untested | None | No shared resource inventory. Reviewers must still reject private free text. |
| AC61 Preserve protected tool and resource boundaries | Local | [named] [gate] | [E87] [E89] [E94] | Named | Named | None | Only explicit standalone grants were exercised. |
| AC62 Fail closed when protected execution is unavailable | Local | [server] [named] | [E46] [E89] | Named | Named | None | The offline server refuses protected mode. |

## Exchange definitions

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC63 Import and export structured definitions | Local | [sources] [workspace] | [E74] [E80] [E83] | Git | Untested | None | An imported version is a new draft. |
| AC64 Read a private pinned Git revision | Local | [sources] [workspace] | [E79] [E80] | Git | Untested | None | The owner supplies a local mirror and full commit ID. |
| AC65 Keep unreviewed Git changes inactive | Local | [sources] [workspace] | [E80] | Git | Untested | None | Independent review and activation remain separate. |
| AC66 Report invalid definitions and sync failures | Local | [sources] [policy] | [E34] [E39] [E80] | Git | Untested | None | No pull, remote write or checkout occurs. |
| AC67 Maintain standards without changing source | Local | [workspace] [standards] | [E74] [E86] [E105] | HUD | Browser | None | Definitions are managed as tenant data. |

## Enforce policy during change

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC68 Feed validation into an existing change process | Local | [gate] [catalog] [reviews] | [E93] [E95] | Named | Named | None | Owner-selected standalone RESTCONF interface descriptions only. |
| AC69 Enforce mandatory checks at the trusted boundary | Local | [gate] [reviews] | [E92] [E93] [E94] | Named | Named | None | Recheck at approval, claim and final send. No new member commands. |
| AC70 Block failed validation | Local | [service] [gate] | [E53] [E92] [E95] | Named | Named | None | Approval cannot replace evidence or waive a conflict. |
| AC71 Revalidate drifted targets, templates and standards | Local | [workflow] [gate] | [E65] [E92] [E93] [E94] [E107] | Named | Named | None | Policy revision drift alone invalidates authorization. |
| AC72 Evaluate intended post-change configuration | Local | [workflow] [assessment] | [E67] [E70] [E72] [E95] | Named | Named | None | Fresh readback and independent operational proof are separate. |
| AC73 Retain existing approval and reversal controls | Local | [gate] [reviews] | [E93] [E95] [E106] [E107] | Named | Named | None | The reversal test uses the original R17 loopback path. No automatic rollback. |

## Protect and audit data

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC74 Reject authority in documents and templates | Local | [schema] [policy] [named] | [E35] [E39] [E52] [E78] [E89] | Named | Named | None | Only a trusted host supplies identity. |
| AC75 Exclude recognized credential and key material | Local | [schema] [evidence] [sources] [providers] | [E11] [E35] [E82] [E86] [E110] [E109] [E117] [E124] | Named | Named | None | Restricted projections, recognized key and credential forms, unsupported model lines and gateway credentials checked. The source must still exclude opaque or mislabeled secrets. |
| AC76 Audit distinct lifecycle actors and digests | Local | [named] [reviews] | [E86] [E90] | Named | Named | None | Private source text and session values stay out of GAIT. |
| AC77 Restrict evaluation to typed data | Local | [schema] [service] | [E35] [E52] [E56] | Unit | Untested | None | No general-purpose template evaluator. |
| AC78 Isolate shared rules and private evidence | Local | [named] [sources] [dashboard] | [E84] [E86] [E88] [E102] [E105] | HUD | Browser | None | No model receives the protected source. Hosted model qualification is separate. |
| AC79 Select applicable policy before producing a proposal | Local | [policy] [service] | [E40] [E49] [E87] | Named | Named | None | The deterministic engine sends no repository to a model. |

## Bound and extend integrations

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC80 Bound device, cost, call, time and concurrency use | Local | [evidence] [history] [providers] [windows] [gateway] | [E14] [E15] [E20] [E30] [E31] [E118] [E126] [E135] [E124] | Named | Named | None | Signed resource reads use shared time, device, command, tool and result limits. Windows cap rate, concurrency and rules. Deterministic checks make zero model calls. |
| AC81 Check freshness and scope before reuse | Local | [evidence] | [E12] [E14] [E17] [E24] [E25] | Archive | Untested | Replay | Revoking either archive or provider access stops reuse. |
| AC82 Document additional adapter contracts | Local | [evidence] [guide] | [E14] [E19] [E24] [E26] | Archive | Untested | Replay | Platforms must supply exact argument validation and normalization. |

## Qualify the supported surface

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC83 Document supported capabilities and gaps | Local | [guide] | [E1] [E11] [E26] [E73] [E95] | Named | Named | None | See the operator matrix and qualification limits. |
| AC84 Cover success, refusal, stale and conflicting inputs | Local | [policy] [evidence] [gate] | [E4] [E13] [E25] [E43] [E89] [E92] [E93] | Named | Named | None | Local regression evidence only. |
| AC85 Demonstrate authenticated protected operation | Local | [named] [dashboard] | [E86] [E87] [E105] | HUD | Browser | None | Real local sessions and TLS with synthetic identities and evidence. |
| AC86 Demonstrate creation through validated generation | Local | [workspace] [service] [gate] | [E87] [E95] [E105] | HUD | Browser | None | The local named flow also exercises a conditional fixture change. |
| AC87 Demonstrate coverage, exceptions and drift | Local | [history] [assessment] | [E4] [E27] [E28] [E77] [E105] | HUD | Browser | None | Expiry and group cases use controlled timestamps and data. |
| AC88 Distinguish evidence classes and limitations | Local | [guide] | [E45] [E73] [E95] [E105] | HUD | Browser | None | No live lab or production deployment qualification. |

## Name services and resolve inputs

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC89 Configure ordered multipart names and conditions | Local | [service] | [E47] [E56] [E95] | Named | Named | None | Finite character classes and explicit lengths. |
| AC90 Generate and validate exact names and descriptions | Local | [service] [assessment] | [E47] [E55] [E60] | Unit | Untested | None | An unresolved component remains unknown. |
| AC91 Define reusable service questionnaires | Local | [service] [standards] | [E48] [E56] [E87] | Named | Named | None | Conditions depend on earlier typed parameters. |
| AC92 Ask adaptively for missing required inputs | Local | [service] [reports] | [E48] [E104] [E105] | HUD | Browser | None | The user can revise defaults and conditional choices. |
| AC93 Resolve technical inputs from approved sources | Local | [service] [evidence] [providers] | [E50] [E54] [E57] [E95] [E120] [E115] [E130] | Named | Named | None | VPN inventory and dependency fields resolved over stdio. Signed reads supplied the SSH before-state. Deployed inventories require reviewed bindings. |
| AC94 Resolve customer, VRF and device within authorized scope | Local | [service] | [E50] [E59] [E87] [E105] | HUD | Browser | None | Tenant selection precedes lookup. Cross-tenant search is intentionally unavailable. |
| AC95 Ask when customer, service or VRF is ambiguous | Local | [service] [reports] | [E50] [E58] [E59] [E104] | UI | Untested | None | Conflicting selections cannot authorize a proposal. |
| AC96 Identify inventory, observation, user and default inputs | Local | [service] [reports] | [E49] [E54] [E57] [E105] | HUD | Browser | None | Only supported evidence inputs have detailed citations. |
| AC97 Recompute dependencies when answers change | Local | [service] [reports] | [E48] [E87] [E105] | HUD | Browser | None | Changing BGP to static removes the ASN. |
| AC98 Prevent incomplete requests from appearing ready | Local | [service] [reports] | [E48] [E51] [E53] [E87] | Named | Named | None | A validated proposal remains unauthorized. |
| AC99 Demonstrate a natural-language service request | Local | [service] [reports] | [E59] [E87] [E95] [E105] | HUD | Browser | None | VPN preparation and an interface description are representative. |

## Define workflows

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC100 Associate a service and approved workflow | Local | [workflow] [standards] | [E61] [E87] [E95] | Named | Named | None | The owner selects the deployment binding. |
| AC101 Validate a versioned schema and parameter map | Local | [workflow] | [E61] [E62] [E95] | Named | Named | None | Explicit fields and bounded nested destinations. |
| AC102 Discover a workflow schema through a trusted adapter | Local | [workflow] [gateway] | [E62] [E63] [E73] [E122] [E124] | Gateway | Untested | None | A registered HTTPS receiver returned an exact versioned schema. Native vendor-specific discovery needs an enrolled adapter. |
| AC103 Use a reviewed manual schema | Local | [workflow] | [E61] [E95] | Named | Named | None | Unsupported constraints stop import. |
| AC104 Generate the approved workflow inputs | Local | [workflow] [service] | [E61] [E73] [E95] | Named | Named | None | Real CLI and named adapter exercised with local peers. |
| AC105 Require complete and valid mandatory parameters | Local | [workflow] [service] | [E51] [E53] [E61] [E65] | Unit | Untested | None | Missing mappings block generation or dispatch. |

## Authorize, execute and verify

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC106 Keep preparation independent of execution | Local | [workflow] [named] | [E64] [E87] [E95] | Named | Named | None | A preparer can validate without a change grant. |
| AC107 Separate service, change and execution permissions | Local | [workflow] [gateway] | [E64] [E65] [E95] [E122] [E123] | Named | Named | None | Distinct permissions and a current independent change admission at the host. The named change and HTTPS workflow tests use separate controlled receivers. |
| AC108 Restrict exact workflow binding and target | Local | [workflow] [gate] | [E64] [E65] [E94] [E95] | Named | Named | None | The only named change adapter tested is the approved description leaf. |
| AC109 Reapprove material changes | Local | [workflow] [reviews] | [E65] [E93] [E95] | Named | Named | None | Changed policy or inputs cannot reuse approval. |
| AC110 Retain operation IDs and monotone external states | Local | [workflow] [reviews] [gateway] | [E68] [E69] [E71] [E95] [E122] [E123] | Gateway | Untested | None | The local HTTPS service issued an external ID. After restart the client polled running and terminal results without resubmission. |
| AC111 Preserve uncertain outcomes across restart | Local | [workflow] [reviews] | [E66] [E71] [E107] | Named | Named | None | No automatic retry of an ambiguous send. |
| AC112 Separate submission, completion and verification | Local | [workflow] | [E67] [E68] [E70] [E72] [E95] | Named | Named | None | An accepted job or stale readback cannot establish deployment success. |
| AC113 Demonstrate a complete representative automation | Local | [service] [workflow] [gate] | [E73] [E95] | Named | Named | None | Real checked-in adapter and verified local HTTPS update. No hosted automation or physical deployment. |
| AC114 Allow a preparer without an execution grant | Local | [named] [reports] | [E87] [E95] [E105] | HUD | Browser | None | Both the UI and the trusted workflow enforce separation. |

## Discover and review patterns

| Requirement | Result | Source | Checks | Integration | Protected | Live | Scope or prerequisite |
|---|---|---|---|---|---|---|---|
| AC115 Start discovery on selected authorized populations | Local | [discovery] [workspace] [providers] | [E8] [E81] [E133] | Named | Named | None | A two-device synthetic sample joined one fresh private export and one granted MCP backup read. |
| AC116 Reuse authorized data before additional collection | Local | [discovery] [evidence] [providers] [named] | [E8] [E19] [E24] [E81] [E133] [E121] [E114] [E116] | Named | Named | Replay | Current private and archive facts precede remote lookups. A repeated protected discovery rejects changed facts. Vendor and remote enterprise deployment remain unverified. |
| AC117 Group by platform, role, service and tenant | Local | [discovery] | [E8] [E10] | Unit | Untested | None | Mixed tenants and duplicate resources are refused. |
| AC118 Classify recurring and variable facts | Local | [discovery] | [E8] [E9] | Unit | Untested | None | Normalized fields only. Frequency is not authority. |
| AC119 Report prevalence, coverage and deviations | Local | [discovery] | [E8] [E10] | Unit | Untested | None | Unknown resources remain in coverage totals. |
| AC120 Prevent automatic mandatory activation | Local | [discovery] [workspace] | [E9] [E81] | Unit | Untested | None | Every discovered rule starts advisory. |
| AC121 Offer separate scoped alternatives | Local | [discovery] | [E9] | Unit | Untested | None | A reviewer selects and validates a pattern. |
| AC122 Support review, revision, rejection and evidence requests | Local | [workspace] [standards] | [E74] [E75] [E81] [E98] | UI | Untested | None | Discovery enters the same pending review lifecycle. |
| AC123 Suggest service templates and typed inputs | Local | [discovery] [service] | [E8] [E48] | Unit | Untested | None | Inferred variables are candidates. A reviewer must supply conditional business rules. |
| AC124 Propose incremental revisions without changing active policy | Local | [discovery] [workspace] | [E9] [E74] [E81] | Unit | Untested | None | Changed observations invalidate stale proposal selections. |

[policy]: ../../mcp-servers/baseline-mcp/baselines/policy.py
[service]: ../../mcp-servers/baseline-mcp/baselines/service.py
[assessment]: ../../mcp-servers/baseline-mcp/baselines/assessment.py
[evidence]: ../../mcp-servers/baseline-mcp/baselines/evidence.py
[discovery]: ../../mcp-servers/baseline-mcp/baselines/discovery.py
[history]: ../../mcp-servers/baseline-mcp/baselines/history.py
[workflow]: ../../mcp-servers/baseline-mcp/baselines/workflow.py
[workspace]: ../../mcp-servers/baseline-mcp/baselines/workspace.py
[schema]: ../../mcp-servers/baseline-mcp/baselines/schema.py
[sources]: ../../mcp-servers/baseline-mcp/baselines/sources.py
[server]: ../../mcp-servers/baseline-mcp/server.py
[guide]: ../../docs/CONFIGURATION-BASELINES.md
[named]: ../../mcp-servers/protocol-mcp/bgp/federation/named_baseline.py
[gate]: ../../mcp-servers/protocol-mcp/bgp/federation/named_baseline.py
[reviews]: ../../mcp-servers/protocol-mcp/bgp/federation/named_reviews.py
[catalog]: ../../mcp-servers/protocol-mcp/bgp/federation/resource_catalog.py
[dashboard]: ../../ui/netclaw-visual/src/dashboard/BaselineWorkspace.jsx
[reports]: ../../ui/netclaw-visual/src/dashboard/BaselineReports.jsx
[standards]: ../../ui/netclaw-visual/src/dashboard/BaselineStandards.jsx
[assisted]: ../../tests/baselines/qualify_model.py
[providers]: ../../mcp-servers/baseline-mcp/baselines/providers.py
[windows]: ../../mcp-servers/protocol-mcp/bgp/federation/named_baseline_windows.py
[gateway]: ../../mcp-servers/baseline-mcp/baselines/gateway.py
[reach]: ../../mcp-servers/protocol-mcp/bgp/federation/named_reachability.py
[panel]: ../../ui/netclaw-visual/src/dashboard/ReachabilityPanel.jsx

[E1]: ../../tests/baselines/test_assessment.py#L24 "test_semantic_evaluation"
[E2]: ../../tests/baselines/test_assessment.py#L32 "test_absence_requires_explicit_coverage"
[E3]: ../../tests/baselines/test_assessment.py#L43 "test_exact_time_limited_exception_and_scope"
[E4]: ../../tests/baselines/test_assessment.py#L56 "test_conflict_blocks_assessment_and_group_reports_unknown"
[E5]: ../../tests/baselines/test_assessment.py#L70 "test_remediation_cites_exact_violation_and_withholds_unknown"
[E6]: ../../tests/baselines/test_assessment.py#L79 "test_reference_and_operational_findings_remain_separate"
[E7]: ../../tests/baselines/test_assessment.py#L95 "test_known_working_comparison_still_needs_standards_and_target_checks"
[E8]: ../../tests/baselines/test_discovery.py#L19 "test_comparable_scopes_preserve_outliers_partial_and_variable_fields"
[E9]: ../../tests/baselines/test_discovery.py#L45 "test_multiple_alternatives_and_incremental_proposals_never_activate"
[E10]: ../../tests/baselines/test_discovery.py#L56 "test_rejects_cross_tenant_duplicates_small_samples_and_expired_evidence"
[E11]: ../../tests/baselines/test_evidence.py#L11 "test_only_safe_reusable_configuration_is_returned"
[E12]: ../../tests/baselines/test_evidence.py#L26 "test_no_unscoped_evidence"
[E13]: ../../tests/baselines/test_evidence.py#L31 "test_no_inference_from_omission_or_conflict"
[E14]: ../../tests/baselines/test_evidence.py#L58 "test_authorization_precedes_budget_and_every_cache_hit"
[E15]: ../../tests/baselines/test_evidence.py#L79 "test_reserve_before_dispatch_and_no_fallback"
[E17]: ../../tests/baselines/test_evidence.py#L99 "test_withdrawal_during_call_withholds_results"
[E19]: ../../tests/baselines/test_evidence.py#L123 "test_managed_route_broker_retains_exact_question_and_no_second_read"
[E20]: ../../tests/baselines/test_evidence.py#L144 "test_budget_scope_cannot_be_forged"
[E21]: ../../tests/baselines/test_evidence.py#L159 "test_ambiguous_ios_input_does_not_establish_compliance"
[E22]: ../../tests/baselines/test_evidence.py#L164 "test_unsupported_fields_and_empty_raw_text_cannot_prove_absence"
[E23]: ../../tests/baselines/test_evidence.py#L170 "test_duplicate_evidence_ids_require_type_preserving_equality"
[E24]: ../../tests/baselines/test_evidence.py#L177 "test_historical_route_reuse_reauthorizes_both_sources_without_a_device_read"
[E25]: ../../tests/baselines/test_evidence.py#L205 "test_reuse_never_automatically_queries_again_on_failure"
[E26]: ../../tests/baselines/test_evidence.py#L227 "test_routing_decision_supports_only_the_observed_destination_and_vrf"
[E27]: ../../tests/baselines/test_history.py#L16 "test_drift_cause_and_event_types"
[E28]: ../../tests/baselines/test_history.py#L36 "test_expired_exception_is_independent_of_config_drift"
[E29]: ../../tests/baselines/test_history.py#L47 "test_no_assumed_resolution_for_missing_observation"
[E30]: ../../tests/baselines/test_history.py#L58 "test_due_run_checks_scope_authority_and_rate"
[E31]: ../../tests/baselines/test_history.py#L80 "test_concurrent_and_interrupted_checks_preserve_claim"
[E32]: ../../tests/baselines/test_history.py#L96 "test_event_identity_keeps_both_policy_owners_and_service"
[E33]: ../../tests/baselines/test_history.py#L108 "test_coverage_changes_cannot_establish_drift_or_policy_remediation"
[E34]: ../../tests/baselines/test_policy.py#L13 "test_strict_input"
[E35]: ../../tests/baselines/test_policy.py#L21 "test_secret_or_executable_material_cannot_be_reused"
[E36]: ../../tests/baselines/test_policy.py#L27 "test_no_implicit_coercion_and_deterministic_hashes"
[E37]: ../../tests/baselines/test_policy.py#L42 "test_candidate_is_traceable_and_never_activated"
[E38]: ../../tests/baselines/test_policy.py#L50 "test_document_ambiguities_are_explicit_without_echo"
[E39]: ../../tests/baselines/test_policy.py#L62 "test_invalid_definitions_are_rejected"
[E40]: ../../tests/baselines/test_policy.py#L67 "test_scope_and_pinned_versions_are_deterministic"
[E41]: ../../tests/baselines/test_policy.py#L84 "test_specific_rule_cannot_weaken_a_mandatory_ancestor"
[E42]: ../../tests/baselines/test_policy.py#L91 "test_mandatory_incompatibility_is_detected_even_across_ids"
[E43]: ../../tests/baselines/test_policy.py#L108 "test_joint_mandatory_constraints_are_considered_as_a_whole"
[E44]: ../../tests/baselines/test_policy.py#L117 "test_compatible_prefix_spelling_is_not_a_policy_conflict"
[E45]: ../../tests/baselines/test_server.py#L19 "test_registered_stdio_read_only_workflow"
[E46]: ../../tests/baselines/test_server.py#L86 "test_protected_process_cannot_fall_back"
[E47]: ../../tests/baselines/test_service.py#L17 "test_multipart_naming_conditions_and_literal_validation"
[E48]: ../../tests/baselines/test_service.py#L26 "test_questionnaire_only_missing_and_recomputed"
[E49]: ../../tests/baselines/test_service.py#L39 "test_approved_service_preparation_is_not_a_deployment"
[E50]: ../../tests/baselines/test_service.py#L53 "test_ambiguous_inventory_and_unknown_requests_never_choose_for_caller"
[E51]: ../../tests/baselines/test_service.py#L69 "test_invalid_answer_blocks_validation"
[E52]: ../../tests/baselines/test_service.py#L74 "test_unknown_or_hostile_fields"
[E53]: ../../tests/baselines/test_service.py#L80 "test_conflicts_gaps_missing_dependencies_and_mandatory_failures"
[E54]: ../../tests/baselines/test_service.py#L88 "test_parameter_from_evidence_is_qualified"
[E55]: ../../tests/baselines/test_service.py#L97 "test_existing_name_evaluated_against_authorized_parts"
[E56]: ../../tests/baselines/test_service.py#L105 "test_invalid_templates_are_rejected_during_review"
[E57]: ../../tests/baselines/test_service.py#L112 "test_editable_fields_do_not_turn_trusted_evidence_into_user_input"
[E58]: ../../tests/baselines/test_service.py#L126 "test_request_cannot_silently_select_a_different_workflow"
[E59]: ../../tests/baselines/test_service.py#L139 "test_generic_customer_prompt_uses_authorized_population_and_asks_only_when_needed"
[E60]: ../../tests/baselines/test_service.py#L154 "test_invalid_description_returns_the_expected_value_and_precise_remediation"
[E61]: ../../tests/baselines/test_workflow.py#L34 "test_manual_nested_schema_and_conditional_fields"
[E62]: ../../tests/baselines/test_workflow.py#L48 "test_existing_itential_netbox_service_receives_actual_declared_inputs"
[E63]: ../../tests/baselines/test_workflow.py#L78 "test_discovery_requires_current_grant_and_exact_schema"
[E64]: ../../tests/baselines/test_workflow.py#L105 "test_execution_and_submissions_are_separate_authorities"
[E65]: ../../tests/baselines/test_workflow.py#L120 "test_reauthorize_fresh_binding_and_changes_immediately_before_send"
[E66]: ../../tests/baselines/test_workflow.py#L135 "test_uncertain_result_is_spent_across_restart_and_ambiguous_reply"
[E67]: ../../tests/baselines/test_workflow.py#L155 "test_completed_job_requires_independent_intent_and_verification"
[E68]: ../../tests/baselines/test_workflow.py#L196 "test_job_progress_and_verification_survive_restart_without_second_send"
[E69]: ../../tests/baselines/test_workflow.py#L232 "test_job_read_is_exact_authorized_and_monotone"
[E70]: ../../tests/baselines/test_workflow.py#L260 "test_job_verification_requires_exact_fresh_independent_readback"
[E71]: ../../tests/baselines/test_workflow.py#L273 "test_job_refresh_cannot_overwrite_a_newer_result_or_leave_a_lost_send"
[E72]: ../../tests/baselines/test_workflow.py#L293 "test_prechange_facts_cannot_satisfy_mandatory_postcheck"
[E73]: ../../tests/baselines/test_workflow.py#L305 "test_packaged_gateway_query_over_verified_loopback_https"
[E74]: ../../tests/baselines/test_workspace.py#L56 "test_independent_exact_review_and_restore_without_device_access"
[E75]: ../../tests/baselines/test_workspace.py#L82 "test_questions_reject_approval_and_allow_successor"
[E76]: ../../tests/baselines/test_workspace.py#L96 "test_approved_reference_requires_authorized_explicit_source"
[E77]: ../../tests/baselines/test_workspace.py#L108 "test_scope_exceptions_history_and_expiration"
[E78]: ../../tests/baselines/test_workspace.py#L133 "test_no_role_injection_cross_tenant_or_unprotected_execution"
[E79]: ../../tests/baselines/test_workspace.py#L148 "test_private_reviewed_source_only"
[E80]: ../../tests/baselines/test_workspace.py#L167 "test_git_import_pins_commit_and_requires_review"
[E81]: ../../tests/baselines/test_workspace.py#L192 "test_discovery_always_recomputed_and_never_activates"
[E82]: ../../tests/baselines/test_workspace.py#L209 "test_read_only_inspection_exposes_review_provenance_without_session_material"
[E83]: ../../tests/baselines/test_workspace.py#L226 "test_inherited_version_is_readable_but_cannot_be_activated_or_replaced_in_tenant"
[E84]: ../../tests/baselines/test_workspace.py#L238 "test_shared_source_never_reads_a_private_reference_or_discovers_targets"
[E85]: ../../tests/baselines/test_workspace.py#L253 "test_history_uses_bounded_stable_pages_and_rechecks_resource"
[E86]: ../../tests/n2n/test_named_baseline_288.py#L89 "test_real_named_lifecycle_isolation_expiration_and_audit"
[E87]: ../../tests/n2n/test_named_baseline_288.py#L125 "test_protected_vpn_questionnaire_and_only_preparation"
[E88]: ../../tests/n2n/test_named_baseline_288.py#L143 "test_revocation_during_source_read_stops_release"
[E89]: ../../tests/n2n/test_named_baseline_288.py#L155 "test_device_deny_identity_and_protected_fail_closed"
[E90]: ../../tests/n2n/test_named_baseline_288.py#L173 "test_audit_correlates_approval_to_original_independent_requester"
[E91]: ../../tests/n2n/test_named_baseline_288.py#L187 "test_grant_change_invalidates_opened_review_and_removes_requester_authority"
[E92]: ../../tests/n2n/test_baseline_gate_288.py#L53 "test_missing_conflicting_and_incomplete_checks_refuse_a_real_named_plan"
[E93]: ../../tests/n2n/test_baseline_gate_288.py#L82 "test_real_named_gate_checks_policy_through_last_conditional_send"
[E94]: ../../tests/n2n/test_baseline_gate_288.py#L137 "test_binding_requires_active_description_rule_exact_inventory_and_explicit_tenant_grants"
[E95]: ../../tests/n2n/test_baseline_gate_288.py#L161 "test_provision_description_from_questionnaire_through_real_local_readback"
[E96]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L56 "a tenant reader has scoped views, no mutation controls and no persisted findings"
[E97]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L68 "independent review is bound to the displayed digest without rendering a confirmation"
[E98]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L84 "a changed draft or an unanswered clarification cannot be approved"
[E99]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L93 "assessment presents missing coverage separately from observed violations and drift"
[E100]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L108 "questionnaire sends typed answers and clears a proposal when the request changes"
[E101]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L131 "a denied read clears prior data and never relays arbitrary server text"
[E102]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L140 "an in-flight read cannot repopulate a switched tenant or account"
[E103]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L154 "history requests earlier results using the same selected resource"
[E104]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L165 "a confirmed customer stays selected during subsequent questions"
[E105]: ../../tests/baselines/exercise_hud.py#L11 "exercise"
[E106]: ../../tests/n2n/test_named_restconf_206.py#L161 "test_real_read_approval_conditional_put_verify_and_independent_reversal"
[E107]: ../../tests/n2n/test_named_restconf_206.py#L220 "test_faults_preserve_original_and_never_retry"
[E108]: ../../tests/baselines/test_assisted.py#L16 "test_model_output_must_pass_the_complete_independent_lifecycle"
[E109]: ../../tests/baselines/test_assisted.py#L32 "test_model_cannot_assert_approval_hide_cross_line_conflict_or_store_instructions"
[E110]: ../../tests/baselines/test_assisted.py#L56 "test_credential_or_key_markers_are_rejected_in_both_key_and_value"
[E111]: ../../tests/baselines/test_service.py#L165 "test_management_request_resolves_current_policy_without_a_template"
[E112]: ../../tests/baselines/test_service.py#L196 "test_ordinary_requests_preserve_members_and_require_applicable_rules"
[E113]: ../../tests/baselines/test_providers.py#L74 "test_registered_stdio_collects_only_required_fields_and_measures_actual_cost"
[E114]: ../../tests/baselines/test_providers.py#L88 "test_approved_archive_and_local_export_precede_adapter_no_second_read"
[E115]: ../../tests/baselines/test_providers.py#L100 "test_discovery_inventory_inputs_fill_missing_values_without_replacing_known_inventory"
[E116]: ../../tests/baselines/test_providers.py#L112 "test_memory_uses_existing_private_store_only_as_a_hint"
[E117]: ../../tests/baselines/test_providers.py#L136 "test_untrusted_response_never_becomes_configuration"
[E118]: ../../tests/baselines/test_providers.py#L154 "test_cross_domain_and_wrong_grant_and_no_overrun"
[E120]: ../../tests/baselines/test_providers.py#L177 "test_service_resolves_technical_inputs_from_scoped_mcp"
[E121]: ../../tests/baselines/test_providers.py#L199 "test_archive_precedes_memory_and_device_even_when_a_remote_binding_comes_first"
[E122]: ../../tests/baselines/test_gateway.py#L111 "test_discovered_definition_distinct_submission_permissions_and_durable_status"
[E123]: ../../tests/baselines/test_gateway.py#L152 "test_ambiguous_response_remains_spent_across_restart"
[E124]: ../../tests/baselines/test_gateway.py#L178 "test_denied_budget_wrong_tls_enrollment_and_binding_never_send"
[E125]: ../../tests/n2n/test_baseline_providers_288.py#L65 "test_reuses_named_signed_reads_for_missing_policy_fields_only"
[E126]: ../../tests/n2n/test_baseline_providers_288.py#L89 "test_fail_closed_on_revocation_or_projection_change"
[E130]: ../../tests/n2n/test_baseline_providers_288.py#L155 "test_ordinary_request_uses_named_policy_and_exact_member_read"
[E131]: ../../tests/n2n/test_baseline_providers_288.py#L210 "test_confirmed_route_advice_uses_active_standards_without_changing_verdict"
[E132]: ../../tests/n2n/test_baseline_providers_288.py#L231 "test_unavailable_or_mismatched_standards_cannot_validate_advice"
[E133]: ../../tests/n2n/test_baseline_providers_288.py#L245 "test_protected_discovery_rechecks_the_sample_and_reuses_fresh_exports"
[E134]: ../../tests/n2n/test_baseline_windows_288.py#L42 "test_explicit_windows_send_only_change_metadata_to_authorized_recipient"
[E135]: ../../tests/n2n/test_baseline_windows_288.py#L82 "test_plan_selection_limits_and_current_permissions"
[E136]: ../../tests/n2n/test_baseline_windows_288.py#L111 "test_changed_window_is_fenced_and_cannot_publish"
[E137]: ../../tests/n2n/test_baseline_windows_288.py#L130 "test_window_journal_and_scope_are_private_even_before_first_assessment"
[E138]: ../../tests/n2n/exercise_reachability_hud.py#L11 "exercise"
[E139]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L186 "named checks bind one explicitly selected profile and clear it across tenants"
[E140]: ../../ui/netclaw-visual/src/dashboard/baselines.test.js#L204 "window requests never inherit manual target selection, service or a member profile"
