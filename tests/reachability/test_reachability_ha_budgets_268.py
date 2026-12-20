"""Spec 268 (issue #481, AC21, AC38, AC40): high-availability relationships (HSRP, VRRP, BIG-IP failover), tool,
model and result-token budgets, bounded retries and concurrent collection."""

import json
import socket
import sys
import threading
import time
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import collect, ha  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget, BudgetExhausted, estimate_tokens, fit_tokens  # noqa: E402
from reachability.reference import compare  # noqa: E402
from test_reachability_core import NOW, brief, ios, req, two_routers, with_vip  # noqa: E402

STANDBY = ('                     P indicates configured to preempt.\n                     |\n'
           'Interface   Grp  Pri P State   Active          Standby         Virtual IP\n'
           'Gi1         1    {pri} P {state:<7} {act:<15} {stb:<15} 10.1.1.1\n')


def hsrp_pair(r1_state=None, r2_state=None, r2_route=True, r1_pri=110, r2_pri=100):
    """10.1.1.0/24 hosts - R1 (.2) / R2 (.3), HSRP group 1 VIP 10.1.1.1 - each uplinked to R3 - 10.9.0.0/24."""
    def cfg(addr, pri):
        return (f'interface Gi1\n ip address {addr} 255.255.255.0\n standby 1 ip 10.1.1.1\n standby 1 priority {pri}\n standby 1 preempt\n')
    r1 = ios('C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.2/32 is directly connected, Gi1\n'
             'C        10.13.0.0/30 is directly connected, Gi2\nL        10.13.0.1/32 is directly connected, Gi2\n'
             'S        10.9.0.0/24 [1/0] via 10.13.0.2\n',
             brief(('Gi1', '10.1.1.2', 'up', 'up'), ('Gi2', '10.13.0.1', 'up', 'up')), cfg('10.1.1.2', r1_pri))
    r2 = ios('C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.3/32 is directly connected, Gi1\n'
             'C        10.23.0.0/30 is directly connected, Gi2\nL        10.23.0.1/32 is directly connected, Gi2\n'
             + ('S        10.9.0.0/24 [1/0] via 10.23.0.2\n' if r2_route else ''),
             brief(('Gi1', '10.1.1.3', 'up', 'up'), ('Gi2', '10.23.0.1', 'up', 'up')), cfg('10.1.1.3', r2_pri))
    r3 = ios('C        10.9.0.0/24 is directly connected, Gi1\nL        10.9.0.1/32 is directly connected, Gi1\n'
             'C        10.13.0.0/30 is directly connected, Gi2\nL        10.13.0.2/32 is directly connected, Gi2\n'
             'C        10.23.0.0/30 is directly connected, Gi3\nL        10.23.0.2/32 is directly connected, Gi3\n'
             'S        10.1.1.0/24 [1/0] via 10.13.0.1\n',
             brief(('Gi1', '10.9.0.1', 'up', 'up'), ('Gi2', '10.13.0.2', 'up', 'up'), ('Gi3', '10.23.0.2', 'up', 'up')))
    if r1_state:
        r1['outputs']['show standby brief'] = STANDBY.format(pri=r1_pri, state=r1_state, act='local' if r1_state == 'Active' else '10.1.1.3', stb='10.1.1.3')
    if r2_state:
        r2['outputs']['show standby brief'] = STANDBY.format(pri=r2_pri, state=r2_state, act='local' if r2_state == 'Active' else '10.1.1.2', stb='local')
    return {'devices': {'R1': r1, 'R2': r2, 'R3': r3}}


def fwd(r):
    return [p for p in r.paths if p.direction == 'forward']


