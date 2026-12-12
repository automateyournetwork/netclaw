# Verification: spec 218 NetScaler ADC MCP integration

Date: 2026-12-11. Host: Apple Silicon macOS, Docker 29.8.2 (OrbStack, amd64 emulated).

## Honest status

| Area | Status |
|---|---|
| Proxy policy, gates, bounds, HA logic, TLS client, launcher | **Offline contract suite** (157 tests) |
| Real upstream image `netscaler/netscaler-mcp-server` (Tech Preview) behind the proxy | **Live in a Docker lab** (27/27 checks) |
| NITRO appliance | **Mock only** (`tests/netscaler/mock_nitro_server.py`, HTTPS, read-only emulation) |
| Custom command policy (`scripts/netscaler-mcp.sh policy`) on a real NetScaler | **Not validated** |
| Real HA pair, `hanode`/`sslcertkey`/`system` stat field values | **Mock-tested, not live-validated** (field names from the upstream catalogue) |
| ServiceNow change-record gate | **Mock-tested, not live-validated** |
| OAuth on the upstream container | **Mock-tested** (bearer header to a mock upstream); not run against the real image with an issuer |
| NetScaler CPX | **Could not run on this host** (below) |

## Offline gates

| Command | Exit |
|---|---|
| `python3 scripts/run-contract-tests.py --suite netscaler --prepare` | 0 (PASS) |
| `python3 scripts/run-contract-tests.py --suite netscaler` | 0 (PASS; 157 passed, Python 3.12 env) |
| `python3 scripts/verify-spec-artifacts.py` | 0 |
| `python3 scripts/reconcile-mcp.py --surface skill-limits` | 0 (246 skills; prompt chars at 82%, existing note) |
| `python3 scripts/reconcile-mcp.py` | 1: every surface passes except `startup`, which reports the same 25 servers with missing modules in this host's interpreter on pristine main `dfc70026` (checked from a `git archive` snapshot); `netscaler-mcp` itself starts |
| `python3 scripts/check-server-startup.py --only netscaler-mcp` | 0 |
| `python3 scripts/build-catalog.py --check` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 (120 components, 246 skills) |
| `python3 scripts/verify-catalog-coverage.py` | 0 |
| `python3 scripts/verify-inventory-counts.py` | 0 |
| `pytest tests/unit/test_mcp_env_defaults.py tests/unit/test_211_dependency_floors.py tests/unit/test_installer_followups.py tests/test_setup_catalog.py tests/test_readme_traceability_210.py` | 0 |
| `pytest tests/unit tests/test_*.py` (broad run) | no failure that is not also present on pristine main in the same interpreter |
| `npm test` in `ui/netclaw-visual` | 0 (711 tests, 0 failed) |

## Docker lab (`tests/netscaler/live_lab.py`)

Network `ns218-lab`; containers `ns218-mock-nitro` (python:3.12-slim, `--memory 128m`) and
`ns218-upstream` (pinned upstream image started with the launcher's own `docker_args`: `--memory 1g`,
`--cpus 1`, `--read-only`, `--cap-drop ALL`, `--user`, 127.0.0.1 publish). The proxy ran on the host
over verified HTTPS to the container; the container verified the mock NITRO certificate.

All 27 checks passed:

1. secret stored 0600, not in argv
2. launcher refuses nsroot
3. docker args: digest pin, loopback publish, memory cap, no secret in argv
4. upstream `/health` over verified HTTPS
5. proxy exposes 9 tools, no `execute_tool`
6. `netscaler_status` ok; upstream tools `discover_tool`, `execute_tool`; HA role primary
7. real upstream `discover_tool` (hybrid search), each hit labelled read/write
8. `lbvserver_get` bounded with visible truncation (126 total, 10 returned, next offset 10)
9. `filter_expr` forwarded
10. "why is web_lb DOWN": likely cause "all 2 bound backends are not UP"
11. HA status (Primary/Secondary)
12. SSL expiry (1 expired, 1 expiring, 1 ok)
13. system health
14. Gateway overview
15. `ns_stat_get` refused with hint (upstream defect)
16. `netscaler_change` refused (read-only default)
17. delete through `netscaler_get` refused
18. never-list: `ns_reboot` refused
19. sensitive read `nsrunningconfig_get` refused
20. no write reached NITRO through the proxy (`write_attempts=[]`)
21. a direct upstream `execute_tool lbvserver_add` **is** forwarded to NITRO (the mock's read-only policy refused it): this is why the proxy and the read-only account are both required
22. upstream logged in with the dedicated account over verified TLS
23. GAIT trail written, no secret in it
24. NITRO password absent from upstream logs
25. NITRO password absent from `docker inspect` (mounted 0600 file)
26. mounted password file is 0600
27. upstream verifies the NITRO certificate (wrong CA: no login, errorcode 401)

Teardown: lab containers, network and work directory removed by the lab itself; confirmed no
`ns218*` container, network or volume remains. The CPX and upstream images were removed from the host
afterwards; `python:3.12-slim` remains in the local image cache.

## NetScaler CPX attempt

`quay.io/netscaler/netscaler-cpx:14.1-73.30` (linux/amd64 only, CPX Express licence, `EULA=yes`). Three
runs, `--memory 2g` each: `--cap-add NET_ADMIN` with `NS_CPX_LITE=1`; `--privileged`;
`--privileged --shm-size 1g`. Each exited within about 60 s after repeated
`nsrpc_shm_proc pid file not written properly !!! Retrying !!!`, then
`service[nsrpc_shm_proc] start failed with return code 1` and `Exiting CPX`. Several CPX daemons are
32-bit i386 binaries; under the arm64 host's amd64 emulation they do not start. A real NITRO target
therefore was not available; an x86_64 Linux host (or a VPX) is needed to validate the command policy
and field names.

## Images and digests

| Image | Digest | Platform | Use |
|---|---|---|---|
| `docker.io/netscaler/netscaler-mcp-server` (tag `tech-preview`, label 0.1.0) | `sha256:51fd2729cb8cfc83cf935ad6c95105b1ba330b9182c39fd89a14a711a63889a5` | linux/amd64 | upstream (pinned in `scripts/netscaler_mcp.py`) |
| `quay.io/netscaler/netscaler-cpx:14.1-73.30` | `sha256:a6dd380c6bccdf76b3514cefe7b6e0859d57dfa48811546c4419b74befbeee04` | linux/amd64 | attempted; would not start |
| `python:3.12-slim` | `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` (arm64) | linux/arm64 | mock NITRO container |
