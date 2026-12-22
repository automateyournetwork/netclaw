# Review and validation walkthrough

Follow the [private source and grant setup](../../docs/CONFIGURATION-BASELINES.md#named-border) in a private test installation. The shipped examples use reserved documentation addresses. No external job, notification or device access is necessary.

1. Select an authorized tenant and resource set. Review the coverage and observation dates before using the data.
2. Create a draft from a management requirement or a reviewed source. Resolve questions and inspect rule applicability and severity. Have an independently attested reviewer inspect the exact content before approval. Select the approved version for use.
3. Assess the group, inspect a failure, and request a time-limited exception for only the affected resource and version. Assess before and after expiry. Compare reports and check the device and policy change indicators separately.
4. Request a site-to-site VPN. Resolve the customer and VRF. Supply the outstanding prefixes and peer, select BGP and observe the conditional ASN. Review the generated name, rules, diff, workflow parameters, rollback and proposed tests.
5. Compare the result to a working reference. Record any standards conflict independently of reachability. Attempt a change with preparation-only privileges. Expect a refusal.
6. Re-import an earlier definition or a newly discovered variation. Confirm that approval and activation are still required.

The opt-in [named change walkthrough](../../docs/CONFIGURATION-BASELINES.md#validate-an-existing-named-change) and [integration test](../../tests/n2n/test_baseline_gate_288.py) cover one installed change service. They grant no new device access.

See [verification](verification.md) for reproducible commands and the status of each requested criterion.

Use the [integration walkthrough](../../docs/BASELINE-INTEGRATIONS.md) for a protected evidence profile, a cited route check, a named assessment window and a host-bound gateway. Test denials with a different identity and confirm the original attempt remains spent after a lost receipt. The [synthetic gateway tests](../../tests/baselines/test_gateway.py) need no enterprise credentials.
