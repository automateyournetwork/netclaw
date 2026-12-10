# Coordinator ledger: items not owned by a cluster, plus cross-cluster resolutions

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| C#5 | note | FALSE-POSITIVE | none | `mcp-servers/hermes-hud-mcp/server.py:66`, `ledger.py:74-79,181-186` |
| C#29 | note | FIXED | `mcp-servers/analysis-mcp/loader.py`: `_positive_int_env()` replaces bare `int()` of `ANALYSIS_MAX_FILE_BYTES` / `ANALYSIS_MAX_ROWS` | manual: `ANALYSIS_MAX_ROWS=abc` → warning + default 2000000; `=50` → 50 |
| F-032 | Medium | FIXED | Overall state: the code side is FALSE-POSITIVE (cluster C, no custom CA handling). The pin side is FIXED (cluster G, `certifi>=2026.10.18`). | `tests/unit/test_211_dependency_floors.py` |

## C#5: a gap flag hardcoded to false

The report gives no file. The only hardcoded `gap` flag at HEAD is in `hermes_hud_events`
(`hermes-hud-mcp/server.py:66`). Events are paged by `sequence > cursor` within one request
(`ledger.py:185`). Retention deletes a request's evidence, acknowledgments and request row
together (`ledger.py:77-79`), never part of the stream. After a deletion, `self.request()`
at `ledger.py:182` raises instead of returning a short page. A gap inside a live request's
stream therefore cannot happen, so `gap: False` is always true. Decision: FALSE-POSITIVE.

## C#29: int() of env vars at import time

The only project-owned `loader.py` is `mcp-servers/analysis-mcp/loader.py:52-53`. Before the
fix, a typo in either bound crashed server start with a traceback. A zero or negative value
would also have been accepted silently, which disables or breaks the bound. Now an invalid or
non-positive value logs to stderr and keeps the safe default. Decision: FIXED (robustness).

## C#24 follow-up: peering-setup.sh status output

Cluster E fixed C#24 in the capture decoder. It also flagged the same pattern in
`scripts/peering-setup.sh status`, which prints daemon-reported peer names, states and RIB
fields. The coordinator now passes each value through `isprintable()` before printing, so a
peer-supplied ESC sequence shows as `?` instead of reaching the terminal (checked by hand:
`x\x1b[2Jevil` prints as `x?[2Jevil`).

## F-009 pin verification (online)

On 2026-12-10 the coordinator downloaded `uv-x86_64-unknown-linux-gnu.tar.gz` for 0.13.13 from
the astral-sh/uv GitHub release. Its SHA-256, the release's published `.sha256` asset and the
pin in `scripts/ha-r09-vm-bootstrap.sh` all equal
`f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9`. The independent reviewer
confirmed the Docker key fingerprint and the OpenShell `.deb` hash, which match the existing
spec199 pins.
