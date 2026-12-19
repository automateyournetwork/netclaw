# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- #472 has 28 acceptance criteria; several need live Foundry, a current OpenClaw on x86_64 and an Entra tenant. The decision was to ship what is testable offline first and record the rest as roadmap, without touching signed enforcement.
- Existing state: `config/openclaw.json` lists MCP servers and `workspace/skills/` the skills, but nothing records which are qualified for protected or enterprise use. A registry with fixed states and repository evidence makes that explicit; unknown entries default to NOT_QUALIFIED.
- Alternatives considered: annotating `openclaw.json` (rejected: it is runtime configuration, not a reviewed qualification record) and a database (rejected: stdlib JSON is reviewable in PRs).
