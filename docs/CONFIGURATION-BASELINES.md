# Configuration baselines

A named operator can review an engineering standard, assess a group against recorded evidence and prepare a proposed service. This is the first local implementation for [#533](https://github.com/automateyournetwork/netclaw/issues/533). The [qualification record](../specs/288-configuration-baselines/verification.md) separates tests of this implementation from live integration and independent acceptance.

For signed member reads, automatic route checks, inbox delivery or workflow transport use the [integration guide](BASELINE-INTEGRATIONS.md). Every new connection requires explicit registration and a reviewed scope. Existing exports and the read-only tools work independently.

## Choose the boundary first

| Need | Entry point | Authority |
| --- | --- | --- |
| Review or activate a version, approve an exception or inspect history | **Resource access → Configuration baselines** in the protected HUD | Standalone named Border, individual sessions and scoped R17 grants |
| Ask a private agent to preview a rule, assessment or service proposal | [baseline-mcp](../mcp-servers/baseline-mcp/README.md) with a single-tenant export | Read-only offline preview. Export contents are supplied by the operator |
| Retrieve an external fact, inspect a workflow schema or validate a change handoff | The [Python library](../mcp-servers/baseline-mcp/baselines/) integrated into a trusted host | The host supplies its own current accounts, approved adapters, budget and change authority |

Installing the optional MCP server does not enable protected access. Protected agents do not receive a new tool grant. The standalone named UI uses the existing operator bridge. HA groups, Risk members, open labs and unattended model approval are outside this path. When a protected control is unavailable, stop and review the installation and grants. Do not copy the evidence into an unprotected agent.

## Configure a private source

Prepare the records outside the repository. The owner-private directory must have mode `0700` and each JSON file `0600`. Use absolute paths without symlinks. Limit input to 512 KiB per file. Source data is trusted, so restrict write access and establish its origin out of band. Supply sanitized, normalized facts only. Never copy a password, certificate, full configuration, endpoint token or raw command transcript into a standard or report.

This synthetic source contains one resource. Replace the timestamp with the actual observation time for a new test. Never change the timestamp on an older observation to make it appear fresh.

```json
{
  "tenant": "blue",
  "max_age_ms": 900000,
  "resource_limit": 32,
  "resources": [
    {"tenant":"blue","id":"edge","platform":"iosxe","role":"branch",
     "attributes":{"customer":"ACME","site":"YOW","vrf":"BLUE"}}
  ],
  "evidence": [
    {"id":"sample-1","tenant":"blue","resource":"edge","source":"backup",
     "kind":"configuration","observed_ms":1800000000000,"complete":true,
     "facts":{"ssh.version":1,"allocated.peers":[],"management.reachable":true},
     "covered":["vpn.description","vpn.routing","vpn.vrf","vpn.peer","vpn.remote","vpn.asn"]}
  ],
  "approved_references":["sample-1"]
}
```

An entry in `covered` asserts that the collector checked that specific fact. Only a complete, fresh observation with explicit coverage can establish absence. An omitted fact with no such coverage is unknown. A targeted route lookup never proves a complete table. Future, stale, contradictory, truncated and paginated inputs cannot clear a check. The default age limit is 15 minutes, capped at 24 hours. Use unique evidence IDs for each source. Supply at most 64 resources and 512 observations per export.

### Named Border

1. Use an existing standalone Border with named local accounts, resource authorization, the protected operator bridge and the explicit R17 named execution opt-in. Confirm the selected source distribution includes `mcp-servers/baseline-mcp/baselines` alongside `protocol-mcp`. The shared library uses the standard library. No device credential is needed.
2. Place the source above in `<installation-home>/netclaw-federation/baselines/blue.json`. The basename must equal the tenant. Update it atomically from a reviewed, authorized collector. Named inputs cannot supply approved versions.
3. Use the existing management workflow to assign an individual account `read` and only the required additional actions. Specify the installation's Border ID, `tool=["configuration-baseline"]` and `integration=["baseline:blue"]`. For a tenant-wide grant use `other="*"`. A grant must cover the tenant and the selected resources. Matching denials still apply. A general wildcard or a credential for another integration cannot enable this feature.
4. Enroll requesters and reviewers as distinct people using the existing independent attestation procedure. Both need current grants. Review while the requester's original session is still valid. The session, identity and authorization are checked again when deciding. No requester session secret appears in a review.
5. Sign in, open **Resource access**, enter `blue` under **Configuration baselines** and choose **Open workspace**. Change tenant or close the workspace to discard browser state. Use **Refresh permissions** after a change to assignments.

| Extra permission | Available operations |
| --- | --- |
| None | Inspect accessible versions, review history, scoped exceptions, applicable rules and resource history |
| `administer` | Draft or revise, import a pinned Git definition, discover candidates, activate or restore a reviewed version |
| `diagnose` | Run and record a compliance assessment |
| `prepare` | Prepare a service or request a scoped exception |
| `approve` | Independently review, approve, reject or request more evidence |

The baseline workspace cannot submit or execute jobs. A baseline review authorizes a policy transition only. Audit records contain the operation, actor, scoped references, outcome and digest. Keep the private history, audit delivery state and prior uncertain outcomes intact.

### Offline preview

Select `baseline` explicitly in the installer, or use the full profile. The setting `NETCLAW_BASELINE_SNAPSHOT` names one private export. Use the source above with an additional `versions` array of full approved objects from **View version → Export approved definition**. Copy the complete object including `tenant`, `version` and `definition`. The server checks the content digest. A digest cannot authenticate its publisher. Include only reviewed active versions the caller may see. The preview cannot import named exceptions, grant rights, record assessments or certify a deployment.

Start with `baseline_catalog` to confirm availability. Use `baseline_resolve` to inspect the applicable subset. See the [seven tool contracts](../mcp-servers/baseline-mcp/README.md). If the export is missing, the server can be discovered but previews refuse. A protected process with `N2N_PROTECTED_OPERATIONS=1` cannot fall back to offline preview.

## Review a standard

Under **Standards**, select **New draft**. For plain language or Markdown, provide a standard ID and a safe source reference. Write one requirement per line. Supported examples include `Require SSH version 2`, `Disable HTTP`, `NTP server 192.0.2.10`, `Logging host 192.0.2.20` and `Require site.code = YOW`. The extractor is deterministic. It retains source IDs and line numbers and flags unsupported or contradictory statements. Resolve these with **Inspect → Revise draft**. A reference must be a current complete configuration record explicitly listed in `approved_references`. Captured conventions start as advisory.

For model-assisted drafting, choose the AI suggestion source and enter an object such as `{"model":"private-agent","items":[{"line":7,"requirement":"Require SSH version 2"}]}`. Provide the original source ID separately. Verify line numbers with the original document. The model and source labels describe the submission. They do not certify authorship. The engine checks every extracted field, drops unsupported input text and preserves questions for independent review. Use already sanitized inputs. No arbitrary string filter can identify every possible secret. Keep credentials, keys, opaque tokens and unrestricted configurations out of reusable exports.

Structured JSON can express more precise scope, severity and comparisons. For example, use this as a definition in the editor or as `baseline.json` in the approved mirror.

```json
{
  "id":"management",
  "scope":{"platform":"iosxe"},
  "rules":[
    {"id":"secure-shell","fact":"ssh.version","op":"equals","value":2,
     "mode":"mandatory","severity":"high","evidence":"configuration"}
  ]
}
```

Scopes can combine platform, role, resource and service. A rule may narrow its parent scope. Organization rules precede tenant rules. All applicable mandatory requirements survive resolution. A conflicting rule blocks proposal validation. To share generic policy, use the separately authorized `organization` tenant and opt in on a consuming source with `"inherit":true`. The organizational source must have empty `resources` and `evidence` arrays, no approved references and no parent. Never publish private names, addresses, device references, configuration extracts or customer-specific values. Only active generic definitions are inherited. Source evidence, proposal history, exceptions and workflow bindings stay private.

Supported comparisons are `equals`, `contains`, `one_of`, `min`, `max`, `present`, `absent`, `set_equals`, `prefix_set` and `name`. Use JSON integer and boolean types directly. Severity is `critical`, `high`, `medium`, `low` or `info`. Choose `mandatory` or `advisory` and a single evidence kind. Unsupported checks remain not assessed. Templates use literal values, typed parameters and equality conditions, with no expression evaluator.

An independent reviewer inspects the exact digest, evidence and scope, then approves, rejects or requests more information. An administrator opens **View version**, compares revisions and confirms activation. Restore a prior approved version the same way. Each activation checks the expected prior version. No device state changes.

For a private Git import, the administrator prepares an owned `0700` worktree in `baselines/blue-standards` with a `.git` directory, a normal non-executable `baseline.json` blob at its root and a full commit ID in `blue.json` as `git_commit`. Use **Import pinned Git revision**. The reader performs no fetch, checkout, hook or push. Failed reads leave active rules unchanged. A successful import creates a draft. Review and activate it separately.

## Check evidence and prepare a service

In **Compliance**, select resources and an optional service. **Applicable rules** and **Resource history** take one resource. **Run assessment** records coverage and findings. A fully assessed resource can still violate a rule. Check each state, observation date, evidence ID, proposed field and policy revision. The five states are compliant, non-compliant, approved exception, unknown and not assessed. The most recent applicable report in the same service scope is used for comparison. Changes to configuration and changes to rules are tracked separately. A different evidence field set leaves configuration drift unknown. History opens at the most recent page. Use **Earlier assessments** to inspect prior records and **Most recent** to return. At the API, `history` accepts a resource, optional `limit` from 1 to 32 and the last page's `earlier` value as `before`.

A confirmed violation can have an advisory correction. Inspect its dependencies, impact, verification and rollback. To request an exception, give the affected version and rule a justification and an expiry. A second person must review it. Reassess after approval or expiry. Prior reports remain unchanged.

For an ordinary management request under **Prepare service**, enter `Set SSH to version 2 on edge`, `Disable HTTP server`, `Add NTP server 192.0.2.10` or `Configure logging host 192.0.2.20`. The same requests work through `baseline_prepare`. Start with empty answers and the authorized resource list. Names must match the roster. The engine checks approved obligations, requires current before-state evidence, preserves existing list members and shows a typed diff, verification and rollback. Unsupported language needs clarification. Nothing is applied.

For service preparation, review the [synthetic VPN definition](../mcp-servers/baseline-mcp/examples/vpn.json) through the same independent approval and activation steps. Under **Prepare service**, select an authorized population and enter `Create VPN for ACME`. With the sample inventory the site and VRF are known. The request `Create a new site-to-site VPN for a customer.` asks which customer when several are available. Customer names are matched in the selected authorized population. Supply a peer such as `198.51.100.24`, a remote network such as `192.0.2.0/24` and a routing method. BGP adds a remote ASN. Change back to static and revalidate to remove it. Review the generated name, differences, applicable exceptions, mapping, verification steps and rollback. The sample Ansible binding is illustrative. It has no credentials and submits nothing.

**Discovery** groups authorized resources by platform, role and available service. Select at least two comparable resources. Check prevalence among observed values alongside sample coverage, age, representative deviations, alternative patterns and variable inputs. A frequent error is still an error. Review each proposed definition before approving it. Rerunning discovery never replaces policy automatically.

## Reuse a specific observation

The trusted host can construct a [Broker](../mcp-servers/baseline-mcp/baselines/evidence.py) for one subject and investigation. The host selects an `Adapter` with a registered server, tool, evidence kind, argument builder, response normalizer and unit cost. The builder must accept only fixed typed parameters and the authorized resource. The normalizer returns a bounded observation in the source format above. An unknown or malformed response cannot trigger a wider collection. See the [broker tests](../tests/baselines/test_evidence.py) for exact callback signatures.

`authorize(actor, tenant, device, server, tool, args)` checks the entire call including its current arguments. `invoke(server, tool, args)` uses the existing authorized integration. Set device, call, unit and time limits through `Budget`. Reservations precede invocation and stay consumed on uncertain outcomes. Use one shared broker for equivalent concurrent requests. The optional `LocalArchive` supplies an in-process index of previously collected responses. Both archive and provider permissions are checked again before reuse. The index must not perform a network read. Use a separately charged adapter for remote lookups. Set `collect=False` to require a cached or archived answer.

A rule for a managed IOS XE route must name one host and VRF. This example checks a single positive observation. The receipt remains incomplete for the full table.

```json
{
  "id": "customer-route",
  "scope": {"platform":"iosxe"},
  "rules": [{
    "id":"egress-hop", "fact":"next_hops", "op":"contains", "value":"198.51.100.1",
    "selector":{"vrf":"BLUE","destination":"192.0.2.10"},
    "evidence":"route_lookup", "mode":"mandatory", "severity":"high"
  }]
}
```

The adapter accepts `next_hops` and `interfaces` from a validated [single-invocation route lookup](../specs/287-reconcile-parser-evidence/verification.md). Results for another VRF, destination, device or tenant cannot satisfy the rule. Missing, paged, stale and conflicting results remain unresolved. A path comparison can call `review_reachability` with an authorized analyzer result, applicable versions, source resource, evidence and current time. A candidate uses typed proposed facts. Working reference eligibility also requires that analyzer's exact successful reference ID and a compliant reference for the same device, destination, port and security context. The library never changes an operational verdict or sends a remediation.

## Validate an existing named change

An owner may opt an existing production `restconf-interface-description` catalog template into the standalone standards check. This is a trusted catalog property. It does not belong in the proposed change, browser request, member packet or offline tool input.

1. Establish a private source for the exact installation, tenant and NetBox device. The resource ID must match the inventory identifier, for example `warehouse/device-1`. Set its `attributes.interface` to the installed interface name and `attributes.inventory_role` to the exact resolved inventory role such as `warehouse/role-3`. Provide recent, complete evidence for `interface.description` from that interface. Keep the original device observation and change artifacts.
2. Review and activate a mandatory configuration rule for `interface.description` applicable to service `interface-description`. Scope the rule to the intended resources. The requester needs explicit baseline `read` and `prepare` permissions in addition to regular change permissions.
3. The owner includes `"baseline_tenant":"blue"` in the existing installation-managed catalog template. It becomes part of the bound template digest. The operator cannot supply it in a review request. The [local integration test](../tests/n2n/test_baseline_gate_288.py) shows the complete setup with synthetic records.
4. Use the ordinary independent change process. The approval summary includes the policy decision digest. The named transaction checks the resource role, interface, current value, evidence age, applicable standards and valid exceptions at preparation, approval, claim and final send. A different revision or observation requires a new review. Missing or corrupt policy data stops the operation.
5. The member retains its normal ServiceNow, incident, inventory, artifact, ETag, approval and verification requirements. A separately approved reversal still requires a new captured state and fresh checks. Record a new observation and reassess. Preserve every unknown outcome.

This option applies to that single catalog service. Other templates retain their existing behavior. Clustered catalogs cannot enable the option. Removing a source file or revoking access stops a checked operation. Retiring a checked template is an owner catalog change. Do not disable a check to resume an old approval.

## Track external work safely

A trusted integration may supply a reviewed binding and current approval through [Handoff](../mcp-servers/baseline-mcp/baselines/workflow.py). Use a dedicated private durable SQLite connection. The host supplies action-specific authorization, approved change window, current approved inputs, callback and trusted clock. The interface is unavailable to untrusted requests. The existing provider enforces its own restrictions. A binding never supplies an executable URL or program.

- `dispatch(action)` spends the operation and fences an uncertain target before the first possible effect. It requires independent approval and revalidation. A lost reply stays unknown. Inspect the original through `status(operation)` and the provider's independent reconciliation process. Never reissue the effect.
- `refresh(operation, read_status)` reads the exact acknowledged job under renewed authorization. A late poll cannot regress a terminal result. A submission or completed job alone cannot verify deployment.
- `verify(operation, proposal, readback)` needs separate verification permission, a successful execution receipt, the exact proposal, current policy, fresh matching device observations and an independent operational observation tied to the same job. It stores a verification digest. Failure or missing proof leaves the result unverified and calls for rollback review.

The [history interface](../mcp-servers/baseline-mcp/baselines/history.py) accepts one due check from an existing scheduler. A local claim, rate limit and concurrency bound precede the assessment. The host must enforce collection budgets. Filter the returned event types with `notify`. Delivery to another service requires its own authorization. No timer, notification destination or external sender is installed.

## Integration boundaries

| Area | Implemented here | Still requires a trusted host or qualification |
| --- | --- | --- |
| Configuration facts | Normalized typed JSON for any described platform. A limited IOS XE extractor handles SSH version, HTTP state, NTP and logging host lines | Vendor-specific complete parsing, inventory collection and any real device reads |
| Routing | A host adapter validates a single managed pyATS route against device, tenant, VRF and host. Scoped archive reuse checks both permissions | Live access and established end-to-end reachability. See [#481](REACHABILITY.md) |
| Discovery | Repeated values, typed variable candidates and deviations in comparable groups, including authorized signed projections | Automatic ingestion of arbitrary backup formats and organization-wide mining |
| History | Private comparisons, named window checks and durable recipient-filtered inbox | External scheduler configuration, external recipients and site retention policy |
| Named change | Owner-bound interface description check in the existing standalone capture and review path | Other services, clustered change admission and live change qualification |
| Automation | Typed mapping, schema discovery over verified HTTPS, independent change admission, durable receipt and postcheck logic | Real provider authorization, external jobs, production approval, live verification and rollback |
| Protected accounts | Tested local standalone named account and HUD flow | HA groups, protected model-tool qualification and independent enterprise validation |

Do not infer a successful path, a failed network or an effective NAT policy from a local finding. A separate operational verdict and a standards assessment may legitimately differ.

## Limits and rollback

Use small groups. The named API accepts up to 64 KiB for a request, 256 KiB for a result, 32 active local standards, 256 drafts and a bounded private workspace. A too-large response or full workspace refuses a new write. Narrow the request or have the owner preserve and inspect the store. Never clear old approvals, history or an uncertain job to force a retry.

For an unknown response reopen the tenant and inspect the original record. Verify current permissions, clock, ownership, file mode, selected commit and scope before retrying an explicitly refused read. Disable access by revoking the specific baseline assignments and remove the optional offline registration from the selected plan. Preserve audit, approved revisions and receipts. Restoring a standard has no automatic effect on network configuration.
