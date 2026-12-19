"""Spec 251: contract v3 device reads (pyATS, fixed read-only show commands) and the combined runtime
(device + summary calculator). v1/v2 and the named-device path stay `show version` only."""
import asyncio
import hashlib
from pathlib import Path
import sys

import pytest
import yaml

from bgp.federation import protected_analysis as pa
from bgp.federation import protected_contract as c
from bgp.federation import protected_docker as docker
from bgp.federation import protected_runtime as runtime
from bgp.federation.protected_runtime import RuntimeRefused

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import protected_pyats as v1_adapter  # noqa: E402
import protected_pyats_analysis as v3_adapter  # noqa: E402

READ = {'device_name': 'CSR1KV_01', 'command': 'show ip route', 'timeout': 60, 'retries': 1}


def test_v3_command_set_is_fixed_and_identical_in_both_places():
    assert v3_adapter.V3_SHOW_COMMANDS == pa.V3_SHOW_COMMANDS
    assert list(pa.V3_SHOW_COMMANDS) == sorted(pa.V3_SHOW_COMMANDS) and 'show version' in pa.V3_SHOW_COMMANDS
    for command in pa.V3_SHOW_COMMANDS:
        assert command.startswith('show ') and '|' not in command and 'config' not in command and 'tech' not in command


@pytest.mark.parametrize('change,code', [
    ({'command': 'show running-config'}, 'command_not_allowed'),
    ({'command': 'show startup-config'}, 'command_not_allowed'),
    ({'command': 'show ip route | include 10.'}, 'command_not_allowed'),
    ({'command': 'show ip route vrf X'}, 'command_not_allowed'),
    ({'command': 'SHOW IP ROUTE'}, 'command_not_allowed'),
    ({'command': 'configure terminal'}, 'command_not_allowed'),
    ({'retries': 2}, 'unsupported_tool_policy'),
    ({'timeout': 121}, 'unsupported_tool_policy'),
    ({'timeout': True}, 'unsupported_tool_policy'),
    ({'device_name': 'bad\nname'}, 'unsupported_tool_policy'),
    ({'extra': 1}, 'unsupported_tool_policy'),
])
def test_v3_device_policy_refuses_anything_outside_the_fixed_reads(change, code):
    with pytest.raises(c.ProtectedError, match=code):
        pa.validate_step_arguments('pyats_run_show_command', {**READ, **change})


def test_v3_device_policy_accepts_each_fixed_read_and_names_the_device():
    for command in pa.V3_SHOW_COMMANDS:
        assert pa.validate_step_arguments('pyats_run_show_command', {**READ, 'command': command}) == 'CSR1KV_01'
    # v1/v2 are unchanged: only `show version`.
    with pytest.raises(c.ProtectedError):
        c.validate_tool_arguments('pyats_run_show_command', READ)
    # The summary flag never applies to the device read; the calculator keeps its own policy.
    assert pa.validate_step_arguments('pyats_run_show_command', READ, summary=True) == 'CSR1KV_01'
    assert pa.validate_step_arguments('subnet_calculator', {'cidr': '10.0.0.0/24'}, summary=True) == pa.CALCULATOR


def test_v3_adapter_widens_only_the_command_and_restores_the_v1_policy():
    with pytest.raises(v1_adapter.ProtectedPyatsRefused, match='unqualified_read'):
        v1_adapter.validate_arguments(READ)                   # the pinned v1 adapter is unchanged
    v3_adapter.validate_arguments(READ)
    for bad in ({**READ, 'command': 'show running-config'}, {**READ, 'retries': 0}, {**READ, 'timeout': 0}):
        with pytest.raises(v1_adapter.ProtectedPyatsRefused):
            v3_adapter.validate_arguments(bad)

    class Cached:   # stops base.execute_once right after its own argument check
        _CONN_CACHE_TTL = 1
    original = v1_adapter.validate_arguments
    with pytest.raises(v1_adapter.ProtectedPyatsRefused, match='connection_cache_forbidden'):
        v3_adapter.execute_once(Cached(), READ, logfile='/dev/null')
    assert v1_adapter.validate_arguments is original
    with pytest.raises(v1_adapter.ProtectedPyatsRefused, match='unqualified_read'):
        v1_adapter.execute_once(Cached(), READ, logfile='/dev/null')


