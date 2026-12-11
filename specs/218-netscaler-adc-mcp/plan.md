# Implementation Plan: NetScaler (Citrix ADC) MCP integration, read-only by default

**Branch**: `218-netscaler-adc-mcp` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/218-netscaler-adc-mcp/spec.md` (issue #399)

## Summary

A NetClaw-authored FastMCP stdio proxy, `netscaler-mcp`, fronts the operator's own container of the
official `netscaler/netscaler-mcp-server` Tech Preview (pinned by digest, 127.0.0.1 only, HTTPS). The
proxy exposes nine tools (status, discover, get, HA status, vserver diagnosis, SSL expiry, system
health, Gateway overview, gated change) and enforces a deny-by-default operation allow-list, bounded
output, HA awareness and the change workflow. A stdlib launcher (`scripts/netscaler-mcp.sh`) prints the
read-only NITRO command policy, stores secrets through the private env writer, creates the local TLS
certificate and starts the container with refusals for unsafe settings. The skill
`citrix-netscaler-adc-ops`, `docs/NETSCALER.md`, an offline contract suite and an opt-in Docker lab
complete it.

## Technical Context

**Language/Version**: Python 3.10+ (proxy, launcher); Bash wrapper
**Primary Dependencies**: `fastmcp==4.1.2`, `fastmcp-slim==4.1.2`, `mcp==2.3.0` (its `httpx2` client), `certifi` floor; launcher stdlib only (+ `openssl` CLI for `tls-init`)
**Storage**: none; GAIT JSONL at `~/.openclaw/gait/netscaler-mcp.jsonl`; TLS material under `~/.openclaw/netscaler/` (0700/0600)
**Testing**: pytest suite `tests/netscaler/` (kind `pytest`) with a mock NITRO and a mock upstream MCP over loopback TLS; opt-in `tests/netscaler/live_lab.py` (Docker)
**Target Platform**: macOS and WSL2/Linux with Docker (upstream image is linux/amd64)
**Project Type**: vendored MCP proxy + admin CLI + skill + docs
**Constraints**: no secret in argv, output, logs, audit or `docker inspect`; HTTPS on both legs outside a declared lab; deny-by-default
**Scale/Scope**: one appliance (or HA pair) per container; NITRO answers capped at 4 MiB upstream and 60,000 characters to the model by default

## Constitution Check

| Principle | Status |
|---|---|
| I/II Safety, read-before-write | PASS: read-only default; writes need baseline + verify |
| III Change control | PASS: approval + ServiceNow CR (fail closed) + primary node |
| IV GAIT audit | PASS: every proxy call writes a redacted JSONL record |
| V MCP-native | PASS: official vendor MCP server behind a stdio proxy |
| IX/XIII Security, credentials | PASS: private env writer, 0600, mounted secret file, loopback, TLS |
| XI Artifact coherence | PASS: ADDING-AN-MCP surfaces, counts, HUD, catalog, installer |
| XV Backwards compatibility | PASS: additive |
| XVI Spec-driven | PASS: spec, research, plan, tasks, contracts, verification |
| XVII WordPress milestone | N/A for this autonomous run |

## Project Structure

```text
specs/218-netscaler-adc-mcp/   spec, research, plan, tasks, data-model, quickstart, contracts/, checklists/, verification
mcp-servers/netscaler-mcp/      server.py, ns_policy.py, ns_config.py, ns_upstream.py, ns_shape.py, ns_gates.py, ns_service.py, README.md, requirements.txt
scripts/netscaler-mcp.sh        wrapper -> scripts/netscaler_mcp.py
workspace/skills/citrix-netscaler-adc-ops/SKILL.md
docs/NETSCALER.md, docs/releases/2.0.7.md
tests/netscaler/                conftest, mock_nitro, mock_upstream, mock_nitro_server, test_*.py, live_lab.py
config/                         openclaw.json, mcp-env-defaults.json, installer-access.json, components/*, python-components/netscaler.txt
```

## Design

- `ns_policy.classify(name)` -> read | write | denied (R1, FR-002/004); `read_arguments` blocks URL injection (FR-005).
- `ns_service.Service._read` is the single read path: classify -> HA role (cached 30 s) -> `execute_tool` -> classify payload -> shape (FR-006/007).
- `ns_service.Service.change`: classify -> writes enabled -> approved_by -> CR -> fresh HA primary -> baseline -> write -> read-back -> GAIT (FR-003).
- `ns_upstream.Upstream`: httpx2 with an `ssl.SSLContext` from the CA bundle (or certifi), no redirects, no proxy env, 4 MiB cap, legacy MCP mode for the 1.x upstream (FR-008).
- `scripts/netscaler_mcp.py`: `problems()` preflight and `docker_args()`; password mounted at `/run/secrets/nitro_password` and exported inside the container by `/bin/sh -c` (FR-009/010).

## Tasks

See [tasks.md](tasks.md).
