# Verification on 2026-12-20

## Live Entra and signed analysis

An owner-administered development tenant and a disposable Linux amd64 host were used. The protected Border and member ran as **separate processes** with distinct homes and signing identities, loopback iN2N over TLS, verified hub attestation and a separate HUD. Earlier Spec 250 evidence used an in-process transport. This run does not exercise transport between separate machines.

- The wizard passed 12 checks. The test returned the mapped security group and application role without creating a session. Activation admitted the engineer as a linked local operator. The group allowed admission and the role supplied an entitlement. The operator had no catalog access or grant management before the owner's explicit grant.
- An initial approved read ended in a signed failure with `step_outcome_unknown`. The binding used a display alias in place of the CLI hostname. We retained that operation and its acknowledgment, revoked its grant and corrected the endpoint binding. The next review used a separate grant, operation, approval and attempt. The first operation was never replayed.
- The engineer approved the new review in the HUD. One `show ip interface brief` ran with one connection attempt, one execute call, and empty initialization command lists. One independently verified MCP calculation used the first up/up IPv4 observation and a deliberately assumed /24. The reported range matched the calculation. The model repeated the beginning of the answer. No configuration was changed.
- The successful operation took 70.371 seconds and used three model calls, 17,828 charged input tokens and 847 charged output tokens in the analysis budget. Each of three provider attempts returned HTTP 200. Both ledgers agreed on each approval, attempt, receipt and acknowledgment. The approval, result and acknowledgment signatures were independently checked against the stored trust snapshots. All 18 analysis audit records formed an intact chain. Both budgets were closed.
- The unmapped comparison identity received HTTP 403. The identity ledger recorded `sso_admission_refused`, the session check returned 401 and no third account appeared. Both grants were revoked. Rollback restored zero providers. The Microsoft button disappeared and starting a new flow returned `400 provider_unavailable`. The existing engineer session still worked after rollback. Signing out explicitly returned it to 401.
- Browser sign-in and approval were live. Administrative wizard and grant actions used the authenticated HUD interfaces. The live run used a reload to recover the review. The subsequent UI fix was checked in the delayed browser fixture below.

## Clean rebuild and independent preflight

The live Entra run used the previously qualified images. In a separate experiment two builds from the public archive, wheel, calculator source and pinned base produced the same [image IDs](../../docs/FOUNDRY-QUALIFICATION.md#image-and-source-pins), including a cache-disabled build. The reassembled guard and relay ran against a direct DataZoneStandard Foundry deployment using OpenClaw 2026.12.16. The fixed probe took 53.88 seconds with two successful Responses API upstream attempts, a single verified calculator call and no device access. A second host-local pair used the rebuilt profile and temporary secret mount. It enrolled, attested and returned the calculator catalog to the owner. Duplicate enrollment and probe attempts stopped before provider use.

The optional device recipe lists the same three verified public source bytes and 150 resolved versions as the earlier device environment. The reconstructed package lock passed a Linux amd64 resolver dry run. We did not repeat the hardware read with a newly installed device environment. The live test compared host keys from two vantage points. The released helper requires a separately trusted endpoint file and no longer learns keys from a scan.

**Still open.** Model Router quota was denied. Neither an independent router response nor a customer's tenant, agent collection, production topology or full adoption has been verified. The fixed probe is unsigned local qualification. Signed evidence comes from the separate service test above.

## Local gates

- `python -m pytest -q tests/n2n/test_protected*.py tests/n2n/test_foundry_services_281.py tests/n2n/test_{adoption_records_255,coldstart_166,member_spec_184,recovery_delivery_178}.py tests/n2n/test_replication*.py` in the isolated Python 3.12 environment produced 1,334 passes, six skips and 21 existing deprecation warnings.
- `npm test` in `ui/netclaw-visual` produced 741 passes and one skipped optional three-voter test. The built HUD passed 17 Chrome checks with the synthetic Border, one prepare and one decision. The delayed fixture had timed out before the fix.
- The spec artifact, release metadata, inventory and six MCP reconciliation surfaces are local release gates.

## Retirement

The private receipt set contains the signed records and the original failure. Neither is published. The temporary application, service principal, security group, engineer, role assignment and scoped consent grants were removed. Active and deleted directory items were checked. The dedicated VM, disk, firewall, subnet, VPC, resource group and soft-deleted model account were retired. Post-run inventories found no remaining campaign addresses, snapshots, images or routes. No cloud resources are needed to read this report.
