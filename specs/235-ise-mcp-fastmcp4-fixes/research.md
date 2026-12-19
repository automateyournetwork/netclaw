# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- The reporter's ISE 3.4 run showed 17 of 65 read tools failing at the pinned ISE_MCP commit `1374165`.
- FastMCP 4.x rejects a tool result that is a top-level JSON list; wrapping as `{"response": [...]}` keeps the data and satisfies it.
- Node-scoped URLs in `urls.json` contained an unformatted `{self.no_https_url}` placeholder; ISE's `/api/v1/deployment/node` lists the nodes, so the tool can fan out per node or take an explicit, validated hostname.
- `ISE_VERIFY_SSL` was lower-cased in full, which broke CA bundle paths; only the boolean comparison should ignore case.
- aiolimiter's private `_tokens` changed; the public `has_capacity` is the stable interface.
- Two endpoints are gone or 404 on ISE 3.4, so they are not registered.
- Upstream is a separate repository; NetClaw already delivers reviewed, hash-pinned edits through `config/fastmcp-external-patches.json`, which refuses to patch on drift. The owner later merged the same fixes upstream (ISE_MCP#6).
