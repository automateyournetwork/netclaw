# Tasks

- [x] T001 (FR-001) Resolve platform aliases and refuse unknown, absent or contradictory identities before interpreting device outputs. See `reachability/platforms.py` and `reachability/iosxe.py`.
- [x] T002 (FR-002) Represent offline, live and targeted coverage gaps in JSON and text without leaking unrelated tenant names or arbitrary device text. See `analyze.py`, `reachability/targeted.py` and `reachability/model.py`.
- [x] T003 (FR-003) Preserve verified results while withholding an unqualified success under incomplete platform coverage. Reconcile evidence from controller and device sections within the requested tenant. See `reachability/engine.py`.
- [x] T004 (FR-004) Exercise legacy evidence, unsupported registration, mixed tenants, targeted discovery and pinned protected execution. See `tests/reachability` and `tests/n2n/test_protected_reachability_261.py`.
- [x] T005 Complete the loopback HTTP fixture's request and response framing and regenerate the reachability skill descriptor with both catalog builders.
- [x] T006 Run the regression and release gates, update operator guidance and record verification.
