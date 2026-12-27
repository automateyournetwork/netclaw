# Verification

## Local checks

Used an isolated Python 3.12.13 environment with FastMCP 4.1.2, pytest,
PyYAML and HTTPX. Both Compose files were rendered against synthetic inputs
with the Docker endpoint pointed at a nonexistent local socket. Docker
Compose v5.3.0 reported the expected capability and privilege settings.
The gNMI case also checked that a missing environment file selection fails
and literal dollar signs survive raw environment parsing.

```sh
python3 -m pytest -o addopts='' -q -rs tests/unit/test_container_privileges.py tests/unit/test_production_change_gates.py tests/itential-gateway
python3 scripts/verify-spec-artifacts.py
git diff --cached --check
```

The test selection passed 137 cases, including five new container tests.
The Compose rendering tests skip when the CLI plugin is unavailable.

## Live checks still required

No Docker daemon, image build, privileged operation, endpoint or live gateway
was used. A separate macOS Python 3.12 environment installed the gNMI requirements
from wheels. With networking blocked, imports of gnmi_client, itsm_gate,
subscription_manager, fastmcp_tasks and gnmi_mcp_server passed with no
device targets configured. The image build checks runtime imports
after switching users. On a deployment host, verify startup, discovery and
certificate access with a permitted read. For the gateway, verify provisioning,
Platform reconnection, health and any site-specific services after recreation.
The restrictions apply to the supplied Compose paths. Direct Docker launches
and customized deployment files must supply equivalent restrictions.
