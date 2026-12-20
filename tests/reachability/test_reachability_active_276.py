"""Spec 276 (issue #481: AC51): active verification needs independent authorization. Checks are planned from the
analysis, approved by someone other than the requester for that exact plan (HMAC, single use, at most 60 minutes),
and only then run, exactly as planned; results are evidence compared with the analysis."""

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402

import analyze as cli  # noqa: E402
from reachability import active  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_core import NOW, req, two_routers  # noqa: E402

PING_OK = 'Type escape sequence to abort.\nSending 5, 100-byte ICMP Echos to 10.2.2.10, timeout is 2 seconds:\n!!!!!\nSuccess rate is 100 percent (5/5), round-trip min/avg/max = 1/1/2 ms\n'
PING_FAIL = 'Sending 5, 100-byte ICMP Echos to 10.2.2.10, timeout is 2 seconds:\n.....\nSuccess rate is 0 percent (0/5)\n'
TRACE = 'Type escape sequence to abort.\nTracing the route to 10.2.2.10\n  1 10.12.0.2 1 msec\n  2 10.2.2.10 2 msec\n'


def snap():
    s = two_routers(r1_extra='S        10.2.2.0/24 [1/0] via 10.12.0.2\n', r2_extra='S        10.1.1.0/24 [1/0] via 10.12.0.1\n')
    s['collected_ms'] = NOW
    return s


def result():
    return analyze(req(source='10.1.1.10', destination='10.2.2.10', port=22), snap(), now_ms=NOW)


@pytest.fixture
def key(tmp_path):
    p = tmp_path / 'approval.key'
    p.write_text('k' * 64)
    os.chmod(p, 0o600)
    return p


def plan():
    return active.plan(result().as_dict(), {'R1': 'iosxe', 'R2': 'iosxe'})


def test_the_plan_is_built_only_from_validated_tokens_on_the_first_managed_hop():
    p = plan()
    assert [i['command'] for i in p['items']] == ['ping 10.2.2.10 source Gi1 repeat 5 timeout 2',
                                                   'traceroute 10.2.2.10 source Gi1 probe 1 timeout 2 ttl 1 15']
    assert p['sends_traffic'] and len(p['plan_hash']) == 64
    r = result().as_dict()
    r['paths'][0]['hops'][0]['packet']['ingress'] = 'Gi1 ; reload'
    assert active.plan(r, {'R1': 'iosxe'}) is None                       # an unsafe token is never planned
    assert active.plan(result().as_dict(), {'R1': 'asa'}) is None         # only IOS/IOS-XE first hops
    for bad in ('ping 10.2.2.10 source Gi1 repeat 5 timeout 2\nreload', 'reload', 'ping 10.2.2.10', 'configure terminal'):
        assert not active.command_allowed(bad)


def test_authorization_is_independent_bound_single_use_and_short_lived(key, tmp_path):
    p, k, ledger = plan(), active.read_key(key), str(tmp_path / 'ledger')
    with pytest.raises(active.AuthorizationError):
        active.approve(p, k, approver='Agent', requester='agent')         # self-approval
    with pytest.raises(active.AuthorizationError):
        active.approve(p, k, approver='alice', requester='agent', minutes=120)
    tok = active.approve(p, k, approver='alice', requester='agent', now_ms=NOW)
    with pytest.raises(active.AuthorizationError, match='another requester'):
        active.verify(tok, p, k, requester='bob', ledger=ledger, now_ms=NOW)
    with pytest.raises(active.AuthorizationError, match='not signed'):
        active.verify(tok, p, b'x' * 64, requester='agent', ledger=ledger, now_ms=NOW)
    other = dict(p, plan_hash='0' * 64)
    with pytest.raises(active.AuthorizationError, match='different plan'):
        active.verify(tok, other, k, requester='agent', ledger=ledger, now_ms=NOW)
    body, sig = tok.split('.')
    with pytest.raises(active.AuthorizationError):
        active.verify(body[:-2] + 'AA.' + sig, p, k, requester='agent', ledger=ledger, now_ms=NOW)
    with pytest.raises(active.AuthorizationError, match='expired'):
        active.verify(tok, p, k, requester='agent', ledger=ledger, now_ms=NOW + active.MAX_LIFETIME_MS)
    assert active.verify(tok, p, k, requester='agent', ledger=ledger, now_ms=NOW)['approver'] == 'alice'
    with pytest.raises(active.AuthorizationError, match='already used'):
        active.verify(tok, p, k, requester='agent', ledger=ledger, now_ms=NOW)
    assert oct(os.stat(ledger).st_mode & 0o777) == '0o600'


def test_a_key_readable_by_others_is_refused(tmp_path):
    p = tmp_path / 'k'
    p.write_text('k' * 64)
    os.chmod(p, 0o644)
    with pytest.raises(active.AuthorizationError, match='chmod 600'):
        active.read_key(p)


