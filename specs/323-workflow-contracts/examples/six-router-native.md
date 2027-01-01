# six-router v1 · HEALTHY

2026-12-31T18:47:01+00:00 · native · REVIEWED OPERATIONS · 15577.418 ms

## Findings

- Alerts · none
- Gaps · none
- Advice · none
- Notes · Peer disappearance unassessed · the peer summary has no previous-run baseline. Image inventory only · upgrade readiness unassessed.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| power | `cml-lab-lifecycle.status` | none | succeeded | 951.192 |
| peers | `pyats-parallel-ops.bgp` | power | succeeded | 7310.126 |
| images | `pyats-upgrade-readiness.images` | power | succeeded | 7073.167 |
| r | `studio.report` | power, peers, images | succeeded | 0.031 |

## Measurements

- **power** · state STARTED · routers 6 · booted 6
- **peers** · devices 6 · established 16 · down 0 · zero 0 · unknown 0 · empty 0
- **images** · devices 6 · distinct versions 1 · bundle 0 · packages 0 · virtual 6 · other 0

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| cml-mcp · get_cml_labs | 1 | 10.923 |
| cml-mcp · get_nodes_for_cml_lab | 1 | 26.629 |
| pyats-mcp · pyats_list_devices | 2 | 326.552 |
| pyats-mcp · pyats_run_show_command_multi · show ip bgp summary | 1 | 5427.093 |
| pyats-mcp · pyats_run_show_command_multi · show version | 1 | 5583.165 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 103319 | 21715 | 702 | 68 | 125736 | 43889 |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `redacted`
- Swamp run · `—`
- Baseline · `—`
- Definition · `redacted`
- Result · `redacted`
- GAIT commit · `redacted`
- Format · `netclaw.report.v1`