def test_fhrp_configuration_and_state_parse():
    cfg = ha.parse_config('interface GigabitEthernet1\n ip address 10.1.1.2 255.255.255.0\n standby 1 ip 10.1.1.1\n standby 1 priority 110\n'
                          ' standby 1 preempt\n standby ip 10.2.2.1\ninterface Gi2\n vrrp 10 ip 10.3.3.1\n vrrp 10 ip 10.3.4.1 secondary\n')
    assert cfg['GigabitEthernet1'][0] == {'kind': 'hsrp', 'group': 1, 'vip': '10.1.1.1', 'priority': 110, 'preempt': True, 'secondary': []}
    assert cfg['GigabitEthernet1'][1]['group'] == 0 and cfg['GigabitEthernet1'][1]['preempt'] is False
    assert cfg['Gi2'][0]['kind'] == 'vrrp' and cfg['Gi2'][0]['preempt'] is True and cfg['Gi2'][0]['secondary'] == ['10.3.4.1']
    st = ha.parse_standby_brief(STANDBY.format(pri=110, state='Active', act='local', stb='10.1.1.3'), ['GigabitEthernet1'])
    assert st == {('GigabitEthernet1', 1): 'active'}
    v = ha.parse_vrrp_brief('Interface          Grp Pri Time  Own Pre State   Master addr     Group addr\n'
                            'Gi2                10  110 3570       Y  Master  10.3.3.2        10.3.3.1\n', ['Gi2'])
    assert v == {('Gi2', 10): 'master'}
    assert ha.parse_f5_failover({'entries': {'x': {'nestedStats': {'entries': {'status': {'description': 'STANDBY'}}}}}}) == 'standby'


def test_the_operational_active_router_is_the_first_hop_without_asking():
    r = analyze(req(source='10.1.1.50', destination='10.9.0.10'), hsrp_pair('Standby', 'Active'), now_ms=NOW)
    assert [h.device for h in fwd(r)[0].hops] == ['R2', 'R3']
    g, = r.ha
    assert (g['kind'], g['vip'], g['active'], g['classification']) == ('hsrp', '10.1.1.1', 'R2', 'operational')
    assert 'first hop of the source' in g['roles'] and g['evidence']
    assert 'HA HSRP group 1 10.1.1.1: active R2 (operational)' in r.explanation


def test_an_inferred_active_router_is_named_and_a_different_failover_outcome_is_conditional():
    r = analyze(req(source='10.1.1.50', destination='10.9.0.10'), hsrp_pair(r2_route=False), now_ms=NOW)
    g, = r.ha
    assert g['active'] == 'R1' and g['classification'] == 'inferred' and 'priority (110)' in g['basis']
    assert any('inferred from highest configured priority' in l for l in r.limitations)
    fo, = g['failover']
    assert fo['device'] == 'R2' and fo['outcomes'] == ['BLOCKED']
    assert any('fails over from R1 to R2, the forward path becomes BLOCKED (now ALLOWED)' in c['statement'] for c in r.contributing)
    assert r.verdict.value == 'CONDITIONAL'


def test_a_known_state_keeps_the_verdict_and_still_reports_the_failover_risk():
    r = analyze(req(source='10.1.1.50', destination='10.9.0.10'), hsrp_pair('Active', 'Standby', r2_route=False), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED' and any('fails over from R1 to R2' in c['statement'] for c in r.contributing)


def test_two_active_members_are_a_conflict_and_the_gateway_is_asked():
    from reachability.model import Clarification
    with pytest.raises(Clarification) as exc:
        analyze(req(source='10.1.1.50', destination='10.9.0.10'), hsrp_pair('Active', 'Active'), now_ms=NOW)
    assert exc.value.field == 'source_device'


def test_a_virtual_address_next_hop_resolves_to_the_active_router():
    snap = hsrp_pair('Standby', 'Active')
    snap['devices']['R3']['outputs']['show ip route vrf *'] = snap['devices']['R3']['outputs']['show ip route vrf *'].replace(
        'S        10.1.1.0/24 [1/0] via 10.13.0.1\n', 'S        10.1.1.0/24 [1/0] via 10.23.0.1\n')
    r = analyze(req(source='10.9.0.10', destination='10.1.1.1'), snap, now_ms=NOW)
    path, = fwd(r)
    assert [h.device for h in path.hops] == ['R3', 'R2'] and path.hops[-1].decision == 'deliver'


def test_a_standby_bigip_does_not_serve_the_virtual_server():
    snap = with_vip()
    big = next(iter(snap['bigip'].values()))
    big['rest']['cm/failover-status'] = {'entries': {'x': {'nestedStats': {'entries': {'status': {'description': 'STANDBY'}}}}}}
    r = analyze(req(source='10.0.12.85', destination='10.0.13.50'), snap, now_ms=NOW)
    assert any(x.get('kind') == 'bigip-failover' and x['state'] == 'standby' for x in r.ha)
    assert r.verdict.value != 'ALLOWED' and any('STANDBY' in l for l in r.limitations)


def test_tool_call_budget_bounds_reference_analyses_and_the_model_budget_is_zero():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', 'S        10.1.0.0/16 [1/0] via 10.12.0.1\n')
    b = Budget(max_tool_calls=1)
    r = compare(req(source='10.1.1.10', destination='10.2.2.20', port=22), snap,
                {'source': '10.1.1.11', 'destination': '10.2.2.21', 'protocol': 'tcp', 'port': 22}, budget=b, now_ms=NOW)
    assert b.tool_calls == 1 and any('tool call budget reached' in l for l in r.limitations)
    d = b.as_dict()
    assert (d['model_calls'], d['max_model_calls'], d['max_tool_calls']) == (0, 0, 1)
    with pytest.raises(BudgetExhausted) as exc:
        analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, budget=b, now_ms=NOW)
    assert exc.value.which == 'tool_call_budget'


