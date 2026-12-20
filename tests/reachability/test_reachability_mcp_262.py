"""Spec 262 (issue #481, AC35): the reachability MCP server. Sources come only from the operator's environment;
the agent passes only the question. Read-only; typed outcomes; no credential ever returned."""
import asyncio
import json
from pathlib import Path
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
import server  # noqa: E402

FIX = json.loads((Path(__file__).parent / 'fixtures' / 'workshop_snapshot.json').read_text())
ENV = ('REACHABILITY_SNAPSHOT', 'REACHABILITY_TESTBED', 'REACHABILITY_BIGIP', 'REACHABILITY_F5_USER', 'REACHABILITY_F5_PASSWORD',
       'REACHABILITY_INVENTORY', 'REACHABILITY_CACHE', 'REACHABILITY_INSECURE', 'F5_USER', 'F5_PASS')


@pytest.fixture
def clean(monkeypatch):
    for key in ENV:
        monkeypatch.delenv(key, raising=False)
    return monkeypatch


@pytest.fixture
def snapshot(clean, tmp_path):
    snap = json.loads(json.dumps(FIX))
    now = int(time.time() * 1000)
    for device in list(snap['devices'].values()) + list(snap['bigip'].values()):
        device['collected_ms'] = now
    path = tmp_path / 'snapshot.json'
    path.write_text(json.dumps(snap))
    clean.setenv('REACHABILITY_SNAPSHOT', str(path))
    return path


def test_nothing_configured_is_reported_not_guessed(clean):
    out = server.analyze_flow(request='can 10.0.12.85 reach 10.0.13.212 on tcp 443')
    assert out['outcome'] == 'not_configured' and out['sources']['snapshot'] is False


def test_bigip_hosts_without_credentials_are_refused(clean):
    clean.setenv('REACHABILITY_BIGIP', 'bigip.example.net:443')
    assert server.analyze_flow(source='10.0.12.85', destination='10.0.13.212', protocol='tcp', port=443)['outcome'] == 'not_configured'


def test_plain_language_and_structured_requests_answer_from_the_snapshot(snapshot):
    for out in (server.analyze_flow(request='can 10.0.12.85 reach 10.0.13.212 on tcp 443'),
                server.analyze_flow(source='10.0.12.85', destination='10.0.13.212', protocol='tcp', port=443)):
        assert out['outcome'] == 'result'
        assert out['result']['verdict'] == 'BLOCKED' and 'lockdown' in out['explanation'].lower()
        json.dumps(out)                                        # MCP-serializable


def test_missing_port_is_a_question_not_every_port(snapshot):
    out = server.analyze_flow(source='10.0.12.85', destination='10.0.13.212', protocol='tcp')
    assert out['outcome'] == 'clarification' and 'port' in json.dumps(out).lower()


@pytest.mark.parametrize('kwargs', [
    {}, {'request': 'x', 'source': '10.0.0.1'}, {'source': '10.0.0.1', 'destination': '10.0.0.2', 'protocol': 'gre'},
    {'request': 'can 10.0.12.85 reach 10.0.13.212 on tcp 443', 'max_devices': 0},
    {'request': 'can 10.0.12.85 reach 10.0.13.212 on tcp 443', 'max_commands': 10_000},
    {'request': 'can 10.0.12.85 reach 10.0.13.212 on tcp 443', 'reference': {'port': 22}}])
def test_invalid_requests_are_typed(snapshot, kwargs):
    assert server.analyze_flow(**kwargs)['outcome'] == 'invalid_request'


def test_compare_finds_a_working_reference(snapshot):
    out = server.analyze_flow(request='can 10.0.12.85 reach 10.0.13.212 on tcp 443', compare=True)
    assert out['outcome'] == 'result' and out['result']['references'] and out['result']['reference_budget']


