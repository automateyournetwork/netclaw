# Spec201 verification

2026-11-29, local source baseline `7b83fb87`. At kickoff the following existing tests passed in the isolated n2n Python environment. All test credentials and endpoints were fixtures.

| Existing suite | Result | Coverage boundary |
|---|---|---|
| `tests/n2n/test_ha_attachments_179.py`, `test_ha_admission_179.py`, `test_recovery_authority_178.py`, `test_recovery_border_pending_178.py` | 26 passed in 6.64s | Attachment, fresh admission and original-operation recovery. Full provider-loss and restoration still need Spec201 evidence. |
| `tests/test_setup_risk.py`, `test_setup_border_health.py`, `test_setup_recovery.py` | 18 passed in 5.94s | Existing setup/enrollment and setup-owned recovery. Standalone cloud-disconnected restart and 1.x historical data preservation need their own acceptance runs. |

Both runs emitted the existing Python UTC deprecation warning from federation Risk code. Runtime features, live cloud/on-prem qualification, local account sign-in, emergency access and SSO have separate implementation and acceptance tasks.

## R14 implementation and isolated qualification, 2026-11-29

The new installer regression used the ordinary setup helper to materialize and re-open a standalone Border and a member in separate processes. The test passed with macOS sandbox-exec denying network access to the test process and all children. This establishes T004 for staged dependencies.

The selected HA member now reports contact with its enrolled Borders in the existing installation-owned status file. The historical `authenticated` field still means that every expected Border is attached. The added `border_contact` fields include state, expected and connected counts, cumulative dial attempts and age of the last frame. They carry no endpoint addresses or credentials. Production uses a 30-second heartbeat, a three-miss bound, a one-second independent attachment supervisor and a two-second status writer. Scheduler delay is additional. An eligible channel and a fresh quorum admission are both required at the effect boundary. Total loss invalidates an issued handoff even if another trusted attachment is established before the original receipt expires.

The fixture suite passed 125 checks across TLS attachment, admission, model handoff, member recovery and deployment, including clean disconnect, silent TLS peers, partial loss, continued redial, quorum refusal and revoked enrollment. A separate 35-test pass covered fast local admission, original-unknown reconciliation and quorum operations. The native GCP and local VM roles separately confirmed that a running on-prem member sees its two enrolled GCP Borders and an independently enrolled on-prem member sees its one local Border.

The first GCP subnet-calculator run completed with one original attempt, a verified result and durable ACK. The first standalone HA lab-profile attempt recorded an unknown first model handoff and zero tool effects. Its original ID and reservation are retained. Those two initial observations used the isolated lab principal. The owner-bound and enrolled-device receipts below cover the client and enterprise journeys.

## Placement and original operations

The campaign used three disposable GCP VMs in two zones of us-central1 and a separate Ubuntu 24.04 ARM64 guest running on the operator’s physical Mac. GCP hosted two eligible Borders and a third etcd voter for the provider-loss test. The on-prem guest ran its own inference, guard, IPv6 calculator, keys and database. Every accepted read used the documentation prefix `2001:db8::/64`. A read involved one native tool call and individually admitted model steps.

| Journey | Original operation | Observed outcome |
|---|---|---|
| Chrome owner, GCP | `9bd30657-8fcf-4e99-a056-3b0501695307` | Local owner ticket sign-in, one read, original recovered in a fresh browser context. |
| Chrome owner, standalone on premises | `bba4f9ba-8598-4b4d-a9b4-99c3d8626b8e` | Guest egress to cloud was blocked before startup. Local owner signed in and completed the read. Both role processes restarted under the same block, and Chrome recovered the same signed result. |
| Fresh on-prem read after restart | `7013fe0b-f6b3-4746-bb4d-8a96874ea5b6` | Independent approval and one verified native read while the guest still had no cloud egress. |
| VS Code owner, GCP | `a4169298-f06c-48c6-81e2-18386480884b` | Native sign-in, immutable review and approval. A restarted editor reopened the same saved connection and recovered the same result digest and attempt count. |
| Enrolled device, GCP Border to on-prem member | `05a62433-e263-41a3-a054-432a7a7ca33c` | A signed device request entered GCP, reached the enrolled on-prem member and completed once. |
| Same enrolled device, on-prem Border to GCP member | `79f34c81-d300-4d84-9806-eec5ad6fbb8d` | Same device subject and enrollment generation. After an ingress interruption, both the original and alternate Border recovered the same result and ACK. |
| Independently administered on-prem organization to cloud export | `3b3c1b8e-3d00-4e3a-aaea-45f59e622767` | Both groups authenticated. The receiving ledger bound the originating cluster, nonce and principal to its own approval, member, result and ACK. |