def test_v3_broker_differs_from_the_v1_broker_only_in_its_policy():
    v1 = (ROOT / 'scripts/protected-tool-broker.py').read_text().splitlines()
    v3 = (ROOT / 'scripts/protected-analysis-tool-broker.py').read_text().splitlines()
    changed = {line for line in set(v3) ^ set(v1)}
    assert all('protected_pyats' in line or 'show' in line or 'MCPServer(' in line or 'Spec 251' in line
               or 'one-operation MCP child' in line for line in changed), changed


def write_testbed(tmp_path, devices):
    path = tmp_path / 'testbed.yaml'
    path.write_text(yaml.safe_dump({'devices': devices}))
    path.chmod(0o600)
    return path


def runtime_config(tmp_path, monkeypatch, *, devices=None, mcp=True):
    tb = write_testbed(tmp_path, devices or {'CSR1KV_01': {'os': 'iosxe'}})
    pyats = {'testbed': str(tb), 'testbed_sha256': hashlib.sha256(tb.read_bytes()).hexdigest(),
             'endpoint_sha256': 'e' * 64,
             'analysis_adapter_sha256': {'protected-analysis-tool-broker.py': '1' * 64, 'lib/protected_pyats_analysis.py': '2' * 64}}
    config = {'hosted': {}, 'pyats': pyats, 'model_profile': {'m': 1}}
    if mcp:
        config['mcp'] = {'kind': 'subnet_summary', 'tool': 'subnet_calculator', 'endpoint_sha256': 'd' * 64,
                         'input_schema_sha256': '9' * 64}
    monkeypatch.setattr(docker, 'tool_contract_digest', lambda p: 'f' * 64)
    monkeypatch.setattr(docker, 'mcp_contract_digest', lambda m: 'c' * 64)
    return config


def test_device_and_combined_bindings(tmp_path, monkeypatch):
    device_only = docker.analysis_binding(runtime_config(tmp_path, monkeypatch, mcp=False))
    assert device_only['tools'] == ['pyats_run_show_command'] and device_only['resources'] == ['CSR1KV_01']
    assert device_only['endpoint_sha256'] == 'e' * 64
    combined = docker.analysis_binding(runtime_config(tmp_path, monkeypatch))
    assert combined['tools'] == ['pyats_run_show_command', 'subnet_calculator']
    assert combined['resources'] == ['CSR1KV_01', pa.CALCULATOR]
    assert len({combined[k] for k in ('tool_schema_sha256', 'endpoint_sha256', 'inventory_revision')}) == 3
    # The command set is part of what the signed analysis names.
    monkeypatch.setattr(pa, 'V3_SHOW_COMMANDS', pa.V3_SHOW_COMMANDS + ('show clock',))
    assert docker.analysis_binding(runtime_config(tmp_path, monkeypatch, mcp=False))['inventory_revision'] != device_only['inventory_revision']


def test_device_binding_needs_the_v3_adapters_and_one_reviewed_device(tmp_path, monkeypatch):
    config = runtime_config(tmp_path, monkeypatch, mcp=False)
    del config['pyats']['analysis_adapter_sha256']
    assert docker.analysis_binding(config) is None            # a v1 pyATS member offers no analysis
    for devices in ({'A': {'os': 'iosxe'}, 'B': {'os': 'iosxe'}}, {'A': {'os': 'nxos'}}):
        with pytest.raises(RuntimeRefused, match='analysis_single_device_testbed_required'):
            docker.analysis_binding(runtime_config(tmp_path, monkeypatch, devices=devices, mcp=False))
    config = runtime_config(tmp_path, monkeypatch, mcp=False)
    Path(config['pyats']['testbed']).write_text(yaml.safe_dump({'devices': {'CSR1KV_02': {'os': 'iosxe'}}}))
    with pytest.raises(RuntimeRefused, match='inventory_or_host_key_changed'):
        docker.analysis_binding(config)
    with pytest.raises(RuntimeRefused, match='analysis_adapter_required'):
        docker.analysis_tool_contract_digest({'analysis_adapter_sha256': {'protected-tool-broker.py': '1' * 64}})


