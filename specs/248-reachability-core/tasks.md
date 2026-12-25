# Spec 248 request normalization follow-ups

The [original tasks](plan.md#tasks) cover the initial release. Both corrections address FR-1.

## Hostnames

- [X] T001 Reproduce hostname truncation and cover resolution, clarification and IP inputs in `tests/reachability/test_reachability_core.py`.
- [X] T002 Preserve whole endpoints in `reachability/model.py` for both request forms.
- [X] T003 Verify the CLI and reachability tests, run repository checks and record results in `verification.md`.
- [X] T004 Restore punctuation handling for CIDR prefixes and hostnames while preserving IPv6 and whole endpoints.
- [X] T005 Preserve endpoints before adjacent protocol and service names, and test the boundary against partial matches.

## Port validation

- [X] T006 Reproduce truncated ports, spaced ranges and invalid JSON ports in `tests/reachability/test_reachability_core.py`.
- [X] T007 Update `reachability/model.py` to preserve complete expressions and ask for clarification on invalid ports.
- [X] T008 Check CLI and MCP outcomes, run the reachability suite and repository checks, and record results in `verification.md`.
- [X] T009 Cover adjacent scope selectors and quoted expressions in `test_reachability_core.py`, refine port extraction in `model.py` and review the result against the base parser.
- [X] T010 Verify quoted questions, smart quotes and grouped selectors in the core tests and check the staged release files.
- [X] T011 Test ICMP port errors, quoted ports before protocols, nested quotes and whitespace inside grouped selectors.
- [X] T012 Check scope selectors after quoted requests, multiple quote pairs and compact ranges after quoted lower bounds.
- [X] T013 Validate quoted values in full and preserve protocol suffixes and grouped, quoted scope selectors.
- [X] T014 Share quote handling across ports and scopes. Test nested values, suffixed ranges, scope labels and Markdown fences.
