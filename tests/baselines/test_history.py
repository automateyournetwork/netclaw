from copy import deepcopy
import sqlite3
import pytest

from baselines.assessment import assess
from baselines.history import due, compare_reports, run_due
from baselines.policy import revision
from baselines.schema import Error
from samples import BASE, RULE, EDGE, NOW, baseline, observation


def report(ssh=2, ntp='192.0.2.1', rule=RULE, now=NOW, **kw):
    return assess([revision(baseline(rule),'blue')],EDGE,[observation({'ssh.version':ssh,'ntp':ntp})],now,**kw)


def test_drift_cause_and_event_types():
    ok = report()
    previous=deepcopy(ok)
    updated = report(ntp='192.0.2.4',now=NOW+1)
    assert compare_reports(ok,updated)['state']=='compliant_change'
    broken = report(1,now=NOW+1)
    drift = compare_reports(ok,broken)
    assert drift['configuration_changed'] and not drift['baseline_changed']
    assert drift['events'][0]['type']=='new'
    assert compare_reports(broken,report(now=NOW+2))['events'][0]['type']=='resolved'
    assert compare_reports(broken,report(0,now=NOW+2))['events'][0]['type']=='changed'
    assert not compare_reports(ok,broken,notify=['expired'])['events']
    policy = report(rule=dict(RULE,value=1),now=NOW+1)
    delta = compare_reports(ok, policy)
    assert delta['state']=='baseline_changed' and not delta['configuration_changed']
    assert ok == previous and ok['findings'][0]['version']!=policy['findings'][0]['version']
    with pytest.raises(Error):
        compare_reports(ok,dict(broken,tenant='red'))


def test_expired_exception_is_independent_of_config_drift():
    exception={'id':'case','approver':'reviewer','reason':'scheduled replacement','approved_ms':NOW-100,
               'expires_ms':NOW+10,'resource':'edge','tenant':'blue','rule':'ssh','version':revision(BASE,'blue')['version']}
    original = report(1,exceptions=[exception])
    current = report(1,now=NOW+11,exceptions=[exception])
    delta=compare_reports(original,current)
    assert not delta['configuration_changed'] and not delta['baseline_changed']
    assert delta['events'][0]['type']=='expired'
    assert original['findings'][0]['exception']['id']=='case'


def test_no_assumed_resolution_for_missing_observation():
    missing=assess([revision(BASE,'blue')],EDGE,[],NOW+1)
    delta=compare_reports(report(1),missing)
    assert delta['state']=='unknown' and delta['configuration_changed'] is None
    assert not any(e['type']=='resolved' for e in delta['events'])


PLAN={'id':'nightly','tenant':'blue','targets':['edge'],'interval_ms':60000,'start_ms':NOW,
      'rate_per_minute':2,'concurrency':1,'notify':['new','resolved']}


def test_due_run_checks_scope_authority_and_rate(tmp_path):
    db=sqlite3.connect(tmp_path/'runs.db',isolation_level=None)
    calls=[]
    def check(targets):
        calls.append(targets)
        return 'checked'
    def run(plan, grant=True, now=NOW):
        return run_due(db,plan,lambda t,rs: grant and t=='blue' and rs==['edge'],check,now)
    assert due(PLAN,NOW-1) is None and not calls
    with pytest.raises(Error,match='denied'):
        run(PLAN,False)
    assert run(PLAN)=='checked' and calls==[['edge']]
    assert run(PLAN) is None
    assert run(dict(PLAN,id='second'))=='checked'
    with pytest.raises(Error,match='rate'):
        run(dict(PLAN,id='third'))
    assert run(PLAN,now=NOW+60000)=='checked'
    assert len(calls)==3
    with pytest.raises(Error):
        run(dict(PLAN,targets=[]))


def test_concurrent_and_interrupted_checks_preserve_claim(tmp_path):
    path=tmp_path/'runs.db'
    db=sqlite3.connect(path,isolation_level=None)
    grant=lambda *_:True
    def interrupted(targets):
        other=sqlite3.connect(path,isolation_level=None)
        with pytest.raises(Error,match='concurrency'):
            run_due(other,dict(PLAN,id='second'),grant,lambda _: None,NOW)
        raise TimeoutError('private')
    with pytest.raises(Error,match='unknown'):
        run_due(db,PLAN,grant,interrupted,NOW)
    db.close()
    db=sqlite3.connect(path,isolation_level=None)
    assert run_due(db,PLAN,grant,lambda _:pytest.fail(),NOW) is None


def test_event_identity_keeps_both_policy_owners_and_service():
    versions=[revision(BASE,t) for t in ('blue','organization')]
    before=assess(versions,EDGE,[observation()],NOW,service='vpn')
    after=assess(versions,EDGE,[observation({'ssh.version':1})],NOW+1,service='vpn')
    comparison=compare_reports(before,after)
    assert comparison['resource']=='edge' and comparison['service']=='vpn'
    assert {e['policy_tenant'] for e in comparison['events']}=={'blue','organization'}
    assert all(e['type']=='new' and e['baseline']=='management' for e in comparison['events'])
    with pytest.raises(Error):
        compare_reports(before,dict(after,service='lan'))


def test_coverage_changes_cannot_establish_drift_or_policy_remediation():
    versions=[revision(BASE,'blue')]
    before=assess(versions,EDGE,[observation({'ssh.version':1})],NOW)
    after=assess([],EDGE,[observation({'ssh.version':1,'additional':2})],NOW+1)
    comparison=compare_reports(before,after)
    assert comparison['state']=='unknown' and comparison['configuration_changed'] is None
    assert comparison['events'][0]['type']=='changed'
    assert comparison['events'][0]['after']=='no_longer_applicable'
    typed=assess(versions,EDGE,[observation({'ssh.version':True})],NOW+1)
    assert compare_reports(before,typed)['events'][0]['type']=='changed'
