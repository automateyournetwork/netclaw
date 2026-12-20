"""Issue #481. Platform evidence is explicit and tenant scoped for every collection mode."""
import copy
import json
from types import SimpleNamespace

import pytest

from test_reachability_core import NOW, req, workshop
from reachability import collect, engine, iosxe, reference, render
from reachability.model import Budget, Clarification, Verdict
from reachability.targeted import Inventory, analyze_targeted

FLOW = req(source='10.0.12.85', destination='10.0.13.212', port=22)


@pytest.mark.parametrize('value,expected', [
    ('Cisco IOS XE Software, Version 17.9', 'iosxe'), ('Cisco IOS Software, Version 15.1', 'ios'),
    ('Cisco Nexus Operating System (NX-OS) Software', 'nxos'), ('Cisco IOS XR Software', 'iosxr'),
    ('JUNOS 22', 'junos'), ('Version 11.2, uptime is five hours', None), ('', None),
    ({'version': {'os': 'IOS-XE'}}, 'iosxe'), ({'version': {'os': 'nx-os'}}, 'nxos'),
    ({'version': {'platform': 'XE-generic'}}, None), ({}, None)])
def test_os_identity_requires_a_positive_marker(value, expected):
    ver = iosxe.version_from_genie(value) if isinstance(value, dict) else iosxe.parse_version(value)
    assert ver['platform'] == expected


@pytest.mark.parametrize('declared,version,reason', [
    ('junos', 'Cisco IOS Software', 'unsupported_platform'), ('iosxe', 'Junos 20', 'conflicting_platform'),
    ('iosxe', {'version': {'os': 'iosxr'}}, 'conflicting_platform'), ('bigip', '', 'wrong_section'),
    ('unknown', '', 'unsupported_platform'), (None, 'Version 10.2', 'missing_platform'),
    (None, {'version': {}}, 'missing_platform'), ('iosxe', ['invalid'], 'invalid_evidence')])
def test_unsupported_row_never_reaches_an_ios_parser_or_generates_a_remedy(monkeypatch, declared, version, reason):
    row = {'outputs': {'show version': version, 'show ip route': 'unsupported-content'}}
    if declared is not None:
        row['platform'] = declared
    monkeypatch.setattr(iosxe, 'parse_routes', lambda *_: pytest.fail('misclassified platform'))
    result = engine.analyze(FLOW, {'devices': {'edge': row}}, now_ms=NOW)
    assert result.verdict == Verdict.INDETERMINATE
    assert result.platform_gaps[0]['reason'] == reason
    assert 'edge' in result.explanation and 'edge' in result.limitations[0]
    assert not result.evidence and not result.remediation and not result.root_causes and not result.paths
    assert 'unsupported-content' not in json.dumps(result.as_dict())


def test_specific_marker_identifies_legacy_untagged_ios_and_conflict_stays_conditional():
    snap = workshop()
    row = next(iter(snap['devices'].values()))
    row.pop('platform')
    assert engine.analyze(FLOW, snap, now_ms=NOW).verdict is Verdict.ALLOWED
    snap['devices']['outside'] = {'platform': 'junos', 'outputs': {}}
    before = copy.deepcopy(snap)
    r = engine.analyze(FLOW, snap, now_ms=NOW)
    assert snap == before and r.verdict is Verdict.CONDITIONAL
    assert r.explanation.startswith('Verdict CONDITIONAL') and 'outside' in r.explanation
    assert r.paths and all(e.device != 'outside' for e in r.evidence)
    report = r.as_dict()
    assert report['platform_gaps'] == [{'device': 'outside', 'platform': 'junos',
                                         'source': 'devices', 'reason': 'unsupported_platform'}]
    assert 'Platform evidence gaps' in render.mermaid(report)
    assert 'Platform evidence gaps' in render.svg(report)
    assert 'unsupported platform' in render.html(report)
    blocked = engine.analyze(req(source='10.0.12.85', destination='10.0.13.212'), snap, now_ms=NOW)
    assert blocked.verdict is Verdict.BLOCKED and blocked.root_causes and blocked.platform_gaps


