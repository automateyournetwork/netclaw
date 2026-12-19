# Plan

1. `protected_analysis.py`: `delegate_task`, `SUBAGENT`, `BORDER_TOOLS`, `validate_delegate_call`, `network_resources`; tools cap 6; broker pre-check and definitive Border refusals.
2. `protected_analysis_service.py`: `parent_operation_id`; `_pool` and savepoint in `_decide`; parent-bound and account-bound liveness; `delegate`, `children`, `parent`; `AnalysisBorder.delegate` and the shared `_dispatch`; member `delegate` callable.
3. `protected_service.py` / `service.py`: bridge, handler, `_subject_active`, lineage in views, children reconciled first.
4. `protected_docker.py`: `delegate_task` native tool, bounded by the analysis's remaining time; prompt.
5. HUD: sub-agent grant checkbox, lineage links.
6. Tests; live (`qualify_service.py --scenario delegate|cancel`); docs; release 2.1.30.

## Tasks
- [x] Delegation contract and validation
- [x] Shared budget pool
- [x] Liveness: parent, grant, cancel, disabled account
- [x] Border signing and member waiting
- [x] HUD
- [x] 8 Python tests, HUD test
- [x] Live: delegation; cancellation while a sub-agent runs
- [ ] Nested delegation, OpenClaw-native sub-agent sessions, Code Mode (not planned inside protected execution)
