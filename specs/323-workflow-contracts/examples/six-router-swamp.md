# six-router v1 · HEALTHY

2026-12-31T18:47:54+00:00 · swamp · REVIEWED OPERATIONS · 18538.413 ms

## Findings

- Alerts · none
- Gaps · none
- Advice · none
- Notes · Peer disappearance unassessed · the peer summary has no previous-run baseline. Image inventory only · upgrade readiness unassessed.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| power | `cml-lab-lifecycle.status` | none | succeeded | 999.151 |
| peers | `pyats-parallel-ops.bgp` | power | succeeded | 6941.391 |
| images | `pyats-upgrade-readiness.images` | power | succeeded | 6974.448 |
| r | `studio.report` | power, peers, images | succeeded | 0.042 |

## Measurements

- **power** · state STARTED · routers 6 · booted 6
- **peers** · devices 6 · established 16 · down 0 · zero 0 · unknown 0 · empty 0
- **images** · devices 6 · distinct versions 1 · bundle 0 · packages 0 · virtual 6 · other 0

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| cml-mcp · get_cml_labs | 1 | 10.762 |
| cml-mcp · get_nodes_for_cml_lab | 1 | 47.758 |
| pyats-mcp · pyats_list_devices | 2 | 299.305 |
| pyats-mcp · pyats_run_show_command_multi · show ip bgp summary | 1 | 5277.367 |
| pyats-mcp · pyats_run_show_command_multi · show version | 1 | 5363.307 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 122897 | 2171 | 755 | 104 | 125823 | 48499 |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `redacted`
- Swamp run · `redacted`
- Baseline · `—`
- Definition · `redacted`
- Result · `redacted`
- GAIT commit · `redacted`
- Format · `netclaw.report.v1`
