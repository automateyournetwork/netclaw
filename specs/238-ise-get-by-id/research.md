# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- Spec 235 left two follow-ups: a get-by-id tool for ERS objects and per-version endpoint gating.
- ERS object URLs are `<resource>/<id>`; restricting `resource` to entries already in `urls.json` and `id` to `[A-Za-z0-9-]{1,64}` prevents path injection.
- Per-version gating would need a reviewed version probe; with only ISE 3.4 available for testing it was deferred and recorded as a limit.
- ISE separates ERS/OpenAPI and MnT permissions by admin group, which explains the 401/403 results users see; this is documented rather than coded around.
