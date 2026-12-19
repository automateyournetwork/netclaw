# Research

_Recorded after release on 2026-12-19: the research for this spec was done but not written to research.md, which Principle XVI and `scripts/verify-spec-artifacts.py` require. This file records it; nothing in the release changed._

- Live probe of DefenseClaw 1.0.4 with a capture server as its `base_url`: it inspects and forwards Chat Completions (`POST /v1/chat/completions`, `max_completion_tokens`, function tools, `stream` removed), but blocks a Responses API passthrough to a private address.
- Options: patch DefenseClaw (rejected: third-party, signed artifact), bypass it (rejected: the guard must inspect every call), or translate inside NetClaw's own fence after DefenseClaw has inspected the call (chosen).
- Translation is limited to what maps exactly: text, function calls and tool results; reasoning output is dropped; anything else is refused.