The standalone on-prem Border installation was `626fdba1-0b9d-5404-9dcb-49cd077094b0`. The standalone GCP Border was `189118f6-e434-5778-92cb-f6861e33f717`. Each had a distinct local owner and enrolled member. Chrome 158.0.8127.38 and VS Code 1.147.0 with NetClaw extension 1.6.2 ran natively on macOS through private TLS frontends. The editor observer initially missed a separate “View evidence” action. Its retained original completed and was recovered through that native action. The approval was sent once.

For the same-enterprise test the team fenced the cloud process for the second Border, transferred its installation state to the on-prem guest and validated a new architecture-specific launch contract. Its installation ID, transport key, pinned organization manifest and live quorum remained the same. Only a TCP relay ran at its previous address. Both locations also completed the two directions under the qualified lab principal. An exact member selection outside the frozen CIDR received HTTP 403 `selection_not_supported` at each ingress. The device used a new, one-use QR offer, certificate possession and signed per-request proofs. The physical WSS test used a protocol client. The Flutter enrollment, cluster binding and endpoint recovery suites passed 26 tests.

The separate organization received one explicitly exported member and one exact calculator tool. The existing cross-organization execution profile uses the restricted open-lab principal. The receiving administrator withdrew the peer. After the receiver came back healthy, its catalog reported `peer_revoked`, the origin saw zero exported members, and a fresh preparation returned HTTP 409 `member_not_available`. The receiving member recorded zero new tool calls between withdrawal and the settled refusal. Both authorities had no nonce index for the refused preparations. Named users and cross-organization delegation of device/user identity remain separate roadmap work.

## Single-provider isolation and return

An on-prem member initially attached to both GCP Borders. Stopping one left a partial attachment. Original `0843342c-1a33-441c-ab56-b51fc5a9214d` then completed through the surviving authority. For total loss the campaign isolated all cloud paths from the on-prem guest, including the forwarded return path. Separately stopping two GCP voters removed quorum. This was an injected loss of provider reachability in a real deployment. The campaign exercised a single provider and made no provider-to-provider takeover measurement.

| Observation on 2026-11-29, UTC | Member or authority evidence |
|---|---|
| 19:25:10.356 | Last valid frame estimated from the private status writer’s frame age. Fault applied at 19:25:10.405, after the tool step of the interrupted original finished. |
| 19:26:28.510 | First observed cold state, 78.105 seconds after injection. Both channels gone, same live process, 145 dial attempts. The 30-second heartbeat, three-miss policy, one-second supervision and two-second status writer define the detection bound, plus scheduling delay. |
| 19:27:47.017 | The returning Border completed hostname-verified, pinned TLS 1.3 while quorum was absent. No application attachment became eligible. A decision returned HTTP 503 `no_quorum`. |
| 19:28:09.478 | Majority-restoration command completed. First authenticated partial attachment was observed at 19:28:15.009, 5.531 seconds later. The same member process had made 227 dial attempts. |
| 19:29:37.690 | Both enrolled Borders were attached again. Original reconciliation preserved one attempt. |
| Independent clean member | During a separate complete cut its attempts rose from 10 to 62 with zero admissions. The same process subsequently reported both eligible attachments at 19:49:50.566. Freshly approved `44231281-6fc2-49e5-a48e-f5e91b4ad140` completed with one native call and a durable ACK. |

The two interruption outcomes are distinct. Before approval, `ace1fbe0-c093-4e35-90c7-52ad427601fd` remained review-pending with zero attempts. After the tool ran, `0d835ed1-f800-4ccf-af03-53375072ce83` recovered a **signed failed result** and a durable ACK. The quorum ledger contained exactly two admissions for it, model 1 and tool 1. There was no admission for model 2. The surviving member retained its local uncertainty, and a separately approved request targeting that unresolved resource received `resource_recovery_required` with no dispatch. A healthy GCP member independently completed `f283062d-61c5-4c1f-a9f6-fcec0745c98a`. Heartbeat return alone did not clear the fence.

