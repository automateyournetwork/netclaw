# Named diagnostic delegation and original receipt verification

On 2026-12-03, a named account at an origin Border requested a subnet calculation for `192.0.2.0/28`. The receiving member returned 14 usable addresses. OpenClaw and Hermes member installations each completed a cross-organization request and two requests within one HA group, one before a leader change and one afterward. Each permitted operation generated exactly one native MCP tool call. The evidence covers the deterministic subnet worker. Model inference, device configuration and approval of changes have separate acceptance records.

## Runtime and authority

The cross-organization campaigns used two independent, three-voter etcd groups on loopback, distinct root-signed manifests and scoped mTLS etcd credentials. The inter-Border eN2N channel pinned both organizations and verified TLS exporter possession. The member proved possession of its enrolled key on iN2N. Each campaign instantiated the machine member through `protected_service.from_service` with its private schema-2 profile. The Border operation services ran in the local qualification driver against those real voters and channels.

The origin checked the named account's current session and resource grant. Cross-organization requests additionally required an explicit outbound `named_export` and the receiving organization's independent inbound `grant`. Both grant documents selected `named_diagnose`, the permitted machine member and `subnet_calculator`. The receiver learned a pairwise organization-scoped identity. The origin retained the named identity and its correlation with the original operation privately.

The member verified the child assertion, exact tool call, enrollment and local read ceiling. Its native MCP writer obtained an online challenge response against the original named authority after the MCP transport was ready. The writer checked the remaining wall and monotonic time and the local grant again immediately before its POSIX pipe handoff. Reconciliation reads the stored, member-signed result. The member persists and signs its acknowledgment of the Border's acceptance. On the external route that acceptance also commits the origin organization's signed acknowledgment.

The grouped Hermes profile uses the existing validated runtime selector in an explicitly enabled, diagnostic-only mode. Its factory registered six machine RPCs for named catalog, internal and external submission and result lookup, and acknowledgment. The campaign explicitly exercised the legacy HA submit refusal. The protected role launch contract and service environment must both opt in with `NETCLAW_R17_NAMED_EXECUTION=1`.

## Original evidence

Digests are SHA-256 of the canonical signed document, including its signature. The ACK column identifies the executing member's signed acknowledgment confirmation.

| Member and route | Original operation | Member result SHA-256 | ACK confirmation SHA-256 |
| --- | --- | --- | --- |
| OpenClaw, eN2N then iN2N | `f76bbb2d-43ac-4b8a-959e-0a83085c1a8f` | `79e012617a6c9cdc8bbd2f34f6472a401dc8d43280126f35b06e91858d271e45` | `63a2295baea7e1aa526400a10de4f9a55daf92c8c999ff5bde95fb6762edcece` |
| OpenClaw, same-group iN2N | `7b50f208-9e24-5468-a702-f0ed3c8e71e5` | `54280625e9f781b1e5d15c0f700607c95acc3e626e4e411c8add0b004b8f2965` | `19c4c26602101d1466e038e5588eb19cfff5cdf2e6750b7c7bf09ca3f02fc1d0` |
| Hermes, eN2N then iN2N | `cd2c650f-3ec4-4b17-92fe-446c3c93649f` | `b801ac13f5b122a07ee598db043b21ec50a8fcd06fb2549a6f742cc5f11ebc7f` | `04f12a72f2784a75c4af31cbedc12883b3662a4464c3ec70bdeba7aa85806481` |
| Hermes, same-group iN2N | `465c5700-fc3e-590e-9f67-d3b48fd262e5` | `42ffd328f96b8b6ee209e4711f5ea30d05c07199cfc2914e6527a9f06233ed7c` | `92ae6cb1c148161032a8ee4bca38749e173c6bf9750f6a907b26fc9fc7c8cd57` |

Private evidence is under `~/.local/share/netclaw/spec206-build-ZiGQXEsj/external/`. The OpenClaw directory is `run-ouencg10` and the Hermes directory is `run-g6btgn3f`. Each directory contains both signed manifests, the original parent and child assertions, original results, origin and receiving Border acceptances, member confirmation, native tool evidence, member construction details and a retirement receipt. Each retirement receipt reports zero remaining quorum voter processes. The local peer and member listeners were closed at campaign exit. A final process inventory across all eight attempted grouped campaign directories found zero live campaign-owned etcd processes and eight zero-voter retirement receipts.

A further fresh Hermes campaign in `external/run-rn11tj_r` drove capability discovery, cross-organization dispatch, same-group dispatch, recovery and withdrawal through the named access handler with real account cookies and CSRF proofs. The origin advertised `peer_check`, `peer_diagnose` and `peer_diagnose_status`. The group advertised `diagnose` and `diagnose_status`. Its `public-negotiation.json` and `retired.json` record the entry point and zero remaining voter processes.