def test_result_token_budget_keeps_the_verdict_and_records_cuts():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', 'S        10.1.0.0/16 [1/0] via 10.12.0.1\n')
    out = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW).as_dict()
    full = estimate_tokens(out)
    small = fit_tokens(json.loads(json.dumps(out, default=str)), full // 2)
    assert small['verdict'] == out['verdict'] and small['root_causes'] == out['root_causes'] and small['limitations'] == out['limitations']
    assert small['truncated']['removed'] and small['truncated']['max_result_tokens'] == full // 2
    assert fit_tokens(dict(out), 0) is not None and 'truncated' not in fit_tokens(dict(out), 0)


def test_transient_failures_are_retried_within_budget_and_others_are_not():
    b = Budget(max_retries=2)
    calls = []

    def flaky(cmd):
        calls.append(cmd)
        if len(calls) < 3:
            raise socket.timeout('timed out')
        return 'ok'
    assert collect.with_retries(flaky, b, sleep=lambda s: None)('show version') == 'ok' and b.retries == 2
    b2 = Budget(max_retries=1)
    calls.clear()
    with pytest.raises(TimeoutError):
        collect.with_retries(flaky, b2, sleep=lambda s: None)('show version')
    assert len(calls) == 2
    for exc in (urllib.error.HTTPError('u', 401, 'no', {}, None), collect.CollectionRefused('x'), type('AuthenticationException', (Exception,), {})()):
        assert collect.transient(exc) is False
    assert collect.transient(ConnectionResetError()) and collect.transient(urllib.error.URLError(socket.timeout('timed out')))


def test_devices_are_collected_concurrently_up_to_the_limit():
    active, peak, lock = [0], [0], threading.Lock()

    def job(i):
        def run():
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.05)
            with lock:
                active[0] -= 1
            return i
        return run
    out = collect.collect_all([(f'D{i}', job(i)) for i in range(6)], Budget(max_concurrency=3))
    assert [n for n, _ in out] == [f'D{i}' for i in range(6)] and [d for _, d in out] == list(range(6))
    assert peak[0] == 3
    peak[0] = 0
    collect.collect_all([(f'D{i}', job(i)) for i in range(3)], Budget(max_concurrency=1))
    assert peak[0] == 1


def test_budget_charging_is_thread_safe():
    b = Budget(max_commands=1000, max_device_queries=1000)
    ts = [threading.Thread(target=lambda: [b.charge(1) for _ in range(100)]) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert b.commands == 800


def test_ha_state_is_collected_only_when_configured():
    b = Budget()
    ran = []

    def run(c):
        ran.append(c)
        return ' standby 1 ip 10.1.1.1\n' if c.startswith('show running-config') else ''
    collect.collect_iosxe('R1', run, budget=b)
    assert 'show standby brief' in ran and 'show vrrp brief' not in ran
    ran.clear()
    collect.collect_iosxe('R2', lambda c: ran.append(c) or '', budget=Budget())
    assert not any(c in ran for c in ha.COMMANDS)
