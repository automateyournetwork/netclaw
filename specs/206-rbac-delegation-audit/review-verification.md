# Independent review and audit evidence

A fresh three-voter etcd group on one Mac ran the installed group identity adapter over mTLS with etcd RBAC. A requester prepared one synthetic production plan. Two independently enrolled fixture accounts opened it through different Borders and raced to approve it. One received approval and the other received `review_closed`. The first claim returned `named_audit_unconfirmed`. Once the approval reached the installed GAIT sink, a new leader admitted the original claim exactly once. The member send and unknown outcome in this exercise were simulated. The original operation stayed fenced against another claim.

An auditor reconstructed preparation, approval, claim, the uncertain result and refusals through the scoped Border authority. A separately generated P-256 witness credential sealed and verified the tenth event, including audit access. Two stopped voters made the remaining authority return `no_quorum`. All three voters and their three relays were stopped. The participants used local fixture passwords and synthetic employment identities. Production device execution and independent customer attestation need their own evidence.

| Original private artifact | SHA-256 |
| --- | --- |
| `review-receipt.json` | `bce955aad30e05c29d8acbe324f9778fc4bf61a067c6beeff2001a142beb91e5` |
| `checkpoint.json` | `e7c227723783b5db7dcbe80e5aba85e2f1bbb40e7e0f70a5ab31d599f3ff0a32` |

The archive is `~/.local/share/netclaw/spec206-review-ha-AMuuDJqL/`. It contains the original signed group identity, private GAIT commits, checkpoint, public witness certificate, process observations and receipt. Use a read-only copy when inspecting it.

## Reproduce the isolated tests

Run the following from the R17 worktree with the repository's federation test interpreter. The suite exercises standalone SQLite and signed group identity with an in-memory quorum adapter. It covers the same human enrolled under two accounts, password reset, digest changes, repeated and conflicting decisions, revocation, a one-winner claim, scoped pagination, unknown recovery, access control and signed-checkpoint truncation. The real etcd run above supplies a separate storage and leader-change witness.

```sh
python -m pytest -q tests/n2n/test_named_reviews_206.py \
  tests/n2n/test_ha_group_identity_202.py tests/n2n/test_policy_administration_206.py
```

## Operate the review trail

1. From trusted Border management, establish the two named people and their scoped grants. An independent enrollment operator verifies control of each credential and uses the stable personnel UUID for that person across aliases. The management-only `attest-person` command binds that UUID to the named account. A password reset, revocation, relink or disable invalidates the attestation. Validate credential control again before reattesting the same person.
2. The requester prepares a published change plan at the Border. The reviewer opens the assigned review, checks its targets, change reference, description, revision, digest and deadline, then explicitly approves or rejects. The confirmation value is private to that session and revision. Editing the plan invalidates the previous decision.
3. Use the installed identity-to-GAIT delivery. For standalone operator-driven delivery use `protected-owner.py flush-audit`. The executing member must have a GAIT acknowledgment of the approval before claiming and an acknowledgment of the claim before marking a send. A missing receipt holds the operation. An unknown send stays under its original operation ID.
4. From an independently controlled witness, use a private copy of the GAIT repository, a P-256 witness signing key, its pinned certificate and a private output directory. Run `python scripts/named-audit-witness.py --help`. The standalone audience is a JSON pair of installation ID and generation. The group audience is the signed cluster ID and generation object. The `seal` command writes a new checkpoint. Retain it independently, then use `verify` with the certificate and retained checkpoint against later copies. A deleted tail, altered event, conflicting duplicate or untrusted signature fails verification. Designate the trusted certificate and witness custody separately from the Border. Archive timing determines the latest independently detectable truncation.

## Diagnostic access

The standalone signed subnet diagnostic records request, admission, result or uncertainty and status access under the original operation ID. The member retains its own mandatory GAIT record. A Border audit grant can reconstruct the scoped sequence and verify its signed checkpoint. Requests whose target or tool could not be authenticated contribute an unclassified refusal at Border scope. Private arguments, client nonces, raw tool names from refusals and member output are excluded from the scoped trail.

The regression suite exercises a callable Border and member over signed messages, a scoped read grant, an independent auditor, denied unclassified requests, and refusal before a send when audit fails. A separate fault loses post-effect audit confirmation. The original status recovers the member-signed result with exactly one fixture effect. Run `tests/n2n/test_named_delegation_206.py` for these cases. No production equipment or provider was contacted.

## Explicitly published knowledge metadata

