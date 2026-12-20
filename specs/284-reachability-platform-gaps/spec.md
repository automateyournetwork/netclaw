# Visible platform evidence gaps

Spec 284

## User scenarios and testing

In #481 a pyATS testbed entry could disappear without a report. A snapshot with an unrecognized OS could reach the IOS routing parser. A network operator needs to see where coverage ends and why, even if other devices produced a usable partial result.

## Requirements

- FR-001. Resolve platform aliases and refuse unknown, absent or contradictory identities before interpreting device outputs.
- FR-002. Represent offline, live and targeted coverage gaps in JSON and text without leaking unrelated tenant names or arbitrary device text.
- FR-003. Preserve verified results while withholding an unqualified success under incomplete platform coverage. Reconcile evidence from controller and device sections within the requested tenant.
- FR-004. Exercise legacy evidence, unsupported registration, mixed tenants, targeted discovery and pinned protected execution.

## Success criteria

Verify an unsupported device is never queried. An unsupported-only snapshot is indeterminate. A mixed inventory names gaps in every output. Contradictory markup cannot select a parser. Existing reviewed paths still pass.

## Clarifications and scope

This release reports platform coverage. It does not add a new network platform, authorize any new operation or validate a customer environment.
