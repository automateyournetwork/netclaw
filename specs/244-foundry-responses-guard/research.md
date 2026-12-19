# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- #472 asks for hosted Microsoft Foundry models. Foundry's current API is the Responses API at `/openai/v1/responses` with an `api-key` header.
- Responses features that store state or run provider-side tools (stored responses, `previous_response_id`, conversations, background runs, web/file search, code interpreter, remote MCP, computer use) would bypass NetClaw's fence, so they are refused; `store` must be explicitly false.
- Model availability on the test subscription: gpt-5-nano, gpt-4.1-nano and Model Router had zero quota; gpt-4o-mini and o4-mini versions were retired; gpt-oss-120b (GlobalStandard, 1K TPM) was available and used.
- A self-closing Content-Length response produced EBADF in the existing read loop; reading until `isclosed()` fixes both transports.