An authorized named Border session can search ready local document titles in a collection with an explicit `all_federated` publication. The installation-owned RAG registry supplies the source. Both policy decisions cover the Border, `knowledge-metadata-search` tool and exact collection. A post-read withdrawal discards the result. The witnessed audit carries the admitted collection scope and an operation digest. Search strings, document names, text, unpublished material and private-workspace data stay out of the trail. Three tests exercise the protected bridge and actual SQLite registry in `tests/n2n/test_named_knowledge_206.py`.

## Conditional interface-description evidence

Nine tests in `tests/n2n/test_named_restconf_206.py` use private loopback HTTPS fixtures for RESTCONF, NetBox and the ServiceNow Table API. The private capture CLI fetched the initial description and its strong ETag. The reviewer saw the exact interface and before/after strings. An approved forward operation made one conditional PUT, then verified the expected description with a new strong ETag on a separate GET. Reversing that change required a second independent review, fresh baseline and new ETag. Scoped audit carried immutable digests and excluded the literal descriptions.

A competing writer changed the leaf after admission and the original PUT received 412. The other writer's value survived. A connection lost after the server changed its value produced an unknown outcome and one PUT. Mismatched verification also produced an unknown. A withdrawn CR, active P1/P2 on the CI and moved NetBox scope each stopped the adapter before a PUT. These are real HTTP exchanges against local fixtures. Vendor device implementations, real ServiceNow ACL visibility and customer qualification remain open.

The trusted member capture command takes a private JSON object with `device`, `interface` and `after`. Its new 0600 output contains `description_change` and the original parameter, baseline and rollback SHA-256 fields for the Border's protected catalog publication.

```sh
python scripts/capture-named-description.py --home "$MEMBER_HOME" \
  --request-file "$PRIVATE_DIR/description-request.json" --output "$PRIVATE_DIR/captured-fields.json"
```

