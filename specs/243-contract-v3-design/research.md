# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- The signed protected contract v1/v2 fixes two inference calls and one tool call; shared agents (spec 240) and budgets (spec 239) need limits carried in the signed approval.
- A new schema id per version keeps v1/v2 valid, so rollback is removing v3 acceptance. The limits block must never exceed the operator ceiling or the grant, which `within_grant` checks.
- Implementing enforcement without review and live qualification is against the standing rule, so the module is inert and a test asserts nothing imports it.