A separate early single-voter attempt, `276d6da9-da1d-46bf-8061-00cf1ed87e2a`, retained an unknown first model handoff, zero tool effects and no signed result. A source correction let the Border report the member’s uncertainty under the original attempt. Its reservation was preserved into the private archive.

## Upgrade and independent audit

A disposable 1.26.1 installation from `7b83fb87` contained a real installer enrollment, named historical owner, scoped read grant, two history records and an original signed operation. The historical executor was controlled. The release and candidate control entry points each started, reported status and stopped against the same persistent homes with networking disabled for those control probes. Before/after snapshots matched on the owner, enrollment, grant, history, original operation, attempt, signed result and acknowledgment. New Risk enrollments bind the installation and generation. The pre-existing legacy grant retained its original scope.

The offline audit independently verified **14 member result signatures and 14 Border ACK signatures**, checked original IDs, attempt IDs, receipt digests and enrolled signing identities, and matched one independently verified native calculator call per pair. Thirteen outcomes succeeded. The four standalone owner receipts and ten HA receipts used their respective protocol schemas. All ten HA result digests also matched the live quorum export. The one signed failed result and the additional unsigned unknown above are retained as separate dispositions. Original IDs, hashes and source archive checksums are in [the acceptance record](acceptance-20261129.json).

Private campaign evidence is in `~/.local/share/netclaw/spec201-r14-u516eiu3/`. It includes immutable client reviews, coherent SQLite backups with integrity checks, two linearizable authority exports, native browser/editor evidence and the member-local status timeline. Store revisions 120 and 17 contain 167 and 14 scoped rows respectively.

| Requirement and success criterion | Evidence |
|---|---|
| FR-001/002, SC-001 | Two actual owner installations, offline on-prem cold start and restart, one tool call per signed read. |
| FR-002/003, SC-002 | Two signed-device hybrid directions, local selection refusals, narrow external export, receiving-side withdrawal and unchanged refusal counters. |
| FR-002/004, SC-003 | Interrupted review and post-tool failure reconciled under original IDs. Quorum and unresolved-resource refusals. |
| FR-005/008/009/010, SC-004/006 | Local timed outage, partial, cold and restored observations, one-provider boundary and independent clean recovery read. |
| FR-006/007, SC-005 | Actual Chrome/VS Code original recovery, signed edge protocol and Flutter tests, prior-release historical comparison. |

## Regression results

The final federation suite passed **2,869 tests**, with 14 skipped. The setup suite passed **249**, with 32 skipped. Dashboard and client-evidence tests passed **42**, and Flutter passed **26**. The installer enrollment test also passed separately with network access denied to the process and its children. The real 1.26.1 upgrade test was rerun with the historical source explicitly selected. The three offline Docker pipeline fixtures now use an owned temporary Unix socket for identity validation, so those tests can exercise their production validator while Docker Desktop is stopped.

Two physical routing defects were reproduced before correction. A follower translated a leader’s exact scope refusal to a generic 503. The repaired follower returned the same 403 as the leader and preserved uncertainty for decisions. A Border configured with an external peer also rejected the verified local device context. The fix uses the authenticated context to select the local-only device route. The device principal passed at both actual placements, and revoked external authority stayed withdrawn. The frozen source hashes for the follower and cloud Border are in the private launch receipts.

## Retirement and review

At 20:11:19 UTC the campaign verified all three GCP VMs and their three boot disks, two firewall rules, the subnet and the VPC absent. A second inventory found zero campaign instances, routes, reserved addresses or forwarding rules. The three ephemeral external addresses had no retained reservations. The campaign OS Login key was removed and the two unrelated keys remained present. No cloud DNS resources were created. The isolated Lima VM was deleted, its instance inventory was empty and all 12 tracked forwards/proxy entries were absent. The detached Spec200 checkout remained at `97fc1f1a`. The campaign used its own provider and process identities. Previous qualification campaigns remained retired.

The planning rate was USD 0.18 per infrastructure hour. Provisioning through verified removal took about 69 minutes, giving a planning estimate of about USD 0.21 before traffic, taxes and billing adjustments. Final invoiced cost is subject to billing lag.

**Review outcome.** All 14 engineering tasks and six measurable success criteria passed for the standalone scope the owner specified. This record documents the technical review. A subsequent human release or merge decision is separate. Global nine-Border consensus, continuous service through a whole public-provider failure and named-user/SSO/RBAC rollout remain outside this qualification. Source is on the feature branch. No version or client package was published.