def test_combined_runtime_is_v3_only(tmp_path, monkeypatch):
    config = runtime_config(tmp_path, monkeypatch)
    with pytest.raises(RuntimeRefused, match='analysis_only_runtime'):
        docker.validate_catalog_bindings(config, {'tool_call': {}, 'model_profile': {}})


def test_v3_prompt_names_the_fixed_commands_only_for_device_analyses():
    base = {'task': 'Check the routes on CSR1KV_01.', 'resources': ['CSR1KV_01'], 'tools': ['pyats_run_show_command']}
    prompt = docker.analysis_prompt({'analysis': base, 'limits': {'max_tool_calls': 4}})
    assert all(command in prompt for command in pa.V3_SHOW_COMMANDS) and 'retries 1' in prompt
    calculator = docker.analysis_prompt({'analysis': {**base, 'tools': ['subnet_calculator'], 'resources': ['calculator']},
                                         'limits': {'max_tool_calls': 4}})
    assert 'show ip route' not in calculator


def test_invoke_pyats_analysis_mode_needs_its_own_pinned_adapters(tmp_path):
    config = {'upstream': str(tmp_path / 'pyats_mcp_server.py'), 'source_sha256': {}, 'testbed': str(tmp_path / 't')}
    with pytest.raises(RuntimeRefused):
        asyncio.run(runtime.invoke_pyats(config, READ, tmp_path / 'op', analysis=True))
    # The order of checks puts the adapter closure after the source and testbed pins, so check the
    # analysis branch directly: HA and the named-device gate are never combined with it.
    source = Path(runtime.__file__).read_text()
    assert "if ha_required or named_command is not None:" in source and '"analysis_adapter_required"' in source


def test_v3_native_policy_accepts_exactly_the_two_qualified_unicon_manifests(monkeypatch):
    assert v1_adapter.UNICON_SOURCE_SHA256 in v3_adapter.UNICON_MANIFESTS and len(v3_adapter.UNICON_MANIFESTS) == 2
    seen = []

    def fake(document, device_name):
        seen.append(v1_adapter.UNICON_SOURCE_SHA256)
        if v1_adapter.UNICON_SOURCE_SHA256 != 'adc8ac4e010199f5ce4e2004c93728b9bf05e84d6bd402a7156a4c650654e830':
            raise v1_adapter.ProtectedPyatsRefused('native_dependency_source_changed')
    original = v1_adapter.UNICON_SOURCE_SHA256
    monkeypatch.setattr(v1_adapter, 'validate_native_policy', fake)
    v3_adapter.validate_native_policy({}, 'd')
    assert v1_adapter.UNICON_SOURCE_SHA256 == original and len(seen) <= 2

    def other(document, device_name):
        raise v1_adapter.ProtectedPyatsRefused('native_dependency_source_changed')
    monkeypatch.setattr(v1_adapter, 'validate_native_policy', other)
    with pytest.raises(v1_adapter.ProtectedPyatsRefused, match='native_dependency_source_changed'):
        v3_adapter.validate_native_policy({}, 'd')

    def plugin(document, device_name):
        raise v1_adapter.ProtectedPyatsRefused('unqualified_connection_plugin')
    monkeypatch.setattr(v1_adapter, 'validate_native_policy', plugin)
    with pytest.raises(v1_adapter.ProtectedPyatsRefused, match='unqualified_connection_plugin'):
        v3_adapter.validate_native_policy({}, 'd')
    assert v1_adapter.UNICON_SOURCE_SHA256 == original
