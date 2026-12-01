# R15b engineering verification

## Scope

All nine engineering tasks and five success criteria passed on November 29, 2026. Spec203 covers separate named workspaces under standalone or group Border authority. The owner selected both runtimes, failover exclusively within customer-approved locations and fresh cross-provider qualification.

## Requirement traceability

| Requirement | Verification |
| --- | --- |
| FR01 · Border identity | Authenticated named session derived by the private operator bridge. Both HTTP methods require session-matching CSRF. The subject's residency digest is pinned by its standalone or quorum identity authority. |
| FR02 · Owned records | Multi-account resource list, read, create, terminal attachment, nonce lookup and cancellation. Distinct subjects with the same display name recover different workspaces. |
| FR03 · Runtime boundaries | Independent worker credentials, homes, runtime processes, OS confinement and approved worker routes for OpenClaw and Hermes. |
| FR04 · Transport | Protected ingress, existing WebSocket refusal, bounded authenticated polling, account switch and revocation before private delivery. |
| FR05 · Residency | Real rqlite voters with TLS on API and replication, exact voter membership including nonvoters, stable cohort identity, leader change, minority refusal and approved-location routing. |
| FR06 · Budgets | Transactional per-subject item, byte, active request, reserved response and daily provider-call quotas. Nonce conflict, unknown result and retry retain the original job and worker. |
| FR07 · Clients | Chrome, native VS Code extension host and iOS simulator use the same private workspace service. |
| FR08 · Upgrade | Trusted importer checks both original named authority and the original legacy binding. Source fingerprints and receipts preserve original ownership and prevent duplicates. Imported messages and attachments are restored without invoking a provider. |
| FR09 · Audit | The durable cohort audit ledger projects content-free action/outcome events into installation GAIT. Unacknowledged events remain pending. |
| FR10 · Release | Explicit private configuration, no open-lab or member path, staged until R17. |

## Admission, recovery and revocation

Two equal-display-name subjects exercised the production SQL statements, same-intent races, independent daily budgets, original-worker reconciliation, binary upload confinement and final-delivery revocation. A three-voter content cluster on one host survived leader loss. Its isolated minority refused access. A later campaign took a whole GCP Border offline and repeated recovery across providers. The opted-in workspace is available only through a named Border. Risk members have zero NetClaw human login entry points.

## Standalone and native clients

The on-prem Border ran the production protected operations service, protected HTTPS HUD and a real rqlite cohort. An original owner and an engineer had the same display name. Chrome created private conversations and a Canvas, uploaded and downloaded matching binary bytes, signed out, then proved isolation under the second account. A real VS Code extension host and iOS simulator resumed their respective Chrome conversations. An independent HTTPS client used those same accounts concurrently to run separate native model and background requests, read an owned case file and invoke a second read-only SSH command on an existing terminal. Direct peer reads, terminal input and job cancellation were refused. The 120 selected audit events were present exactly once in the local GAIT history. Each committed event retained its actor and resource reference. Separate production edit checks on both text files and Canvas covered the owning account, a foreign account, stale revisions and an idempotent retry.

The VS Code extension host edited the original Chrome Canvas, resumed its SSH terminal and round-tripped a selected binary file. On an iPhone 17 Pro simulator running iOS 26.5, Mobile saved and reopened a Unicode revision and resumed the original terminal for a second diagnostic. Native client qualification covered macOS and the iOS simulator. Physical iOS and Android devices were outside this campaign. [Client qualification](client-verification.md)

## Upgrade and original ownership

The original OpenClaw 2026.7.1-2 HUD binding and gateway produced a two-message transcript. The original Hermes v0.21.6 HUD binding and protected history companion recorded a separate two-message conversation. Both used a controlled provider. The production importer required the verified original named owner and the corresponding binding. Under that identity, each imported history matched the original roles, order and content. A second import returned the first receipt and created zero duplicates. The other account had the same display name and could neither claim nor read the messages. The private archive retains both originals.

A fresh OpenClaw gateway accepted a 68-byte PNG and a text attachment via its normal chat entry point. The gateway recorded the PNG under its private inbound media directory and linked the file to the original user's transcript. The production importer recovered the exact SHA-256 and the original text. A repeat produced one copy and the peer's direct file read was refused. This format check used a controlled identity bridge and a local SQL store. The earlier two-runtime migration exercised live named authority. A regression also covered inline image blocks, external URLs, out-of-directory media and ambiguous version-one bindings. Browser-only Canvas drafts require the original user's explicit export and upload. [Upgrade procedure](quickstart.md)

## Runtime and device checks

Two OpenClaw subjects and two Hermes subjects ran concurrently on macOS. Each was confined to its own files and provider context. Killing a worker after provider submission preserved the unknown outcome under its original request ID. A new request completed at the approved alternate. A separate Ubuntu 24.04 guest verified Linux filesystem and network confinement. Two independent SSH accounts ran bounded diagnostics against an isolated synthetic device. The campaign made zero production device changes. [Runtime qualification](runtime-verification.md)

A separate local Antares 1B CPU-model run used a common three-word output vocabulary. OpenClaw and Hermes each read a distinct synthetic case and recovered its status on a second turn. Four complete native input envelopes contained only the corresponding account's case. Earlier unrestricted model answers included incorrect classifications, and a timed-out operation retained its unknown outcome. The acceptance check measures ownership of input, history and results. Model accuracy on other diagnostics is unqualified.

## Cross-provider failover

The campaign used distinct GCP and Azure VMs and an independent on-prem voter. Before the fault a named user committed a conversation, file and Canvas through the GCP Border. After GCP confirmed the entire VM had stopped, that user signed in at Azure under the original subject. Azure recovered the original IDs and content digests, reconciled the original nonce, and committed a new conversation and file. The on-prem Border independently read both generations of content. The other named user's directory stayed private and direct reads returned 404.

Azure became the content leader. The surviving etcd voters independently agreed on the active identity authority. Azure and the on-prem Border each projected 31 distinct workspace events into their GAIT histories. The cloud exercise used a Node HTTPS client with verified TLS and signed group discovery. Interactive client and provider-worker exercises ran on premises.

Both cloud deployments, their campaign keys, local tunnels and attributable network resources were retired. The conservative combined allocation was USD 1.74264 against a USD 5 target, with zero open reservations. Final provider billing is pending. [Cloud verification](cloud-verification.md) · [Cloud receipt hashes](cloud-acceptance-20261129.json)

## Regression results

| Suite | Final result |
| --- | --- |
| Federation | 2,906 passed, 14 skipped |
| HUD including real three-voter rqlite | 574 passed |
| Isolated worker policies and claim recovery | 8 passed |
| VS Code on Node 24.19 | 230 passed, 3 skipped |
| Flutter | 535 passed, static analyzer clean |

The receipt index links each result to its original private record by SHA-256. The feature is opt-in. SSO is a separate R16 spec and fine-grained resource authorization is R17. The coordinated 2.0 release gate remains in force. [Receipt index](acceptance-20261129.json) · [Ralph review](checklists/ralph.md) · [Roadmap](../../docs/roadmap/issue-310/README.md)

Final local retirement verified zero campaign-owned workers, providers, SSH endpoints or abandoned attempts across 56 worker state directories. The client inventory verified the four standalone services stopped, five ports closed, five temporary editor profiles retired and the dedicated simulator removed. Private histories, request ledgers and receipt originals remain available for audit.
