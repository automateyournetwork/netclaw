"""Spec 210 T037: the raw harness (skills + MCP servers with no gateway) keeps working.

The live check is Claude Code itself (specs/210-r20b-closure-2-0/evidence/runtimes.md).
This CI smoke test pins what that depends on: an in-repo NetClaw MCP server starts
over stdio and lists its tools, every skill keeps front matter a coding-agent CLI can
load, and the documented example configuration stays valid JSON.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'


def _frames(*messages):
    return ''.join(json.dumps(m) + '\n' for m in messages)


def test_in_repo_mcp_server_answers_over_stdio_without_a_gateway():
    server = ROOT / 'mcp-servers/bgp-intel-mcp/server.py'
    request = _frames(
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
            'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'raw-harness-smoke', 'version': '0'}}},
        {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
    proc = subprocess.Popen([sys.executable, str(server)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, cwd=str(ROOT))
    replies = {}
    try:
        proc.stdin.write(request); proc.stdin.flush()
        for _ in range(50):
            line = proc.stdout.readline()
            if not line: break
            message = json.loads(line)
            if 'id' in message: replies[message['id']] = message
            if 2 in replies: break
    finally:
        proc.kill(); proc.wait(timeout=10)
    assert replies[1]['result']['serverInfo']['name'] == 'bgp-intel-mcp'
    tools = replies[2]['result']['tools']
    assert tools and all(t.get('name') and t.get('inputSchema') for t in tools)


def test_every_skill_has_front_matter_a_cli_can_load():
    bad = []
    for skill in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
        text = (skill / 'SKILL.md').read_text(encoding='utf-8') if (skill / 'SKILL.md').exists() else ''
        head = re.match(r'^---\n(.*?)\n---\n', text, re.S)
        fields = dict(re.findall(r'^(name|description):\s*(.+)$', head.group(1), re.M)) if head else {}
        if fields.get('name', '').strip('"\' ') != skill.name or not fields.get('description'):
            bad.append(skill.name)
    assert not bad, bad


def test_documented_raw_harness_example_is_valid_and_single_user():
    doc = (ROOT / 'docs/RAW-HARNESS.md').read_text(encoding='utf-8')
    block = re.search(r'```json\n(.*?)\n[ ]*```', doc, re.S).group(1)
    config = json.loads(block)
    entry = config['mcpServers']['subnet']
    assert entry['command'] == 'python3' and entry['args'][0].endswith('subnetcalculator_mcp.py')
    assert 'Single-user' in doc and 'no multi-user claim' in doc
