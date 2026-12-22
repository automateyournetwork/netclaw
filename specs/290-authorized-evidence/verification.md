# Qualification of authorized reachability evidence

**2026-12-21 · Spec 290 · [#481 remains open](https://github.com/automateyournetwork/netclaw/issues/481)**

The [82-criterion crosswalk](criteria.md) records the original requirements and relevant engineering tests. It is checked against the [existing matrix](../../docs/REACHABILITY.md#acceptance-matrix). The [reporter's independent assessment](https://github.com/automateyournetwork/netclaw/issues/481#issuecomment-7914046897) has 1 pass, 20 partial, 60 blocked and 1 inapplicable. Many blocks require access or additional observations. Local checks below do not change those counts.

## Contributed cases

Checked all 48 file digests in the [contributed archive](https://github.com/automateyournetwork/netclaw/issues/481#issuecomment-7917286636). The local replay consumed data only. We supplied test authority and a replay clock, preserved the original capture relationships and compared the results against the provided expectations. No contributor executable ran. No archive or private device output is distributed here.

| Case | Scoped observations | Outcome |
|---|---|---|
| A, local ASA permit | Five observations, including a matching inbound ACL line, both routing excerpts and incomplete NAT coverage | `INDETERMINATE`. All six expected fields and all five requested follow-ups matched. Effective NAT, complete return behavior and VPN association remain unresolved. |
| B, unowned next hop | Two observations. The short descriptor recovered the interface and next hop from the same invocation. A static return through a tunnel had no invented next hop. | `INDETERMINATE`. All nine expected fields and all three requested follow-ups matched. No candidate firewall was selected. |

Both returned zero device, CLI, tool and model calls. Neither proposed remediation. [Original synthetic regressions](../../tests/reachability/test_adaptive_290.py) reproduce the decision boundaries without requiring access to the contributor archive. [Import tests](../../tests/reachability/test_evidence_entry_290.py) exercise the same-invocation condition separately.

## Original scenarios A–H

| Scenario | Local exercise and result | Limit |
|---|---|---|
| A · Multi-device | Independent neighbor and inventory sources, HA identity, router, firewall, ordered policy, translation and return state supported the complete path. Removing return state withheld delivery. | Synthetic facts |
| B · Blocking | An effective deny cited the resource and rule. A partial ACL or contradicting success could not confirm a cause. | Synthetic facts |
| C · Comparison | An independently observed working source to the same service exposed a route difference. A cited route intent supplied reviewable next-hop guidance. Different targets, missing proof and unauthorized flows failed. | No customer reference was verified |
| D · NAT and VPN | Ordered translation and matching operational translation moved the tuple outside the verified selectors. Partial selectors or an unresolved translated egress prevented the recommendation. | No real tunnel or change |
| E · Unmanaged remote | Hidden remote coverage and an inactive or on-demand tunnel left an explicit gap. A return VTI identified a candidate. | The VTI alone never establishes remote ownership |
| F · Load balancer | The client leg succeeded and the backend leg failed separately. Incomplete ingress or NAT could not establish a backend cause. | Normalized service facts |
| G · Named operator | Authenticated HUD users exercised a protected standalone Border and signed member reads. A different flow was denied and the ungranted user lacked the action. | Real local authority, synthetic users, test channel and scoped MCP service. No deployed HA or customer tenant |
| H · Large inventory | 301 identities, one selected device, four measured commands and calls, no model calls. The two-command budget stopped early. | Synthetic provider and receipts |

See the [operator procedure](../../docs/AUTHORIZED-EVIDENCE.md), [decision tests](../../tests/reachability/test_adaptive_290.py), [budget and fence tests](../../tests/reachability/test_broker_290.py) and [signed integration tests](../../tests/n2n/test_named_reachability_290.py). The broader [platform regression matrix](../../tests/reachability/test_reachability_regression_matrix_279.py) exercises the native analyzer.

## Runtime checks

- The real MCP SDK exercised stdio, the installed memory server with isolated state and streamable HTTPS with certificate and hostname checks. [Runtime tests](../../tests/reachability/test_evidence_runtime_290.py) include changed registrations, malformed results and an unsafe tool.
- The [opt-in managed tests](../../tests/reachability/test_managed_broker_290.py) used the managed pyATS generation pinned at `10387d5d3fb9163f1fc2e6d03e1edb717154cc3e`. Unicon connected to disposable SSH endpoints with strict keys. IOS XE routing used explicit testbed environment references. ASA binding and ACL reads used synthetic credentials. Each transcript contained exactly one authorized show command. Reuse issued no further command.
- Fourteen dedicated signed-operation tests passed. Coverage includes replay, expiry, denial, source integrity, permission withdrawal, invalid signatures, foreign resources and disabled or open-lab operation. An isolated [browser run](../../tests/n2n/qualify_reachability_hud.py) exercised the built HUD at 1380 and 390 pixels, a local HTTPS origin, named sessions, the operator bridge and four individually permitted MCP reads. Both unauthorized flow attempts were refused. The second account could not see the panel.
- The production HUD build passed. The HUD test suite reported 742 passed and one skipped. The managed bridge, session and testbed checks passed 34 tests. The unit, installer, pyATS tasks and skill limit contract suites passed.
- All 631 reachability tests passed with managed pyATS enabled, including the offline guide. The repository checks for specification artifacts, registration, inventory, setup, source release metadata, compatibility and catalog generation passed.
- The isolated checkout initially lacked the separately installed NetBox MCP source for an existing offline HA test. Staging the reviewed package at `14ec2fe7fb7d1f998eb2bfc50aaa67382447cdd5` restored the expected source hash. That test passed unchanged. The subsequent full `n2n` contract suite passed in 602.64 seconds.

## Reproduce

Use a clean installation with the documented Python and Node runtimes and reviewed NetBox source for the local HA fixture. The managed SSH exercise requires the pinned pyATS installation. The HUD exercise needs its production build and the contract browser environment.

```sh
python3 scripts/run-contract-tests.py --suite reachability --prepare
python3 scripts/run-contract-tests.py --suite n2n --prepare
PYATS_TEST_RUNTIME=/absolute/managed/pyats .contract-test-envs/reachability/bin/python -m pytest -q tests/reachability
npm test --prefix ui/netclaw-visual
npm run build --prefix ui/netclaw-visual
.contract-test-envs/n2n/bin/python tests/n2n/qualify_reachability_hud.py \
  --browser-python .contract-test-envs/hud-browser/bin/python
```

## Independent checks still required

An enterprise operator must authorize the real identities, provider capabilities, tenant scopes and read budgets. Verify actual effective forwarding, policy order, NAT and translations, selectors, remote visibility and return behavior. Exercise customer-specific interfaces and the authenticated HUD in the target deployment. Record unavailable integrations, ambiguous ownership and any unobservable segment separately. No live controller, real firewall, paid provider, enterprise workflow, production change, customer acceptance or universal vendor compatibility is claimed. Review the protected engine pin before updating.
