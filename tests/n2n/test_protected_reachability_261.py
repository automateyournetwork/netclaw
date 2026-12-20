"""Spec 261 (issue #481: AC35, AC46, AC47, AC52, AC54): communication analysis inside a v3 analysis. The tool is
opt-in on a hosted device runtime, pinned to the engine's exact bytes, needs its own resource in the signed
analysis (and so in the user's grant), runs with no network access over only this analysis's own finished
device reads, and is budgeted and refused like every other step."""

import asyncio
import hashlib
import shutil
from pathlib import Path

import pytest

from bgp.federation import protected_analysis as pa
from bgp.federation import protected_contract as c
from bgp.federation import protected_docker as docker
from bgp.federation.protected_runtime import RuntimeRefused
from test_protected_analysis_device_251 import runtime_config

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / 'mcp-servers' / 'reachability-mcp' / 'reachability'


def pinned_engine(tmp_path):
    dst = tmp_path / 'engine' / 'reachability'
    dst.parent.mkdir()
    shutil.copytree(ENGINE, dst, ignore=shutil.ignore_patterns('__pycache__'))
    return {'path': str(dst), 'sha256': docker.reachability_engine_digest(dst)}


def reach_config(tmp_path, monkeypatch, **kw):
    config = runtime_config(tmp_path, monkeypatch, mcp=False, **kw)
    config['analysis_reachability'] = pinned_engine(tmp_path)
    return config


def genie(routes, interfaces):
    return ({'vrf': {'default': {'address_family': {'ipv4': {'routes': routes}}}}},
            {'interface': {n: {'ip_address': ip, 'interface_is_ok': 'YES', 'method': 'manual', 'status': 'up', 'protocol': 'up'}
                           for n, ip in interfaces.items()}})


def connected(prefix, iface, code='C'):
    return {'route': prefix, 'active': True, 'source_protocol': 'connected' if code == 'C' else 'local', 'source_protocol_codes': code,
            'next_hop': {'outgoing_interface': {iface: {'outgoing_interface': iface}}}}


def static(prefix, nh):
    return {'route': prefix, 'active': True, 'source_protocol': 'static', 'source_protocol_codes': 'S', 'route_preference': 1, 'metric': 0,
            'next_hop': {'next_hop_list': {1: {'index': 1, 'next_hop': nh}}}}


R1 = genie({'10.1.1.0/24': connected('10.1.1.0/24', 'GigabitEthernet1'), '10.1.1.1/32': connected('10.1.1.1/32', 'GigabitEthernet1', 'L'),
            '10.12.0.0/30': connected('10.12.0.0/30', 'GigabitEthernet2'), '10.12.0.1/32': connected('10.12.0.1/32', 'GigabitEthernet2', 'L'),
            '10.2.0.0/16': static('10.2.0.0/16', '10.12.0.2')},
           {'GigabitEthernet1': '10.1.1.1', 'GigabitEthernet2': '10.12.0.1'})
R2 = genie({'10.2.2.0/24': connected('10.2.2.0/24', 'GigabitEthernet1'), '10.2.2.1/32': connected('10.2.2.1/32', 'GigabitEthernet1', 'L'),
            '10.12.0.0/30': connected('10.12.0.0/30', 'GigabitEthernet2'), '10.12.0.2/32': connected('10.12.0.2/32', 'GigabitEthernet2', 'L'),
            '10.1.0.0/16': static('10.1.0.0/16', '10.12.0.1')},
           {'GigabitEthernet1': '10.2.2.1', 'GigabitEthernet2': '10.12.0.2'})


def reads(*devices):
    out = []
    for name, (routes, brief) in devices:
        for command, output in (('show ip route', routes), ('show ip interface brief', brief)):
            out.append(({'device_name': name, 'command': command, 'timeout': 30, 'retries': 1},
                        {'status': 'completed', 'device': name, 'command': command, 'output': output, 'parsed': True}))
    return out


ASK = {'source': '10.1.1.10', 'destination': '10.2.2.20', 'protocol': 'tcp', 'port': 443}


# ── contract ──

@pytest.mark.parametrize('args', [
    {**ASK, 'port': 0}, {**ASK, 'protocol': 'gre'}, {**ASK, 'destination': 'example.com'}, {**ASK, 'destination': '2001:db8::1'},
    {**ASK, 'destination': ASK['source']}, {k: v for k, v in ASK.items() if k != 'port'}, {**ASK, 'extra': 1},
    {**ASK, 'protocol': 'icmp'}, {**ASK, 'port': True}])
def test_reachability_arguments_are_strict(args):
    with pytest.raises(c.ProtectedError, match='invalid_reachability_request'):
        pa.validate_step_arguments('reachability_analyze', args)