A separate standalone run under `named-diagnostic/test-pTtmQa` used signed Border/member handlers, a synthetic authenticated link and the real native MCP. Its signed result digest was `901be17117f4cd91b52bae3250ceb18eeaded0f396569a6d427a7f6961646bc0`. Its independently validated member ACK confirmation was `f12228221dc53799a43b3e742ed53e5bda1c6a9f5f21ce4a6343aa257cac4ebe`. The factory-to-factory standalone TLS qualification is recorded separately.

## Protected Hermes launcher

A fresh campaign on December 3 executed the standard `protected-role.py validate` and `run` entry points from a 154-file R09 frozen package. The launcher selected a pinned Python environment, a private schema-3 member contract, and a signed HA manifest with `named-local-v1`. The contract explicitly enabled named execution. The catalog contained one Hermes selection for the installed deterministic subnet MCP. The running daemon owned zero listening TCP sockets. It joined the Border over outbound TLS using the exporter and its enrolled machine key.

A Viewer used the named cookie and CSRF path to run one same-group subnet calculation. Original status lookup returned the same result. Native evidence counted one MCP call. Independent verification bound the member result and confirmed Border acknowledgment to operation `43441886-bf3d-5562-a962-e455e64713f1`. The member result SHA-256 was `1a2b220c465f7c9f149d171b71894d68659fd9c475aa32290c6fa24d82108de2`. Its acknowledgment confirmation SHA-256 was `530a3a36060c26a5ac3c06f7965b5a5098bcd527785957357aa54484e3f98698`. The daemon exited with status zero. Both campaign voter groups stopped, leaving zero voter processes. The private launch, acknowledgment and retirement records are in `~/.local/share/netclaw/spec206-build-ZiGQXEsj/external/run-muzj4k0q/`.

The launcher and legacy role suites passed 49 checks on Python 3.12. They covered ambient-only activation, a non-named group, a mismatched catalog, model or guard, a different MCP kind and a requested human listener. The Hermes launcher qualification covers the opt-in HA member role and its fixed native diagnostic.

## Original lookup after switching off the Border

A fresh protected Hermes daemon completed one native subnet calculation for operation `807d2470-54c6-55af-9f2b-93d1c0d790a6`. The qualification driver withheld the member's reply, observed `outcome_unknown`, and disabled named execution at the issuing Border. The Viewer's authenticated status request recovered the original signed result and acknowledgment over the same enrolled machine attachment. A fresh start was refused. Independent verification against the retired member's journal checked the group assertion, member result, Border acceptance and member confirmation. The result digest was `9bdbeb09d696eddfa2a4f26e21a092a8ef2579ae433706a876d53cfdb9ff0f4f`. The confirmation digest was `8f4d3fe8be32de4eb6b8829385d8091c31bb3ef67cb0f9005a09fd98ebde6a19`. The member process exited with status zero and both temporary three-voter groups stopped. Private receipts are in `~/.local/share/netclaw/spec206-build-ZiGQXEsj/external/run-d1m8amqd/`.

The same lookup rules run at standalone, group and external origins. Standalone tests exercise the actual loopback operator bridge. A group advertises the status protocol to eligible users independently of other users' history. Each lookup derives its original from the authenticated account and reference, then checks current resource permission. External lookup also checks the current export. A disabled peer or unavailable member cannot supply missing evidence. The original then remains unknown.

## Leader change and withdrawal

Both grouped campaigns intentionally withheld the response after the executing member signed its result. The original operation appeared as `outcome_unknown`. The qualification driver stopped renewal of the original lease, revoked it, and elected another Border. Each group advanced from leader revision 3 to 20. The member connected to the newly elected Border on a second strict attachment. The new Border refused the old installation-bound local session. A fresh login by the same named account recovered the original operation and completed its acknowledgment.

A distinct operation then succeeded with one new tool call. The OpenClaw operation was `08061fdc-426a-5fa5-82c2-e173fe279d8f` and the Hermes operation was `38d480fa-8fd0-53da-b1f0-f62b80c752ff`. Removing the grant caused the next request to return `named_resource_refused` with zero new native calls in each campaign.

A Python 3.12 regression run passed 311 tests across the named protocols, protected role launch and profile selection, group changes, and earlier HA federation, member and model transport suites. The focused regression suite exercises origin and member grant withdrawal, outbound and inbound peer restrictions, quorum loss, stale or altered assertions, early and late audit faults, legacy peer negotiation, ambiguous runtime profiles, duplicate claims and receipt recovery. The per-effect tests use controlled authenticated handler links and count handoffs explicitly.

Release decisions, remaining R16 evidence, R17 high-impact workflows and native client acceptance are tracked in the [feature verification](verification.md).
