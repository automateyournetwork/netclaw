"""Spec 267 (issue #481, AC30): Cisco ISE identity and authorization evidence. Sessions come from the MnT API and
downloadable ACL contents from ERS, GET only. An unreadable downloadable ACL is named and left undecided; it is never
assumed to permit."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import collect, ise  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_core import NOW, req, two_routers  # noqa: E402

BACK = 'S        10.1.1.0/24 [1/0] via 10.12.0.1\n'
FWD = 'S        10.2.2.0/24 [1/0] via 10.12.0.2\n'
VERSION = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><product name="Cisco Identity Services Engine">'
           '<version>3.2.0.542</version><type_of_node>2</type_of_node></product>')
NONE = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><mnt-rest-result><http-code>500</http-code><cpm-code>34110</cpm-code>'
        '<description>Server has encountered error while processing the REST request</description><module-name>MnT</module-name>'
        '<internal-error-info>Error in generating XML output. Error message = Session data is not available for {ip}.</internal-error-info>'
        '</mnt-rest-result>')


def session(ip, user='alice', dacl='EMPLOYEE', sgt='Employees', failed='false'):
    other = f':!:cisco-av-pair=ACS:CiscoSecure-Defined-ACL=#ACSACL#-IP-{dacl}-5f3a1b2c:!:' if dacl else ':!:'
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><sessionParameters><passed>true</passed><failed>{failed}</failed>'
            f'<user_name>{user}</user_name><nas_ip_address>10.1.1.2</nas_ip_address><calling_station_id>00:11:22:33:44:55</calling_station_id>'
            f'<nas_port_id>GigabitEthernet1/0/7</nas_port_id><framed_ip_address>{ip}</framed_ip_address>'
            f'<network_device_name>ACCESS-SW1</network_device_name><selected_azn_profiles>Employee,PermitAccess</selected_azn_profiles>'
            + (f'<cts_security_group>{sgt}</cts_security_group>' if sgt else '')
            + f'<posture_status>Compliant</posture_status><endpoint_policy>Windows10-Workstation</endpoint_policy>'
            f'<authentication_method>dot1x</authentication_method><other_attr_string>{other}</other_attr_string></sessionParameters>')


def dacl_body(lines, name='EMPLOYEE', kind='IPV4'):
    return {'DownloadableAcl': {'id': 'a1b2c3d4-0000', 'name': name, 'dacl': '\n'.join(lines), 'daclType': kind}}


def with_ise(src_session=None, dacls=None, dst_session=None, dst='10.2.2.10'):
    snap = two_routers(FWD, BACK)
    snap['ise'] = {'name': 'ISE', 'source': 'ise-mnt', 'collected_ms': NOW, 'version_raw': VERSION,
                   'sessions_raw': {'10.1.1.10': {'status': 200 if src_session else 500, 'body': src_session or NONE.format(ip='10.1.1.10')},
                                    dst: {'status': 200 if dst_session else 500, 'body': dst_session or NONE.format(ip=dst)}},
                   'dacls_raw': dacls or {}}
    return snap


def test_parsers_read_sessions_no_session_and_downloadable_acls():
    s = ise.parse_session(session('10.1.1.10'))
    assert (s['user_name'], s['nas_port_id'], s['cts_security_group'], s['dacl']) == ('alice', 'GigabitEthernet1/0/7', 'Employees', 'EMPLOYEE')
    assert s['profiles'] == ['Employee', 'PermitAccess'] and s['passed'] is True and s['failed'] is False
    assert ise.parse_session(NONE.format(ip='10.9.9.9')) is None
    with pytest.raises(ise.IseError):
        ise.parse_session('<mnt-rest-result><internal-error-info>Unauthorized</internal-error-info></mnt-rest-result>')
    with pytest.raises(ise.IseError):
        ise.parse_session('not xml')
    assert ise.parse_version(VERSION) == '3.2.0.542'
    d = ise.parse_dacl(dacl_body(['permit tcp any any eq 443', 'deny ip any any']))
    assert [e['action'] for e in d['entries']] == ['permit', 'deny'] and d['type'] == 'IPV4'
    assert ise.dacl_name('cisco-av-pair=ACS:CiscoSecure-Defined-ACL=xACSACLx-IP-GUEST_ONLY-61a2b3c4') == 'GUEST_ONLY'


def test_only_read_only_ise_paths_are_allowed():
    assert ise.allowed('/admin/API/mnt/Version') and ise.allowed('/admin/API/mnt/Session/EndPointIPAddress/10.1.1.10')
    assert ise.allowed('/ers/config/downloadableacl?filter=name.EQ.EMPLOYEE') and ise.allowed('/ers/config/downloadableacl/a1b2c3d4-0000')
    for bad in ('/admin/API/mnt/CoA/Reauth/x/y/1', '/admin/API/mnt/Session/EndPointIPAddress/10.1.1.10/../../CoA',
                '/ers/config/downloadableacl?filter=name.EQ.x;rm', '/ers/config/internaluser', '/admin/API/mnt/Session/Disconnect/x'):
        assert not ise.allowed(bad)


def test_a_session_is_identity_evidence_and_a_permitting_dacl_is_evaluated():
    snap = with_ise(session('10.1.1.10'), {'EMPLOYEE': {'status': 200, 'body': dacl_body(['permit tcp any any eq 443', 'deny ip any any'])}})
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    src = next(x for x in r.identity if x['role'] == 'source')
    assert src['session']['user'] == 'alice' and src['session']['access_port'] == 'GigabitEthernet1/0/7'
    assert src['dacl']['lines'] == ['permit tcp any any eq 443', 'deny ip any any']
    chk = r.paths[0].policy[0]
    assert (chk['source'], chk['device'], chk['decision'], chk['entry']['text']) == ('ise', 'ACCESS-SW1', 'permit', 'permit tcp any any eq 443')
    assert {'ise-mnt', 'ise-ers'} <= {e.source for e in r.evidence}
    assert 'identity (source 10.1.1.10): user alice on ACCESS-SW1 GigabitEthernet1/0/7' in r.explanation
    assert any('TrustSec security group Employees' in l and 'not evaluated' in l for l in r.limitations)
    dst = next(x for x in r.identity if x['role'] == 'destination')
    assert dst['session'] is None and 'no active session' in dst['statement']


def test_a_denying_dacl_blocks_at_the_access_device_not_the_router():
    snap = with_ise(session('10.1.1.10'), {'EMPLOYEE': {'status': 200, 'body': dacl_body(['permit tcp any any eq 80', 'deny ip any any'])}})
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    cause, = r.root_causes
    assert cause['device'] == 'ACCESS-SW1' and cause['identity']['user'] == 'alice'
    assert 'ISE downloadable ACL EMPLOYEE' in cause['statement'] and 'deny ip any any' in cause['statement']
    assert any(e.startswith('ev') for e in cause['evidence'])
    assert not [x for x in r.remediation if x.get('category') == 'routing']        # not a routing problem
    assert any('ISE downloadable ACL EMPLOYEE' in x.get('action', '') for x in r.remediation)


def test_an_unreadable_dacl_is_undecided_never_assumed_to_permit():
    snap = with_ise(session('10.1.1.10'), {'EMPLOYEE': {'status': 302}})
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL'
    chk = r.paths[0].policy[0]
    assert chk['decision'] == 'unknown' and 'HTTP 302' in chk['note']
    assert any('ISE downloadable ACL EMPLOYEE' in h['statement'] for h in r.hypotheses)
    assert next(x for x in r.identity if x['role'] == 'source')['dacl']['unreadable'] == 'the ERS API answered HTTP 302'


def test_the_destination_dacl_filters_the_reply():
    snap = with_ise(None, {'SERVERS': {'status': 200, 'body': dacl_body(['deny tcp any any established', 'permit ip any any'], 'SERVERS')}},
                    dst_session=session('10.2.2.10', user='host/srv1', dacl='SERVERS', sgt=None))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    ret = [p for p in r.paths if p.direction == 'return'][0]
    assert ret.status.value == 'BLOCKED' and ret.policy[0]['source'] == 'ise'
    assert any(c['statement'].startswith('return path:') and c['device'] == 'ACCESS-SW1' for c in r.root_causes)


def test_no_session_failed_auth_and_ipv4_dacl_with_ipv6_are_reported_plainly():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), with_ise(), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED' and all(x['session'] is None for x in r.identity)
    assert not [p for p in r.paths[0].policy if p.get('source') == 'ise']
    failed = with_ise(session('10.1.1.10', dacl=None, failed='true'))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), failed, now_ms=NOW)
    assert any('failed authentication' in c['statement'] for c in r.contributing)
    broken = with_ise()
    broken['ise']['sessions_raw']['10.1.1.10'] = {'status': 401, 'body': '<html>login</html>'}
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), broken, now_ms=NOW)
    assert any('could not be read' in l and 'unknown, not absent' in l for l in r.limitations)


def test_collector_asks_only_for_the_endpoints_and_follows_the_dacl_through_ers():
    calls = []
    answers = {ise.MNT_VERSION: (200, VERSION),
               ise.MNT_SESSION + '10.1.1.10': (200, session('10.1.1.10')),
               ise.MNT_SESSION + '10.2.2.10': (500, NONE.format(ip='10.2.2.10')),
               ise.ERS_DACL + '?filter=name.EQ.EMPLOYEE': (200, json.dumps({'SearchResult': {'resources': [{'id': 'a1b2c3d4-0000'}]}})),
               ise.ERS_DACL + '/a1b2c3d4-0000': (200, json.dumps(dacl_body(['permit ip any any'])))}

    def get(path, accept='application/xml'):
        assert ise.allowed(path)
        calls.append(path)
        return answers[path]
    b = Budget(max_device_queries=5, max_commands=20)
    data = collect.collect_ise('ISE', get, ['10.1.1.10', '10.2.2.10'], budget=b, now_ms=NOW)
    assert calls == [ise.MNT_VERSION, ise.MNT_SESSION + '10.1.1.10', ise.ERS_DACL + '?filter=name.EQ.EMPLOYEE',
                     ise.ERS_DACL + '/a1b2c3d4-0000', ise.MNT_SESSION + '10.2.2.10']
    assert data['dacls_raw']['EMPLOYEE']['body']['DownloadableAcl']['dacl'] == 'permit ip any any'
    assert b.as_dict()['commands'] == 5
    snap = collect.snapshot((), (), dict(data, name='ISE'))
    assert set(snap['ise']['sessions_raw']) == {'10.1.1.10', '10.2.2.10'}


def test_the_collector_refuses_paths_outside_the_allowlist():
    get = collect.ise_getter('127.0.0.1:9', 'u', 'p')
    with pytest.raises(collect.CollectionRefused):
        get('/admin/API/mnt/CoA/Reauth/a/b/1')


def test_the_server_reports_ise_configuration_without_credentials(monkeypatch):
    sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
    server = pytest.importorskip('server')
    monkeypatch.setenv('REACHABILITY_ISE', 'ise.example:443')
    monkeypatch.delenv('REACHABILITY_ISE_USER', raising=False)
    monkeypatch.delenv('REACHABILITY_ISE_PASSWORD', raising=False)
    monkeypatch.setenv('REACHABILITY_TESTBED', '/nonexistent.yaml')
    have = server.sources()
    assert have['ise'] is True and have['ise_credentials'] is False and 'ise.example' not in json.dumps(have)
    out = server.analyze_flow(source='10.1.1.10', destination='10.2.2.10', protocol='tcp', port=443)
    assert out['outcome'] == 'not_configured' and 'REACHABILITY_ISE_USER' in out['detail']
