# Validation on 31 December 2026

**Passed for private administrator webchat on a single Linux lab VM.** OpenClaw 2026.7.1-2 registered the new command alongside the six existing commands. The gateway used local token authentication and a loopback listener. The installed plugin and scheduler matched the tested files. Scheduling remains off by default in the distribution.

## Live clock and workflow

Both requests used `birch-fabric v1`, source `ops`, with the same saved definition and pinned lab binding. The test used the installed gateway chat client, administrator scopes and unique session keys. Each trigger was a real due time. Neither run was forced. All times are UTC.

| Engine | Trigger | Creation reply | Start delay | Workflow | Cron wall time | Outcome |
|---|---|---:|---:|---:|---:|---|
| Native | Daily 22:02:00 | 11.197 s | 11 ms | 17.554 s | 24.955 s | HEALTHY |
| Swamp | Once 22:03:20 | 7.220 s | 43 ms | 19.294 s | 27.211 s | HEALTHY |

The creation reply measures chat send to final acknowledgement of registration. The start delay compares the gateway run timestamp to the due time. Cron wall time includes the worker and its checks. Workflow duration is nested within that time. Only one occurrence of each trigger ran live. This sample cannot establish relative performance, repeated daily reliability or token savings.

- Both jobs used a fixed isolated `command` argument array with delivery and failure alerts off. Each had exactly one successful cron entry, no model, provider or usage fields and no outbound delivery. Both new evaluations had the expected schedule UUID, UTC slot, engine, source, direct origin and approved definition.
- Each run completed the controller status, BGP, image inventory and report steps. Per run, CML MCP made two status reads. pyATS MCP listed devices twice and ran two multi-device commands, `show ip bgp summary` and `show version`, over live SSH to six IOL XE routers. The four-step Swamp history, input reference and artifact digest matched the evaluated workflow.
- Both runs saw six booted routers, 16 established BGP peer observations and a single software version across six virtual images. No down, unknown or zero-prefix observations appeared. The result digests matched. Independent preflight and postflight SSH reads matched the saved peer map exactly, with eight observations at one prefix and eight at four. The report does not assess upgrade readiness or compare with a historical peer baseline.
- The saved workflow had 120 prior evaluations and exactly two new evaluations. Each report and receipt matched the evaluation and its workspace GAIT turn. Both reports reopened byte-for-byte unchanged after schedule removal. History and usage retained the schedule IDs and slots. A separate three-row history included one previous manual run to confirm the distinction.
- All 30 chat requests had matching request and session acknowledgements, one final event and no agent events. There were no new model traces and no usage or model-fidelity rows for either run. Cached input, uncached input, output, total and model reply accuracy are inapplicable. The validation compared returned report bytes directly.
- Repeating a separate daily 07:00 Toronto request returned the same ID and next UTC time. The job was removed before firing. Unknown and removed IDs, a past timestamp, a bad zone and a missing saved version failed safely. Private identifiers in the [chat excerpts](chat-examples.md) are replaced by labels.

## Recovery and cleanup

The initial gateway connection during a configuration reload timed out. The active gateway then advertised all seven commands. A separate SSH interruption occurred while the topology was booting, before either live schedule was created. After reauthentication, controller inventory, available capacity, workflow history and live SSH state were checked again. The operator did not issue a second start request. After both runs, OpenClaw reported zero jobs and the Studio store was empty. The six routers, switch and connector returned to their original stopped state. No other lab or VM was power-cycled.

## Offline checks on the lab VM

- 18 plugin tests passed with Node. The suite covers unauthorized requests, disabled features, malformed arguments, output validation and explicit execution.
- 305 Workflow Studio tests passed on Python 3.12 and again on Python 3.14. This includes 18 scheduling tests covering approval, claim durability, interrupted registration, one-time inputs, late starts, time-zone changes, disabled jobs, target substitution, removal, receipt integrity and GAIT failures.
- The workflow-studio and reconcile contract suites passed. Spec artifacts, MCP reconciliation, contract listing and matrix, catalog coverage, inventory, metadata, skill limits, generated catalog and release checks passed.
- Trigger labels were refined after the first user review. The team rechecked the same two evaluations through private chat after the correction. No additional device executions were used for that review.

See the [product review](product-review.md) for the QA decision and simulated user tasks.
