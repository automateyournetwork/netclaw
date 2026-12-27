#!/usr/bin/env python3
"""mcp-call.py — Send a single MCP tool call with proper protocol handshake.

Usage:
    python3 mcp-call.py [--pass-env NAME] <server-command> <tool-name> [arguments-json]

Examples:
    python3 mcp-call.py "python3 -u /path/to/netclaw/scripts/pyats-stdio.py" pyats_list_devices
    python3 mcp-call.py "npx -y @drawio/mcp" open_drawio_mermaid '{"content":"graph TD; A-->B"}'
    python3 mcp-call.py "node /path/to/markmap/dist/index.js" create_markmap '{"content":"# Root"}'
"""

import json
import os
import select
import shlex
import subprocess
import sys
import time
import re
import importlib.util
from pathlib import Path


def component_helper():
    spec = importlib.util.spec_from_file_location('mcp_launch', Path(__file__).with_name('component-launch.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def send(proc, msg):
    """Send a JSON-RPC message to the MCP server via stdin."""
    proc.stdin.write((json.dumps(msg) + "\n").encode())
    proc.stdin.flush()


def recv(proc, timeout=30, expected_id=None):
    """Read JSON-RPC messages from stdout and return the matching response.

    Some MCP servers emit startup logs or notifications before the response we
    care about. This function tolerates non-JSON lines and can optionally wait
    for a specific JSON-RPC id.
    """
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        remaining = max(0, deadline - time.monotonic())
        if not select.select([proc.stdout], [], [], remaining)[0]:
            break

        raw = proc.stdout.readline()
        if not raw:
            return None

        line = raw.decode(errors="replace").strip()
        if not line:
            continue

        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            # Ignore non-JSON log lines on stdout.
            continue

        if expected_id is not None and msg.get("id") != expected_id:
            continue

        return msg

    return None


def split_server_command(server_cmd):
    """Split a command string and extract leading KEY=VALUE environment assignments."""
    env = {}
    parts = shlex.split(server_cmd)
    cmd_parts = []

    for part in parts:
        if not cmd_parts and "=" in part and not part.startswith("="):
            key, value = part.split("=", 1)
            if key and all(ch.isalnum() or ch == "_" for ch in key):
                env[key] = value
                continue
        cmd_parts.append(part)

    if not cmd_parts:
        raise ValueError("Missing executable")

    return cmd_parts, env


# Older skills invoke these scripts directly instead of using component-launch.
# Only the actual configured entry point may receive its provider's settings.
SCRIPT_KEYS = {
    'MULTIVENDOR_MCP_SCRIPT': (
        'MULTIVENDOR_INVENTORY_PATH', 'MULTIVENDOR_INVENTORY_SOURCE', 'MULTIVENDOR_KNOWN_HOSTS',
        'MULTIVENDOR_MAX_WORKERS', 'MULTIVENDOR_TIMEOUT_S', 'MULTIVENDOR_SSH_STRICT',
        'MULTIVENDOR_WRITE_ENABLED', 'MULTIVENDOR_BASELINE_DIR', 'MULTIVENDOR_GENERATED_PATH',
        'MULTIVENDOR_LAB_GROUPS', 'SERVICENOW_INSTANCE_URL', 'SERVICENOW_USERNAME', 'SERVICENOW_PASSWORD'),
    'RAG_MCP_SCRIPT': (
        'RAG_CRAWL_MAX_PAGES', 'RAG_DATA_DIR', 'RAG_EMBEDDING_MODEL', 'RAG_INGEST_ALLOWED_ROOTS',
        'RAG_INVESTIGATION_MAX_COLLECTIONS', 'RAG_MAX_DOC_MB', 'RAG_MAX_DOC_PAGES', 'RAG_MAX_ROUNDS',
        'RAG_RELEVANCE_FLOOR', 'RAG_RERANKER_MODEL', 'RAG_RERANK_ENABLED', 'RAG_SCOPE_KEY',
        'RAG_SNAPSHOT_WARN_DAYS', 'RAG_URL_ALLOWED_NETS', 'RAG_URL_ALLOW_PRIVATE', 'RAG_URL_ALLOW_PROXY',
        'HF_HOME', 'HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE'),
    'F5_MCP_SCRIPT': ('F5_AUTH_STRING', 'F5_IP_ADDRESS'),
    'CATC_MCP_SCRIPT': ('CATALYST_CENTER_HOST', 'CATALYST_CENTER_USERNAME',
                        'CATALYST_CENTER_PASSWORD', 'CATALYST_CENTER_VERIFY_SSL'),
    'GAIT_MCP_SCRIPT': ('GAIT_VENV',),
    'MEMPALACE_MCP_SCRIPT': ('MEMPALACE_MCP_PYTHON', 'MEMPALACE_HOME', 'MEMPALACE_DB_PATH'),
    'ACI_MCP_SCRIPT': ('APIC_URL', 'USERNAME', 'PASSWORD'),
    'ISE_MCP_SCRIPT': ('ISE_BASE', 'ISE_USERNAME', 'ISE_PASSWORD'),
    'SDWAN_MCP_SCRIPT': ('VMANAGE_IP', 'VMANAGE_USERNAME', 'VMANAGE_PASSWORD'),
    'CISCO_PSIRT_MCP_SCRIPT': ('CISCO_CLIENT_ID', 'CISCO_CLIENT_SECRET',
                              'CISCO_PSIRT_CACHE_DIR', 'CISCO_PSIRT_CACHE_TTL_S'),
    'CLAB_MCP_SCRIPT': ('CLAB_API_SERVER_URL', 'CLAB_API_USERNAME', 'CLAB_API_PASSWORD'),
    'PROTOCOL_MCP_SCRIPT': ('BGP_DAEMON_API',),
}

# HUD and other first-party callers invoke these checkout paths directly.
# RAG_MCP_SCRIPT is documented for skills but is not written by the installer.
REPO_ROOT = Path(__file__).resolve().parents[1]
REPO_SCRIPTS = {
    str(REPO_ROOT / 'mcp-servers/rag-mcp/rag_mcp_server.py'): SCRIPT_KEYS['RAG_MCP_SCRIPT'],
    str(REPO_ROOT / 'scripts/gait-stdio.py'): SCRIPT_KEYS['GAIT_MCP_SCRIPT'],
    str(REPO_ROOT / 'scripts/mempalace-stdio.py'): SCRIPT_KEYS['MEMPALACE_MCP_SCRIPT'],
    str(REPO_ROOT / 'mcp-servers/jev-mcp/server.py'): (
        'JEV_ENABLED', 'JEV_BASE_URL', 'JEV_ENDPOINT', 'JEV_MODEL', 'JEV_API_KEY',
        'TYPESAFE_API_KEY', 'JEV_COMPATIBLE_API_KEY', 'JEV_COMPATIBLE_KEY_ENDPOINT',
        'JEV_DAILY_LIMIT_USD', 'JEV_CASE_LIMIT_USD', 'JEV_INPUT_PRICE_PER_MILLION',
        'JEV_TIMEOUT_SECONDS', 'JEV_DATA_DIR', 'JEV_TASK_ID', 'JEV_GAIT_ROOT', 'GAIT_VENV'),
    str(REPO_ROOT / 'mcp-servers/tavus-pal-mcp/server.py'): ('OPENCLAW_HOME',),
}


def command_tail(parts):
    tail = parts[1:]
    if tail[:1] == ['-u']:
        tail = tail[1:]
    return tail


def same_script(left, right):
    if not left or not right:
        return False
    if left == right:
        return True
    try:
        return Path(left).resolve() == Path(right).resolve()
    except OSError:
        return False


def launcher_component(parts, helper):
    """Recognize mcp-call commands that start the shared component launcher."""
    tail = command_tail(parts)
    if len(tail) not in (2, 4):
        return None
    launch = tail[0]
    expected = REPO_ROOT / 'scripts/component-launch.py'
    if launch != 'scripts/component-launch.py' and not same_script(launch, expected):
        return None
    component = tail[1]
    if component not in helper.CONTRACT:
        return None
    if len(tail) == 2:
        return component, None
    if tail[2] != '--server':
        return None
    return component, tail[3]


def owned_script_keys(parts, inherited):
    tail = command_tail(parts)
    if not tail:
        return None
    script = tail[0]
    for variable, keys in SCRIPT_KEYS.items():
        configured = inherited.get(variable)
        if configured and (same_script(script, configured) or script == configured):
            if tail == [script] or (variable == 'SDWAN_MCP_SCRIPT'
                                    and tail == [script, '--transport', 'stdio']):
                return variable, keys
    for owned, keys in REPO_SCRIPTS.items():
        if not same_script(script, owned):
            continue
        if tail == [script]:
            return owned, keys
        if owned.endswith('mcp-servers/jev-mcp/server.py') and len(tail) == 3 and tail[1] == '--read-task-id':
            return owned, keys
    return None


def direct_environment(helper, parts, inherited, assignments, requested):
    selected = set(requested)
    match = owned_script_keys(parts, inherited)
    if match:
        variable, keys = match
        # Preserve the historical ISE aliases without accepting executable,
        # path, or import overrides for a credential-bearing script.
        aliases = {'ISE_BASE', 'USERNAME', 'PASSWORD'} if variable == 'ISE_MCP_SCRIPT' else set()
        if requested or not assignments.keys() <= aliases:
            raise ValueError('Unsupported direct server override')
        selected.update(keys)
        if variable == 'MULTIVENDOR_MCP_SCRIPT':
            selected.update(k for k in inherited if re.fullmatch(
                r'MULTIVENDOR_(?:[A-Z0-9]+_)*(?:USERNAME|PASSWORD|ENABLE|KEY_FILE)', k))
    result = helper.child_environment(inherited, selected)
    result.update(assignments)
    result['PYTHON_DOTENV_DISABLED'] = '1'
    return result


def main():
    # Explicit component mode and legacy skills share the installer's binding.
    requested = set()
    while len(sys.argv) > 2 and sys.argv[1] == '--pass-env':
        name = sys.argv[2]
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', name) or name not in os.environ:
            sys.exit('Requested environment variable is invalid or unavailable.')
        requested.add(name)
        del sys.argv[1:3]
    component = None
    if len(sys.argv) > 2 and sys.argv[1] == '--component':
        component = sys.argv.pop(2)
        sys.argv.pop(1)
        sys.argv.insert(1, component)
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} [--pass-env NAME] <server-command> <tool-name> [arguments-json]", file=sys.stderr)
        sys.exit(1)

    server_cmd = sys.argv[1]
    tool_name = sys.argv[2]

    if len(sys.argv) > 3:
        try:
            args_json = json.loads(sys.argv[3])
        except json.JSONDecodeError as exc:
            print(f"Error: arguments-json must be valid JSON ({exc})", file=sys.stderr)
            sys.exit(1)
    else:
        args_json = {}

    helper = component_helper()
    cwd = None
    try:
        cmd_parts, assignments = split_server_command(server_cmd)
        if component == "blender" or (not component and cmd_parts == ["uvx", "blender-mcp"]):
            # Migrate the exact former invocation without downloading any package.
            cmd_parts = [sys.executable, "-I", "-S", "-u", str(Path(__file__).resolve().with_name("blender-mcp.py"))]
            env = {k: os.environ[k] for k in ("PATH", "LANG", "HOME") if k in os.environ}
            match = None
        else:
            match = ((component, None) if component else
                     helper.legacy_component(cmd_parts, os.environ) or
                     launcher_component(cmd_parts, helper))
            if match:
                # Inline assignments must not redirect interpreter records or scripts.
                if requested or assignments:
                    raise ValueError('Unsupported component override')
                cmd_parts, env, cwd = helper.resolve(*match, env=os.environ)
            else:
                env = direct_environment(helper, cmd_parts, os.environ, assignments, requested)
    except (KeyError, OSError, ValueError):
        print('Component unavailable: check its installed runtime and launcher; no tool was called.', file=sys.stderr)
        sys.exit(1)
    try:
        proc = subprocess.Popen(cmd_parts, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=env, cwd=cwd)
    except (OSError, ValueError):
        sys.exit('MCP server could not be started.')
    try:
        # Step 1: Initialize
        send(proc, {
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "netclaw", "version": "1.0"},
            },
        })
        init_resp = recv(proc, timeout=60, expected_id=0)
        if not init_resp or 'error' in init_resp or not isinstance(init_resp.get('result'), dict):
            sys.exit("Error: No response to initialize")

        # Step 2: Initialized notification
        send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        time.sleep(0.1)

        # Step 3: Tool call
        send(proc, {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list" if tool_name == '--list-tools' else "tools/call",
            "params": {} if tool_name == '--list-tools' else {"name": tool_name, "arguments": args_json},
        })
        tool_timeout = float(os.environ.get("MCP_CALL_TIMEOUT", "30"))
        resp = recv(proc, timeout=tool_timeout, expected_id=1)
        if not resp:
            sys.exit("Error: No response to tool call")
        result = resp.get("result")
        if "error" in resp or not isinstance(result, dict) or result.get("isError"):
            sys.exit("MCP tool failed. Server diagnostics were withheld.")
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, TypeError, AttributeError):
        sys.exit("MCP communication failed.")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    main()