def test_direct_testbed_unknown_os_has_no_login_or_query(tmp_path, monkeypatch):
    import analyze
    testbed = tmp_path / 'devices.yaml'
    testbed.write_text('devices:\n  other:\n    os: junos\n  missing: {}\n  private:\n    os: eos\n    tenant: red\n')
    monkeypatch.setattr(collect, 'ssh_runner', lambda *a, **kw: pytest.fail('a device was contacted'))
    b = Budget()
    snap = analyze.live_snapshot(SimpleNamespace(testbed=testbed, tenant='blue', cache=None, bigip=None), b)
    r = engine.analyze(req(source='192.0.2.2', destination='192.0.2.8', tenant='blue'), snap, now_ms=NOW)
    assert len(r.platform_gaps) == 2 and all(g['source'] == 'testbed' for g in r.platform_gaps)
    assert b.device_queries == b.commands == 0 and 'private' not in r.explanation


def test_targeted_unsupported_and_mislabeled_devices_are_reported_before_ssh(tmp_path):
    import analyze
    path = tmp_path / 'devices.yaml'
    path.write_text('devices:\n  edge:\n    os: junos\n')
    args = SimpleNamespace(tenant='blue', testbed=path)
    fetch = analyze.targeted_fetch(args, Budget())
    flow = req(source='10.0.12.85', destination='10.0.13.212', tenant='blue')
    for platform, reason in (('iosxe', 'conflicting_platform'), ('junos', 'unsupported_target'), (None, 'missing_platform')):
        entries = {'edge': {'platform': platform, 'addresses': ['10.0.12.1/24'], 'tenant': 'blue'},
                   'unrelated': {'platform': 'eos', 'addresses': ['10.0.12.1/24'], 'tenant': 'other'}}
        result, trace = analyze_targeted(flow, Inventory(entries), fetch, budget=Budget())
        assert not trace['queried'] and trace['inventory_size'] == 1
        assert result.platform_gaps[0]['reason'] == reason
        assert 'unrelated' not in json.dumps(result.as_dict())
        with pytest.raises(Clarification):
            analyze_targeted(FLOW, Inventory(entries), fetch, budget=Budget())


def test_controller_metadata_and_supplied_references_never_cross_tenants():
    snap = workshop()
    for value in snap['devices'].values():
        value['tenant'] = 'blue'
    for kind in ('aci', 'ise', 'fmc'):
        snap[kind] = {'tenant': 'red', 'name': 'unrelated-private'}
    snap['devices']['unrelated-private'] = {'tenant': 'red', 'platform': 'eos'}
    with pytest.raises(Clarification):
        engine.analyze(FLOW, snap, now_ms=NOW)
    blue = req(source='10.0.12.85', destination='10.0.13.212', tenant='blue')
    red = {'source': '10.0.12.85', 'destination': '10.0.13.212', 'port': 22, 'tenant': 'red'}
    result = reference.compare(blue, snap, reference=red, now_ms=NOW)
    assert not result.references and any('tenant' in s for s in result.limitations)
    assert 'unrelated-private' not in json.dumps(result.as_dict()) and not result.platform_gaps


def test_untrusted_platform_strings_are_not_copied_to_explanations():
    snap = {'devices': {'untrusted|device': {'platform': 'untrusted|version'}}}
    report = engine.analyze(FLOW, snap, now_ms=NOW).as_dict()
    assert report['platform_gaps'][0]['platform'] == report['platform_gaps'][0]['device'] == 'unknown'
    assert 'untrusted|' not in json.dumps(report)


def test_all_unknown_devices_have_rows_but_prose_is_bounded():
    snap = {'devices': {f'device-{i}': {'platform': 'unknown'} for i in range(50)}}
    result = engine.analyze(FLOW, snap, now_ms=NOW)
    assert len(result.platform_gaps) == 50 and '38 more platform gaps' in result.explanation
    assert not result.paths and not result.evidence