def test_reachability_is_its_own_resource_and_needs_device_reads():
    assert pa.validate_step_arguments('reachability_analyze', ASK) == pa.REACHABILITY
    assert pa.validate_step_arguments('reachability_analyze', {**ASK, 'protocol': 'icmp', 'port': 0}) == pa.REACHABILITY
    good = {'task': 'Can 10.1.1.10 reach 10.2.2.20 on tcp 443?', 'tools': ['pyats_run_show_command', 'reachability_analyze'],
            'resources': ['R1', 'R2', 'reachability'], 'tool_schema_sha256': 'a' * 64, 'endpoint_sha256': 'b' * 64, 'inventory_revision': 'rev1'}
    pa.validate_analysis(good)
    for bad, code in (({'tools': ['reachability_analyze'], 'resources': ['reachability']}, 'invalid_'),
                      ({'resources': ['R1', 'R2']}, 'invalid_resources'),
                      ({'tools': ['pyats_run_show_command'], 'resources': ['R1', 'reachability']}, 'invalid_resources')):
        with pytest.raises(c.ProtectedError, match=code):
            pa.validate_analysis({**good, **bad})
    assert pa.device_resources(good['resources']) == ['R1', 'R2']


# ── runtime binding and pinning ──

def test_binding_offers_reachability_only_when_pinned_and_folds_the_engine(tmp_path, monkeypatch):
    plain = docker.analysis_binding(runtime_config(tmp_path, monkeypatch, mcp=False))
    config = reach_config(tmp_path, monkeypatch)
    bound = docker.analysis_binding(config)
    assert bound['tools'] == ['pyats_run_show_command', 'reachability_analyze']
    assert bound['resources'] == ['CSR1KV_01', 'reachability']
    assert bound['tool_schema_sha256'] != plain['tool_schema_sha256']
    assert {k: bound[k] for k in ('endpoint_sha256', 'inventory_revision')} == {k: plain[k] for k in ('endpoint_sha256', 'inventory_revision')}
    assert docker.reachability_engine_files(config)['engine.py'] == (ENGINE / 'engine.py').read_bytes()


def test_a_changed_engine_byte_is_refused(tmp_path, monkeypatch):
    config = reach_config(tmp_path, monkeypatch)
    engine = Path(config['analysis_reachability']['path']) / 'acl.py'
    engine.write_bytes(engine.read_bytes() + b'\n# changed\n')
    with pytest.raises(RuntimeRefused, match='analysis_reachability_changed'):
        docker.reachability_engine_files(config)
    engine.write_bytes(engine.read_bytes()[:-len(b'\n# changed\n')])
    docker.reachability_engine_files(config)                       # restored: accepted again
    (Path(config['analysis_reachability']['path']) / 'extra.py').write_text('x = 1\n')
    with pytest.raises(RuntimeRefused, match='analysis_reachability_changed'):
        docker.reachability_engine_files(config)                   # an added module is a change too


def test_reachability_runtime_field_is_hosted_device_runtimes_only(tmp_path, monkeypatch):
    config = reach_config(tmp_path, monkeypatch)
    no_adapter = dict(config, pyats={k: v for k, v in config['pyats'].items() if k != 'analysis_adapter_sha256'})
    with pytest.raises(RuntimeRefused, match='runtime_configuration_fields_refused'):
        docker.validate_runtime_fields(no_adapter)
    with pytest.raises(RuntimeRefused, match='analysis_reachability_invalid'):
        docker.analysis_reachability({'analysis_reachability': {'path': 1, 'sha256': 'x'}})


# ── the engine over trusted reads ──

def test_engine_runs_only_on_this_analysis_reads(tmp_path, monkeypatch):
    config = reach_config(tmp_path, monkeypatch)
    root = tmp_path / 'op'
    root.mkdir(mode=0o700)
    out = docker.run_reachability(config, root, ASK, reads(('R1', R1), ('R2', R2)))
    assert out['verdict'] == 'ALLOWED' and [h['device'] for h in out['paths'][0]['hops']] == ['R1', 'R2']
    assert {u['device'] for u in out['evidence_used']} == {'R1', 'R2'}
    assert any('not read in protected analyses' in l for l in out['limitations'])
    # With only the first device read, the path leaves the evidence at R2's address: the agent is told where.
    partial = docker.run_reachability(config, root, ASK, reads(('R1', R1)))
    assert partial['verdict'] == 'INDETERMINATE' and partial['next_hops_outside_evidence'] == ['10.12.0.2']
    # A failed read is not evidence.
    failed = [(a, {'status': 'error', 'device': a['device_name'], 'error': 'timeout'}) for a, _ in reads(('R1', R1))]
    assert docker.run_reachability(config, root, ASK, failed)['verdict'] == 'INDETERMINATE'
    assert len(docker.canonical(out)) <= docker.MAX_REACHABILITY_EVIDENCE


