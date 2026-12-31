# Review of saved CML workflows

**A saved version from spec 320 can run on either engine when its controller returns a previously supported state other than `ERROR`.** The operator can check which versions have this condition with `compose impact` or `compose impact NAME v1`. The check reads the saved definition and local bindings. It does not query CML.

## What changed

I compared the registry, controller and engine dispatch paths at `41fbc5c5`, `572cf331` and `9b0b9137`. The status operation, scoped controller tools and readiness rule stayed the same. Spec 321 introduced one change to existing status summaries. A CML `ERROR` state now adds an alert under the status step's ID. A status-only report could previously say `HEALTHY` during a controller error. With guarded reads, both releases can return `INCOMPLETE`, but the newer result also contains the alert. The additional fleet operations in spec 322 do not change those verdicts.

| Approved policy | Controller observation | Behavior |
| --- | --- | --- |
| Spec 320 with a status step | `STARTED`, all routers ready | Proceed with the approved guarded reads. |
| Spec 320 with a status step | `DEFINED`, `STARTING`, partial `STARTED`, `STOPPING`, `STOPPED` or `WIPED` | Preserve the old readiness decision. Each skipped read produces a gap and the report is incomplete. |
| Spec 320 with a status step | `ERROR` | Refuse the attempt before returning status to the scheduler. Record the refusal in GAIT. Produce no evaluated report or device read. |
| Spec 321 or later with a status step | `ERROR` | Retain the approved alert. Skipped reads produce gaps. A status-only report shows a warning. |
| Any version | Unrecognized state or invalid observation | Refuse. |

## Why the check belongs at execution

The controller state can change between review and execution. Both engines use the same dispatcher. Its guard checks the validated observation from the actual status step, before the readiness flag, dependent operations or final report are emitted. This adds no preflight device call. A denied run may have performed previously scheduled independent local or controller reads. The old operation contracts require a successful status dependency before device reads, snapshot capture or comparison.

The compatibility check accepts only the reviewed combination of historical registry, selected operations and current source fingerprints. It compares the recompiled graph, including all other source pins, provider identities, inputs, skill digests and dependencies. Current scope and baseline checks still apply. This path never rewrites a saved definition, updates a review code, changes a historical report or grants a new operation.

## After a refusal

Inspect the reported GAIT operation and the CML state. Once the error is resolved, an operator may explicitly rerun the same version if all pins still match. To receive an evaluated alert during `ERROR`, inspect the current version, draft its successor with the same steps, review the diff and approve that new version. No automatic retry or CML power change occurs.

[Regression tests](../../tests/workflow-studio/test_legacy_compatibility.py) simulate controller results in a temporary operator library. They check the native dispatcher and a simulated Swamp scheduler, the same saved definition after recovery, GAIT refusal evidence and rejection of pin drift. No test deliberately faults a lab.
