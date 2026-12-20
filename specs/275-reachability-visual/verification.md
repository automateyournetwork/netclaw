# Verification

## Offline
`tests/reachability/test_reachability_visual_275.py` has 7 tests:
- Mermaid structure, edges and root cause;
- SVG well-formed, with evidence on every hop;
- HTML self-contained and script-free, with evidence rows;
- untrusted text inert in all three formats;
- path cap;
- unknown format refused;
- CLI and MCP wiring.

Results: reachability, protected and setup tests, 269 passed. The venv without paramiko: 245 passed, 1 skipped.

## Rendered checks (2026-12-20)
- Mermaid 11 in headless Chrome parsed and drew the NetScaler ACL-deny chart with no parse error.
- The HTML report for the same result was viewed as a screenshot: banner, lanes, root cause, recommendation, policy, transformations, legs and evidence table.

## Live (DevNet always-on IOS-XE, read-only)
`--output mermaid`, `svg` and `html` were rendered for the regression flow (ALLOWED, 7 commands), and `html` for a flow with no route. No `<script>` in either report. Evidence is in `~/.local/share/netclaw/spec275-20261220/` (0600).