def args(tmp_path, key, token, outputs, ran, snapshot=None):
    def factory(allow):
        def run(c):
            assert allow(c)
            ran.append(c)
            return outputs[c.split()[0]]
        return run
    return SimpleNamespace(requester='agent', active_authorization=token, active_key_file=str(key), snapshot=snapshot, inventory=None,
                           ios_runner_factory={'R1': factory})


def test_without_an_authorization_checks_are_only_proposed(tmp_path, key):
    ran = []
    r = cli._active(args(tmp_path, key, None, {}, ran), None, snap(), Budget(max_commands=10), result())
    assert r.active_verification['status'] == 'proposed' and ran == []


def test_an_authorized_plan_runs_exactly_and_is_compared(tmp_path, key, monkeypatch):
    monkeypatch.setenv('REACHABILITY_ACTIVE_LEDGER', str(tmp_path / 'ledger'))
    tok = active.approve(plan(), active.read_key(key), approver='alice', requester='agent')
    ran, b = [], Budget(max_commands=10)
    r = cli._active(args(tmp_path, key, tok, {'ping': PING_OK, 'traceroute': TRACE}, ran), None, snap(), b, result())
    a = r.active_verification
    assert a['status'] == 'executed' and a['approver'] == 'alice' and ran == [i['command'] for i in plan()['items']] and b.commands == 2
    assert [c['status'] for c in a['checks']] == ['agrees', 'recorded'] and a['checks'][1]['observed']['hops'][1]['address'] == '10.2.2.10'
    assert any(e.source == 'active-verification' for e in r.evidence) and any('agrees' in c['statement'] for c in r.contributing)
    again = cli._active(args(tmp_path, key, tok, {'ping': PING_OK, 'traceroute': TRACE}, ran), None, snap(), Budget(max_commands=10), result())
    assert again.active_verification['status'] == 'refused' and 'already used' in again.active_verification['reason'] and len(ran) == 2


def test_a_probe_that_disagrees_is_a_conflict_not_a_new_verdict(tmp_path, key, monkeypatch):
    monkeypatch.setenv('REACHABILITY_ACTIVE_LEDGER', str(tmp_path / 'ledger'))
    tok = active.approve(plan(), active.read_key(key), approver='alice', requester='agent')
    r = cli._active(args(tmp_path, key, tok, {'ping': PING_FAIL, 'traceroute': ''}, []), None, snap(), Budget(max_commands=10), result())
    assert r.verdict.value == 'ALLOWED' and r.conflicts[0]['kind'] == 'active_verification_disagrees'
    assert r.active_verification['checks'][1]['status'] == 'unreadable'


def test_snapshots_and_missing_keys_refuse_execution(tmp_path, key, monkeypatch):
    monkeypatch.setenv('REACHABILITY_ACTIVE_LEDGER', str(tmp_path / 'ledger'))
    tok = active.approve(plan(), active.read_key(key), approver='alice', requester='agent')
    r = cli._active(args(tmp_path, key, tok, {}, [], snapshot='s.json'), None, snap(), Budget(max_commands=10), result())
    assert r.active_verification['status'] == 'refused' and 'live device access' in r.active_verification['reason']
    monkeypatch.delenv('REACHABILITY_ACTIVE_KEY_FILE', raising=False)
    a = args(tmp_path, key, tok, {}, [])
    a.active_key_file = None
    r = cli._active(a, None, snap(), Budget(max_commands=10), result())
    assert 'no approval key' in r.active_verification['reason']


def test_partial_ping_output_is_incomplete_never_guessed():
    item = {'device': 'R1', 'kind': 'icmp-echo', 'command': 'ping', 'analysis_status': 'ALLOWED'}
    assert active.compare(item, 'Sending 5, 100-byte ICMP Echos to 10.2.2.10, timeout is 2 seconds:\n.\n')['status'] == 'incomplete'


def test_the_approver_cli_mints_only_after_confirmation(tmp_path, key, capsys):
    import approve_active
    f = tmp_path / 'r.json'
    r = result()
    r.active_verification = {'plan': plan()}
    f.write_text(json.dumps(r.as_dict(), default=str))
    assert approve_active.main(['--plan', str(f), '--approver', 'agent', '--requester', 'agent', '--key-file', str(key), '--yes']) == 1
    assert approve_active.main(['--plan', str(f), '--approver', 'alice', '--requester', 'agent', '--key-file', str(key), '--yes']) == 0
    tok = capsys.readouterr().out.strip().splitlines()[-1]
    assert active.verify(tok, plan(), active.read_key(key), requester='agent', ledger=str(tmp_path / 'l'))['approver'] == 'alice'
    k2 = tmp_path / 'new.key'
    assert approve_active.main(['--new-key', str(k2)]) == 0 and oct(os.stat(k2).st_mode & 0o777) == '0o600'