def test_sources_never_reveal_values(clean, tmp_path):
    clean.setenv('REACHABILITY_TESTBED', str(tmp_path / 'secret-testbed.yaml'))
    clean.setenv('REACHABILITY_BIGIP', 'a.example:443,b.example:443')
    clean.setenv('REACHABILITY_F5_USER', 'auditor')
    clean.setenv('REACHABILITY_F5_PASSWORD', 'not-a-real-password')
    text = json.dumps(server.sources())
    assert 'auditor' not in text and 'not-a-real-password' not in text and 'secret-testbed' not in text
    assert server.sources()['bigip_hosts'] == 2 and server.sources()['bigip_credentials'] is True


def test_a_collection_failure_returns_the_error_type_only(clean, tmp_path):
    clean.setenv('REACHABILITY_TESTBED', str(tmp_path / 'missing.yaml'))
    out = server.analyze_flow(request='can 10.0.12.85 reach 10.0.13.212 on tcp 443')
    assert out == {'outcome': 'collection_failed', 'error_type': 'FileNotFoundError'}


def test_the_server_registers_exactly_the_contracted_tools():
    pytest.importorskip('fastmcp')
    contract = json.loads((ROOT / 'config/installer-access.json').read_text())['components']['reachability']
    tools = asyncio.run(server.build().list_tools())
    assert sorted(t.name for t in tools) == sorted(contract['expected_tools'])
    registered = json.loads((ROOT / 'config/openclaw.json').read_text())['mcpServers']['reachability-mcp']
    assert sorted(registered['env']) == sorted(contract['environment_keys'])


def test_bigips_are_named_without_their_address():
    assert server._named_bigips('10.9.9.9:8443, edge=10.9.9.10') == ['BIGIP_1=10.9.9.9:8443', 'edge=10.9.9.10']


def test_live_snapshot_uses_the_given_name_not_the_host(monkeypatch):
    import analyze
    from types import SimpleNamespace
    seen = []
    monkeypatch.setenv('F5_USER', 'u')
    monkeypatch.setenv('F5_PASS', 'p')
    monkeypatch.setattr(analyze.collect, 'rest_getter', lambda host, *a, **k: host)
    monkeypatch.setattr(analyze.collect, 'with_retries', lambda fn, budget: fn)     # spec 268 wrapper, not under test here
    monkeypatch.setattr(analyze.collect, 'collect_bigip', lambda name, get, **k: seen.append((name, get)) or {})
    monkeypatch.setattr(analyze.collect, 'snapshot', lambda iosxe, bigip: bigip)
    out = analyze.live_snapshot(SimpleNamespace(testbed=None, bigip=['BIGIP_1=10.9.9.9:8443'], insecure=True, cache=None, tenant=None), None)
    assert seen == [('BIGIP_1', '10.9.9.9:8443')] and '10.9.9.9' not in out[0][0]


def test_pinned_host_keys_reject_unknown_devices(tmp_path, monkeypatch):
    paramiko = pytest.importorskip('paramiko')
    from reachability import collect
    policies, loaded = [], []

    class Client:
        def set_missing_host_key_policy(self, policy): policies.append(type(policy).__name__)
        def load_host_keys(self, path): loaded.append(path)
        def connect(self, *a, **k): raise paramiko.SSHException('stop')
        def close(self): pass
    monkeypatch.setattr(paramiko, 'SSHClient', Client)
    known = tmp_path / 'known_hosts'
    known.write_text('')
    with pytest.raises(collect.CollectionRefused, match='ssh_known_hosts_required'):
        collect.ssh_runner('192.0.2.1', 'u', 'p')
    assert policies == []
    for kh, lab in ((str(known), False), (None, True)):
        with pytest.raises(paramiko.SSHException):
            collect.ssh_runner('192.0.2.1', 'u', 'p', known_hosts=kh, lab_allow_unknown=lab)('show version')
    assert policies == ['RejectPolicy', 'AutoAddPolicy'] and loaded == [str(known)]
