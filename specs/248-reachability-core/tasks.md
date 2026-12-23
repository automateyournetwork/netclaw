# Spec 248 hostname follow-up

The [original tasks](plan.md#tasks) cover the initial release. This correction addresses FR-1.

- [X] T001 Reproduce hostname truncation and cover resolution, clarification and IP inputs in `tests/reachability/test_reachability_core.py`.
- [X] T002 Preserve whole endpoints in `reachability/model.py` for both request forms.
- [X] T003 Verify the CLI and reachability tests, run repository checks and record results in `verification.md`.
- [X] T004 Restore punctuation handling for CIDR prefixes and hostnames while preserving IPv6 and whole endpoints.
- [X] T005 Preserve endpoints before adjacent protocol and service names, and test the boundary against partial matches.