def test_engine_bytes_are_rechecked_on_every_run(tmp_path, monkeypatch):
    config = reach_config(tmp_path, monkeypatch)
    root = tmp_path / 'op'
    root.mkdir(mode=0o700)
    docker.run_reachability(config, root, ASK, reads(('R1', R1)))
    (Path(config['analysis_reachability']['path']) / 'engine.py').write_bytes(b'raise SystemExit\n')
    with pytest.raises(RuntimeRefused, match='analysis_reachability_changed'):
        docker.run_reachability(config, root, ASK, reads(('R1', R1)))


# ── the broker: scope, budget, no bypass ──

class Ledger:
    def __init__(self):
        self.rows = []

    def claim(self, op, tool, args, resource, maximum):
        if len(self.rows) >= maximum:
            raise pa.AnalysisRefused('tool_calls_exceeded')
        self.rows.append([tool, resource, 'claimed'])
        return len(self.rows), 'h'

    def finish(self, op, ordinal, evidence):
        self.rows[ordinal - 1][2] = 'finished'

    def refuse(self, op, ordinal):
        self.rows[ordinal - 1][2] = 'refused'


def broker(tools, resources, max_tool_calls=4):
    payload = {'operation_id': 'op1', 'analysis': {'tools': tools, 'resources': resources}, 'limits': {'max_tool_calls': max_tool_calls}}
    ran = []

    async def gate(step, effect):
        return await effect()

    async def invoke(tool, arguments, ordinal):
        ran.append(tool)
        return {'ok': tool}
    return pa.AnalysisBroker(payload, gate, invoke, Ledger()), ran


def test_the_broker_scopes_and_budgets_reachability_like_any_step():
    b, ran = broker(['pyats_run_show_command'], ['R1'])
    with pytest.raises(RuntimeRefused, match='tool_not_in_analysis'):
        asyncio.run(b.call('reachability_analyze', ASK))
    b, ran = broker(['pyats_run_show_command', 'reachability_analyze'], ['R1', 'reachability'], max_tool_calls=1)
    asyncio.run(b.call('reachability_analyze', ASK))
    with pytest.raises(RuntimeRefused, match='tool_calls_exceeded'):
        asyncio.run(b.call('reachability_analyze', {**ASK, 'port': 22}))
    assert ran == ['reachability_analyze']
    # A device outside the analysis cannot be read to feed the engine.
    b, ran = broker(['pyats_run_show_command', 'reachability_analyze'], ['R1', 'reachability'])
    with pytest.raises(RuntimeRefused, match='resource_not_in_analysis'):
        asyncio.run(b.call('pyats_run_show_command', {'device_name': 'R2', 'command': 'show ip route', 'timeout': 30, 'retries': 1}))
    assert ran == []


def test_a_sub_agent_gets_the_engine_only_when_delegated_its_resource():
    parent = ['delegate_task', 'pyats_run_show_command', 'reachability_analyze']
    assert pa.child_tools(parent, ['R1']) == ['pyats_run_show_command']
    assert pa.child_tools(parent, ['R1', 'reachability']) == ['pyats_run_show_command', 'reachability_analyze']
    base = {'task': 'Check R1.', 'tool_schema_sha256': 'a' * 64, 'endpoint_sha256': 'b' * 64, 'inventory_revision': 'rev1'}
    for resources in (['R1'], ['R1', 'reachability']):
        pa.validate_analysis({**base, 'tools': pa.child_tools(parent, resources), 'resources': resources})
    # The resource cannot be smuggled into a delegation that lacks device reads.
    with pytest.raises(c.ProtectedError):
        pa.validate_analysis({**base, 'tools': pa.child_tools(['delegate_task', 'reachability_analyze'], ['reachability']),
                              'resources': ['reachability']})


def test_prompt_describes_the_tool_only_when_offered():
    base = {'task': 'Can 10.1.1.10 reach 10.2.2.20 on tcp 443?', 'resources': ['R1', 'reachability'],
            'tools': ['pyats_run_show_command', 'reachability_analyze']}
    assert 'reachability_analyze(source, destination, protocol, port)' in docker.analysis_prompt({'analysis': base, 'limits': {'max_tool_calls': 6}})
    plain = dict(base, tools=['pyats_run_show_command'], resources=['R1'])
    assert 'reachability_analyze' not in docker.analysis_prompt({'analysis': plain, 'limits': {'max_tool_calls': 6}})


def test_v1_adapter_is_unchanged():
    # v2.1.57 (e5878d51). Also checks source archives and shallow clones without origin/main.
    pinned = {
        'scripts/lib/protected_pyats.py': 'e786cc5ae0ca7fef186555d2165baeb8388c7921ccbf48ed5cbfbbddc41308ee',
        'scripts/protected-tool-broker.py': '9d74ce65a5e3a27df249ffc2ad0703fb92eb2ee5df355493a9232ffe43159c5d',
    }
    for path, expected in pinned.items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected, path
