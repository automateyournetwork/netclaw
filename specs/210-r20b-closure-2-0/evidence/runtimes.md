# Evidence: runtimes (spec 210 US5, T033–T037)

## T033 — Hermes as a multi-user (protected) Border: SUPPORTED

A protected Border is control-only: it never runs the agent harness, and members execute. `FederationService.start_runtime` returns on the protected path before any Hermes runtime starts, and the posture check requires `hermes_runtime is None` (`bgp/federation/posture.py`). The Border therefore does not depend on its runtime kind.

**Changes:**
- **`scripts/lib/protected_role.py`:** `runtime_kind: hermes` is accepted when `role == border` and `control_only is True`, standalone and HA.
  - The new `border_harness_check` refuses a Hermes Border whose home holds `config.yaml`/`config.yml`, which is where Hermes keeps its models, providers and MCP servers. It also refuses an `openclaw.json` that is anything other than the control-only marker.
  - OpenClaw behaviour is unchanged.
- **`ui/netclaw-visual/src/hud-server/protected-server.js`:**
  - `kind` may be `openclaw` or `hermes`.
  - `/api/runtime` reports the real kind.
  - The open-lab remote HUD workspace (`workspace` key) still requires an OpenClaw upstream (`invalid_workspace`).
- **Private workspace:** independent of the Border kind. Its runtime bindings are per member location and already allow `openclaw|hermes` (`workspace-runtime.js:80`).

**Tests:**
- `tests/n2n/test_hermes_border_210.py`: 8 cases.
  - A Hermes Border validates with `HERMES_HOME` and without `OPENCLAW_HOME`.
  - A Hermes Border is refused if it has a harness config, a non-marker `openclaw.json`, `control_only: false`, or a mismatched owner kind.
  - A non-HA Hermes member is refused.
  - The isolation-runtime hook.
- `ui/netclaw-visual/src/hud-server/protected-server.test.js`: a new Hermes test, plus the whole suite run under `NETCLAW_ISOLATION_RUNTIME=hermes`.

**Results (2026-12-09):**
- Python role and protected suites (172/173/174/183/198/206/209 plus 210): 119 passed with `NETCLAW_ISOLATION_RUNTIME=openclaw` and 119 passed with `=hermes`.
- HUD `protected-server.test.js`: 20/20 under both runtimes.
- Full HUD unit suite: 697/697.

## T034 hook (for the isolation runner)

`NETCLAW_ISOLATION_RUNTIME=openclaw|hermes` (default `openclaw`) selects the Border kind:
- in `ui/netclaw-visual/src/hud-server/protected-server.test.js`, where the fixture config `kind` covers the whole suite (the remote-HUD test is pinned to OpenClaw);
- in `tests/n2n/test_hermes_border_210.py::test_isolation_runtime_border_validates`.

Border-side manifest entries with `runtimes: ["openclaw","hermes"]` should run those two refs once per value.

## T035 — Hermes as a multi-user member: DECLARED 2.0 LIMIT

The bounded loop stopped at iteration 2 of 5.

**Iteration 1 (assessment).** Named execution on an OpenClaw member runs through `DockerExecutor`, using the `ollama` or `hosted` profile. Both pin `runtime_kind == 'openclaw'` and the qualified harness version `2026.7.1-2`, in `protected_docker.py`. The HA member adapter requires either that executor or the named Hermes diagnostic profile (`ha/member.py:31`). The diagnostic profile allows only the `subnet_calculator` tool, and it refuses named group changes and execution beyond it (`ha/member.py:48,123`).

Parity would need:
- a qualified Hermes agent image;
- Hermes variants of the hosted and Ollama adapters, with source pins;
- a qualified container inspection for the Hermes harness;
- live sandbox qualification, as spec 185 did for OpenClaw.

That is a release-scale build with sandbox spend. It cannot be completed or verified within 5 bounded iterations and zero cloud spend.

**Iteration 2 (pin the limit).** The existing restriction tests pass: `test_named_internal_206.py`, `test_named_role_206.py`, `test_mixed_runtime_149.py` and `test_hermes_*_149.py` (42 passed, 5 skipped for env-only reasons). `test_hermes_border_210.py::test_hermes_member_outside_the_named_ha_profile_stays_unqualified` shows that a non-HA Hermes member is refused with `cloud_harness_unqualified`.

**Declared limit (for the Admin guide):**
- In NetClaw 2.0, a Hermes installation can be a multi-user **Border**.
- A Hermes **member** in a multi-user group runs named execution only in the diagnostic profile: the subnet calculator, read-only.
- Full named execution on members needs OpenClaw.
- Single-user Hermes (Border, member or standalone, specs 149/206) is unchanged.

## T036/T037 — raw harness: VERIFIED (Claude Code), documented (Codex)

`docs/RAW-HARNESS.md` describes the mode as single-user, with no multi-user, RBAC or audit-attribution claims.

**Live verification** used Claude Code 2.1.340 on macOS, on 2026-12-09, in a scratch project with no gateway:

| Run | Configuration | Prompt | Result |
|---|---|---|---|
| MCP only | `.mcp.json` → the subnet calculator stdio server; `--strict-mcp-config --allowedTools mcp__subnet__subnet_calculator` | usable hosts and first usable address of 10.20.30.0/27 | `30, 10.20.30.1` (correct); 3 turns, no error, no permission denials |
| Skill + MCP | `.claude/skills/subnet-calculator` (NetClaw skill copied unchanged), same MCP | wildcard mask of 192.168.4.0/22, naming the skill | `0.0.3.255`, "Skill used: subnet-calculator" (correct); 3 turns, no error |

Total model cost was about $0.26. No cloud resources were used.

**CI smoke test:** `tests/unit/test_raw_harness_210.py`, in the `unit` contract suite, which `mcp-reconciliation.yml` runs. It checks three things:
- the in-repo `bgp-intel-mcp` server initializes over stdio and lists tools;
- all 245 skills have loadable `name`/`description` front matter;
- the documented example parses.

3/3 passed locally. The file is under `tests/unit/` rather than `tests/` because no CI job collects top-level `tests/test_*.py`.

**Codex:** documented only (`~/.codex/config.toml` example). This was the planned default; it is not separately verified.