The private member `named-restconf.json` registry maps each canonical NetBox device to `endpoint` (origin, ca_file, token_file), `member`, `ci_id`, `inventory_instance`, `inventory_origin`, numeric `device` and a closed `interfaces` list. Each Border and member change observer has its own `named-servicenow.json` with origin, ca_file and read-only machine token_file. The service identity must see all matching change, affected CI and incident records. The adapter requires exact count metadata, exact affected CI, an approved Implement window and zero active primary-CI P1/P2 incidents. The fixed device path accepts preexisting description leaves with strong ETags and returns success only after 204 and verified readback. [RESTCONF](https://www.rfc-editor.org/rfc/rfc8040#section-4.5) · [HTTP preconditions](https://www.rfc-editor.org/rfc/rfc9110#section-13.1.1) · [ServiceNow Table API](https://www.servicenow.com/docs/r/api-reference/rest-apis/c_TableAPI.html)

## Same-group change execution and original recovery

A fresh local three-voter etcd group used mTLS, scoped etcd credentials, three signed Border identities and three simultaneous possession-proven machine attachments. The requester prepared the original on the elected Border. A different named reviewer opened and approved the actual plan on a separate voter. The machine and Border independently resolved NetBox membership and the synthetic ServiceNow record before the member's conditional HTTPS edit. The first PUT verified the new description. A separately approved reversal verified the original description with a second PUT.

The fixture withheld the signed result of that reversal and its status reply. The first Border reported unknown. After election, the original node-local cookie was refused at the new ingress. A freshly authenticated requester recovered the retained signed member result through the new Border's own attachment. Repeating execute for the original returned the same receipt and the device still counted two PUTs. The old issuer's epoch-bound admission was refused. All three voters and the machine listeners stopped at completion.

The private archive `~/.local/share/netclaw/spec206-ha-change-bveh61e_/` contains the original operation IDs, enrolled identities, signed envelopes in the local authority stores and receipt. Its `receipt.json` SHA-256 is `15290f2c030f1cf305fef5e3967c11435b6f5ce380f3434eb6dcf12c7dba737a`. Its signed manifest SHA-256 is `38527295396eafe732f2b4a773d17260d0281f2eec08c68ece11ad8485f59c39`. The device and ITSM provider were loopback fixtures. Run `tests/n2n/test_named_ha_change_206.py` for the reproducible attachment suite with an in-memory quorum adapter.

HA activation also requires the existing protected named execution launch opt-in and a private `named-group-change.json` with `schema` 1 and `group` equal to the signed cluster ID, generation, manifest revision and manifest SHA-256. Use those four fields under their canonical names `cluster_id`, `generation`, `manifest_revision` and `manifest_sha256`. The executing member needs a private `named-change-policy.json` with `schema` 2, the same `group` and its independently managed execute bindings. Start the reviewed operation from the requester's original session on its elected ingress. A subsequent election preserves terminal and unknown originals for authorized status recovery. A new permit request tied to an earlier epoch is refused after the election. A permit already issued has a bounded lifetime and authorizes a single admitted handoff. Each admission compares the active member enrollment and current leader in the quorum transaction. Each member checks the actual serving attachment, uninterrupted contact and its own monotonic/wall-clock uncertainty bound at handoff.

Two additional private campaigns each started a fresh independent real three-voter group with three authenticated member attachments. One changed the leader immediately before the final permit and one revoked the requester's execute policy at that same point. Each fixture observed zero PUTs and retained its original description. Both groups stopped all voters.

| Final-permit fault | Private archive under `~/.local/share/netclaw/` | SHA-256 of `receipt.json` |
| --- | --- | --- |
| Leader election | `spec206-ha-change-election-d8myhgp5/` | `96d6b33567d167974b87645959f8833450a116e23411ecc9a792b3f0215e6092` |
| Grant withdrawn | `spec206-ha-change-withdraw-urltdho2/` | `e96961aedf1a3b8dbbb0a97b15d5715567ea604b09e29b457554aca754102b48` |

A diagnostic regression also interrupted the member's GAIT after the native diagnostic returned. The machine retained the original signed result in a private transaction before attempting delivery. Its status remained unknown until GAIT recovered, then the same signature and output reached the Border after exactly one native handoff. This covers both post-effect audit failure locations in the standalone signed diagnostic.

## R16 linked login with R17 resource permissions

A new Keycloak 26.8.2 realm issued the signed group claim through the R16 HTTPS authorization-code flow with PKCE. Chrome used a fresh profile, a freshly built R17 HUD on Node 24.19.0 and the installed standalone Border. A named administrator linked the synthetic Keycloak subject to an existing local operator account. SSO returned the original local subject and operator role.

The group binding named the exact issuer, client registration and group. The signed-in operator searched a ready, explicitly published document in the allowed collection through the normal protected access endpoint. An explicit deny on another published collection and a third collection outside the grant each returned 404. The same linked person signed into a separate Chrome context with their local password, retained the same account subject and received no knowledge capability or resource data. Unlink invalidated existing sessions for the account. A subsequent local password session still lacked the former group grant. The delivered audit contained one authorized read and four refusals.

The retired private archive is `~/.local/share/netclaw/spec206-keycloak-e9hi2it0/`. The browser receipt SHA-256 is `3efd1a1eca6171a01ac8645c93cd31b30eaf94597f903cc7b2fc4c49bc84e0e1`. The retirement receipt SHA-256 is `9b7de7e14855ed4fcbdc29f289b3fade820a1d0bce621976ad3efe3a32051c79`. All five loopback listeners were confirmed closed. The fixture realm database, import and clear-text machine/user credentials were removed. The earlier retired run `spec206-keycloak-yqyd5a_o` had expected an already-open password session to survive unlink. The independent fresh run verified account-wide invalidation and another successful password sign-in. Microsoft tenant consent and enterprise directory qualification remain in R16.

## Entra linked login with R17 resource permissions

On December 6 the Keycloak exercise was repeated against Microsoft Entra ID using the R19 stack tip (`208-shared-knowledge` at `b22dc54c`), which carries this R17 authority unchanged. The owner-administered dev tenant supplied a temporary single-tenant registration with `private_key_jwt`, security-group claims and admin consent for `openid profile User.Read`. The provider restricted sign-in to that tenant and one security group, disabled JIT and mapped the same group through `resourceEntitlements`. The binding named the exact issuer, client registration and group Object ID. It allowed Viewer read on the manual and embargo collections and explicitly denied embargo. A third collection had no grant.

A named administrator linked the engineer's Entra subject to the existing local operator account. The operator completed Microsoft sign-in with MFA in a headed Chrome, and SSO returned the original local subject and operator role. The manual search returned the published document. Embargo and the ungranted collection each returned 404. A separate password session for the same account had no knowledge capability. The driver then added the engineer to 201 additional security groups. A direct token showed `_claim_names.groups` and no groups claim. A new Border session in the same browser completed a silent Microsoft sign-in. Membership could only come from Graph `checkMemberGroups`, and it produced the same grant and the same two 404 refusals. Unlink invalidated both sessions, and a later password login still lacked the grant. The audit recorded `sso_link`, two `sso_login`, two `named_knowledge_read`, six `named_knowledge_refused` and `sso_unlink`.

The private archive is `~/.local/share/netclaw/spec206-entra-6ZBefNSe/`. The browser receipt SHA-256 is `25032fc50b8aa884b3271da8a232abde835f234ae6eaae0c92e7bea38b3a1758`. The registration, consent grant, service principal, staff group, 201 overage groups and test user were deleted and purged. Later directory queries returned zero. The listeners, signing key and credentials were retired.

## Final result custody and scoped audit checks

If the Border GAIT sink is unavailable after receipt, the Border first retains the exact verified member signature in private durable storage. The authorized status remains unknown until audit delivery and scoped settlement succeed. Standalone storage pins the enrolled signing certificate at dispatch. The group stores the original certificate and pending signature at quorum. A fresh three-voter group withheld the Border result audit, changed leaders, disconnected the recovering leader's member attachment and subsequently published the original signature with two total conditional PUTs for the forward and independent reverse reviews. The member performed zero additional writes. The fresh archive is `~/.local/share/netclaw/spec206-ha-staged-change-gijdlb9z/`. Its `receipt.json` SHA-256 is `e122fb07ac39375afdbf19dc5cd61271f89aeed46c9f1560cf92194f9dee8c06`. All voters stopped.

The public audit sequence counts authorized matches within the query, newest first. The retained event hash correlates the event with the independently witnessed private trail. Global sequence numbers, predecessors, scopes and unrecognized fields stay private. Cursors are fixed-length and bound to the session, authority, permissions, filter and deadline. A denied audit read records a redacted refusal without retaining its filter. Interleaving out-of-scope events produced public positions 1, 2 and 3. A canary in an unrecognized field was rejected before audit storage.

The standalone retention fixture completed one conditional HTTPS PUT and retired its member transport while the Border's result audit was unavailable. Recovery used the staged signature and original pinned certificate. A separate read of both SQLite ledgers verified the same member signature and assertion digest. Five targeted regressions passed, including revocation of a distinct executing session inside the final authority transaction in standalone and group modes. The private archive `~/.local/share/netclaw/spec206-result-retention-5f438lqk/` contains the fixture state and receipt. The receipt SHA-256 is `f4c08d36de38fb1e308224999fd4186865e04babd79f41e6a2b5790eea5e5b8c`.

## Original change reconciliation after switch-off

An authorized user can call `execute_status` for a previously dispatched review after the execution opt-in and ServiceNow configuration are removed. The Border checks current resource access before and after resolving the original. It returns an already audited result, completes audit delivery for a privately staged signature, or requests that exact result from the original enrolled machine. A machine lookup verifies the authenticated attachment, assertion digest, original signer and enrollment generation. Replacing the attachment during receipt transfer leaves the operation unknown. Missing records and accounts outside the review scope receive a 404. A new installation can look up an absent dispatch without creating its SQLite dispatch table.

Two fresh three-voter groups each completed separate, independently approved forward and reverse HTTPS description edits on a disposable device. The reverse result was withheld at the original Border, which reported unknown. Each group elected a new leader, disabled change execution at the Borders and member, and removed the private change marker and ServiceNow configuration. A fresh node-local session on the successor recovered the previously settled forward operation and the original reverse operation. New execution, member submission and both permit stages share the disabled execution gate. Withdrawing the actor's grant subsequently denied access even to the settled original. Both groups retired all voters and listeners.

| Private archive under `~/.local/share/netclaw/` | Recovery on the new Border | SHA-256 of `receipt.json` |
| --- | --- | --- |
| `spec206-ha-off-fetch-8vi6viqf/` | One read-only request over the new leader's own authenticated attachment. Removing that attachment preserved unknown. Two total device PUTs. | `bd5b9e0bc317ddb09f394b3d3d818c0f791ec0be49aa108304a78b151c9d17e3` |
| `spec206-ha-off-staged-bom1snzy/` | Quorum-staged machine signature, serving member disconnected, zero result requests. Two total device PUTs. | `7d74eb4384010ddde7adec91bfe0ba27b40677e64e0fb53f90021e830cbba080` |

Fourteen standalone and HA change-wire tests passed on the revised source. Standalone coverage used real disposable HTTPS device, NetBox and ITSM servers with an in-process authenticated peer fixture. It covered stored and staged results without member contact, original-only machine lookup after switch-off, enrollment replacement before lookup and attachment replacement while the response was in flight. Each successful standalone change made one device PUT. The private test receipt and source hashes are in `~/.local/share/netclaw/spec206-switch-verified-w8efgvxd/receipt.json`, SHA-256 `fc36f4f0f7a6ba30956b9dfac2b7e7a5514b6add6a829a751b6bfeb92f078d33`.
