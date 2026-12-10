"""R15a regression and local acceptance through the real private authority."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys

import pytest
from protected_support_171 import module

ROOT = Path(__file__).resolve().parents[2]
Owner = module('protected_owner').OwnerAuthority
Error = module('protected_contract').ProtectedError
ID = 'b6eb89cd-cb18-44c5-a83d-079b77118542'


def write(path, value):
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    path.write_text(json.dumps(value))
    path.chmod(0o600)


@pytest.fixture
def authority(tmp_path):
    now = [1800000000000]
    owner = Owner(tmp_path/'state',ID,clock_ms=lambda:now[0])
    return owner,now


def test_login_claim_separate_sessions_and_history(authority):
    a,_ = authority
    old = a.init('Engineer')
    old_session, claim, other = a.login(a.ticket()), a.ticket(), a.ticket()
    p, q = secrets.token_urlsafe(), secrets.token_urlsafe()
    with pytest.raises(Error): a.local.bootstrap('first','Engineer',p,'invalid')
    assert a.session(old_session['cookie'])
    assert a.local.bootstrap('first','Engineer',p,claim) == old
    with pytest.raises(Error): a.session(old_session['cookie'])
    with pytest.raises(Error): a.login(other)
    with pytest.raises(Error): a.ticket()
    with pytest.raises(Error): a.revoke()
    with pytest.raises(Error): a.init('replacement')
    admin = a.local.authenticate('first',p)
    second = a.local.administer(admin['cookie'],'add',name='second',display='Engineer',password=q)
    assert second['subject'] != old['subject'] and second['roles'] == ['operator']
    user = a.local.authenticate('second',q)
    assert user['reference_subject'] == second['subject'] and 'reference_subject' not in admin
    with pytest.raises(Error): a.local.administer(user['cookie'],'disable',name='first')
    ctx = {k:user[k] for k in ('principal','auth_generation','session_hash')}
    with a.authorize(ctx): pass
    a.local.administer(admin['cookie'],'revoke',name='second')
    with pytest.raises(Error), a.authorize(ctx): pass
    user2 = a.local.authenticate('second',q)
    a.local.administer(admin['cookie'],'disable',name='second')
    with pytest.raises(Error): a.session(user2['cookie'])
    with pytest.raises(Error): a.local.authenticate('second',q)
    assert a.session(admin['cookie'])['principal'] == old
    for raw in (p,q,user['cookie'],admin['cookie'],claim):
        assert raw.encode() not in a.db_path.read_bytes()


def test_offline_recovery_scope_expiry_rotation_and_audit(authority,tmp_path):
    a,now = authority
    p,q = secrets.token_urlsafe(),secrets.token_urlsafe()
    a.local.bootstrap('first','Engineer',p)
    admin = a.local.authenticate('first',p)
    def grant():
        return a.local.administer(admin['cookie'],'rotate-custodian',name='custodian')['factor']
    factor = a.local.administer(admin['cookie'],'enroll-custodian',name='custodian')['factor']
    g = a.local.open_recovery('custodian',factor,'IdP offline')['grant']
    with pytest.raises(Error): a.session(g)
    with pytest.raises(Error): a.local.administer(g,'add',name='new',display='New',password=q)
    with pytest.raises(Error): a.local.open_recovery('custodian',factor,'reuse attempted')
    rotated = grant()
    with pytest.raises(Error): a.local.restore(g,'first',q)
    grant2 = a.local.open_recovery('custodian',rotated,'cloud account offline')['grant']
    now[0] += 300000
    with pytest.raises(Error): a.local.restore(grant2,'first',q)
    final = grant()
    a.local.administer(admin['cookie'],'add',name='second',display='Engineer',password=q)
    a.local.administer(admin['cookie'],'restrict')
    with pytest.raises(Error): a.session(admin['cookie'])
    with pytest.raises(Error): a.local.authenticate('first',p)
    with pytest.raises(Error): a.local.open_recovery('custodian','wrong','cloud account outage')
    recovery = a.local.open_recovery('custodian',final,'cloud account outage')
    assert recovery['scope'] == 'restore-admin' and recovery['expires_ms'] == now[0]+300000
    with pytest.raises(Error): a.local.restore(recovery['grant'],'second',q)
    a.local.restore(recovery['grant'],'first',q)
    with pytest.raises(Error): a.local.restore(recovery['grant'],'first',q)
    with pytest.raises(Error): a.local.authenticate('second',q)
    restored = a.local.authenticate('first',q)
    assert restored['principal'] == admin['principal']
    a.local.administer(restored['cookie'],'allow')
    assert a.local.authenticate('second',q)['principal']['roles'] == ['operator']
    events = a.local.events(restored['cookie'])
    assert {'recovery_granted','recovery_refused','restore_refused','administrator_restored'} <= {r['event'] for r in events}
    before = a.db_path.read_bytes()
    for value in (p,q,g,final,recovery['grant']): assert value.encode() not in before
    flush = module('local_audit_delivery').flush
    with pytest.raises(Error): flush(a,restored['cookie'],tmp_path,deliver=lambda *args,**kwargs:None)
    assert not any(e['delivered'] for e in a.local.events(restored['cookie']))
    assert flush(a,restored['cookie'],tmp_path)['delivered'] == len(events)
    assert flush(a,restored['cookie'],tmp_path) == {'delivered':0,'pending':0}


def test_network_account_contract_excludes_emergency_actions_and_checks_csrf(authority):
    service = module('protected_service')
    a, _ = authority
    secret = secrets.token_urlsafe()
    a.local.bootstrap('first', 'Owner', secret)
    login = a.local.authenticate('first', secret)
    request = {'cookie': login['cookie'], 'csrf_token': login['csrf_token']}
    with pytest.raises(Error, match='invalid_account_change'):
        service.account_request(a, 'owner.manage', dict(request, change={'action': 'enroll-custodian', 'name': 'remote'}))
    change = {'action': 'add', 'name': 'second', 'display': 'Engineer', 'admin': False, 'password': secrets.token_urlsafe()}
    with pytest.raises(Error, match='csrf_refused'):
        service.account_request(a, 'owner.manage', dict(request, csrf_token='other', change=change))
    assert service.account_request(a, 'owner.manage', dict(request, change=change)) == {'updated': True}
    directory = service.account_request(a, 'owner.accounts', {'cookie': login['cookie']})
    assert [row['name'] for row in directory['accounts']] == ['first', 'second']
    assert all(set(row) == {'name','display_name','subject','disabled','admin'} for row in directory['accounts'])


def test_persistent_throttle_and_concurrent_redemption(authority):
    a,now = authority
    p=secrets.token_urlsafe()
    a.local.bootstrap('first','Engineer',p)
    for _ in range(5):
        with pytest.raises(Error): a.local.authenticate('first','wrong')
    with pytest.raises(Error): Owner(a.directory,ID,clock_ms=lambda:now[0]).local.authenticate('first',p)
    now[0] += 60000
    admin = a.local.authenticate('first',p)
    factor = a.local.administer(admin['cookie'],'enroll-custodian',name='custodian')['factor']
    def try_open(_):
        try: return bool(a.local.open_recovery('custodian',factor,'concurrency drill'))
        except Error: return False
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(try_open,range(2))) == [False,True]


@pytest.mark.parametrize('evidence', ['member','member-profile','member-env','member-manifest','ha','unknown','conflict'])
def test_member_or_unverified_home_refuses_all_local_human_entry(tmp_path,evidence):
    home = tmp_path
    write(home/'netclaw-hud/installation.json',{'installationId':ID,'schemaVersion':1})
    if evidence != 'unknown':
        (home/'n2n').mkdir()
        with sqlite3.connect(home/'n2n/federation.db') as db:
            db.execute('CREATE TABLE risk(id INTEGER,role TEXT)')
            db.execute('INSERT INTO risk VALUES(1,?)',('member' if evidence in ('member','conflict') else 'border',))
    if evidence in ('member-profile','conflict'):
        write(home/'netclaw-federation/protected-profile.json',{'schemaVersion':1,'role':'border' if evidence=='conflict' else 'member','identity':{'installation_id':ID}})
    if evidence == 'member-manifest': write(home/'.setup/services.json',{'role':'member'})
    if evidence == 'member-env': (home/'.env').write_text('N2N_ROLE=member\n')
    if evidence == 'ha': write(home/'netclaw-federation/ha-required.json',{})
    cases = [['init','--display-name','test'],['ticket'],['revoke'],['bootstrap-local','--name','first','--display-name','First'],
             ['open-recovery','--name','first','--scope','restore-admin','--reason','outage','--output',str(home/'grant')],
             ['restore-admin','--name','first']]
    for args in cases:
        res=subprocess.run([sys.executable,str(ROOT/'scripts/protected-owner.py'),'--home',str(home),*args],capture_output=True)
        assert res.returncode and b'standalone_border_required' in res.stderr
    assert not (home/'netclaw-federation/protected-owner.sqlite').exists() and not (home/'grant').exists()
    if evidence not in ('unknown','ha'):
        for harness in ('hermes','openclaw'):
            env={**os.environ,'NETCLAW_RUNTIME':harness,'HOME':str(home.parent)}
            res=subprocess.run(['node',str(ROOT/'scripts/hud-launch.mjs'),'start','--runtime',harness,'--home',str(home)],env=env,capture_output=True)
            assert res.returncode and b'human entry refused' in res.stderr and not (home/'netclaw-hud/companion-auth.json').exists()


def test_pre_risk_database_and_conflicting_role_records(tmp_path):
    installation_role = module('human_entry').installation_role
    database = tmp_path / 'n2n/federation.db'
    database.parent.mkdir()
    with sqlite3.connect(database) as db:
        db.execute('CREATE TABLE peers(id INTEGER PRIMARY KEY)')
    assert installation_role(tmp_path) == 'standalone'
    with pytest.raises(ValueError):
        installation_role(tmp_path, require_owner=True)

    role_file = tmp_path / 'netclaw-federation/protected-role.json'
    write(role_file, {'role': 'member', 'installation_id': ID})
    assert installation_role(tmp_path, installation=ID) == 'member'
    with sqlite3.connect(database) as db:
        db.execute('CREATE TABLE risk(id INTEGER PRIMARY KEY, role TEXT)')
        db.execute("INSERT INTO risk VALUES(1, 'border')")
    with pytest.raises(ValueError, match='inconsistent_role'):
        installation_role(tmp_path, installation=ID)
    role_file.write_text('{"role":"member","role":"border"}')
    with pytest.raises(ValueError, match='ambiguous_role_record'):
        installation_role(tmp_path)


def test_member_broker_exposes_only_per_request_machine_authority(manager,tmp_path):
    from bgp.federation.runtime import selected
    runtime = selected({'HOME':str(tmp_path),'NETCLAW_RUNTIME':'hermes','HERMES_HOME':str(tmp_path/'hermes')},initialize=True)
    from test_execution_context_149 import scope
    from bgp.federation.execution import ExecutionBroker,Refused
    from bgp.federation.runtime import read_private
    broker = ExecutionBroker(manager,runtime,receiver_only=True)
    async def exercise():
        await broker.start()
        try:
            assert 'key' not in read_private(runtime.state/'broker.json')
            assert broker.operator is None
            with pytest.raises(Refused):
                broker.issue(scope(runtime,origin='operator',profile='operator'), lambda _:True)
            internal = scope(runtime,origin='internal')
            permit = broker.issue(internal,lambda _:True)
            assert (await broker.check(permit,internal.request)).origin == 'internal'
        finally:
            await broker.close()
    asyncio.run(exercise())


def test_reconnected_audit_sink_requires_matching_receipt(authority,tmp_path):
    a,_ = authority
    a.local.bootstrap('first','Owner',secrets.token_urlsafe())
    fn = module('local_audit_delivery').forward_batch
    from bgp.federation.protected_owner import write_private
    write_private(a.directory/'identity-notifications.json',{'installation_id':ID})
    events=[]
    def missing_receipt(_,event):
        events.append(event)
        return False
    with pytest.raises(Error):
        fn(a,send=missing_receipt)
    # Spec 209 FR-003: bootstrap also audits device_authority_suspended.
    assert fn(a,send=lambda _,event: event == events[0] or event['event'] == 'device_authority_suspended') == 2
    assert fn(a,send=lambda *_:pytest.fail('already acknowledged')) == 0


def test_named_engineer_cannot_claim_original_owner_operation(tmp_path):
    from protected_support_171 import OperationPair
    async def exercise():
        pair = OperationPair(tmp_path)
        try:
            original = await pair.prepare()
            a = pair.owner
            password = secrets.token_urlsafe()
            claimed = a.local.bootstrap('owner','Owner',password,a.ticket())
            assert claimed == pair.principal
            session = a.local.authenticate('owner',password)
            a.local.administer(session['cookie'],'add',name='engineer',display=claimed['display_name'],password=password)
            engineer = a.local.authenticate('engineer',password)
            def context(session):
                return {key:session[key] for key in ('principal','auth_generation','session_hash')}
            args = {'operation_id':original['operation_id']}
            found = await pair.border.status({**args,'auth_context':context(session)})
            assert found['review_digest'] == original['review_digest']
            with pytest.raises(Error) as refused:
                await pair.border.status({**args,'auth_context':context(engineer)})
            assert refused.value.status == 404
            # Spec 209 D-8 (A-04): in named mode the legacy R14 path is refused for
            # everyone, the claimed owner included; existing rows stay readable.
            for who in (engineer, session):
                pair.auth = context(who)
                with pytest.raises(Error, match='named_review_required'):
                    await pair.prepare(nonce='new-named-' + who['principal']['subject'][:8])
            with pytest.raises(Error, match='named_review_required'):
                a.bind_approval(context(session), original['review_digest'])
            with pytest.raises(Error, match='named_review_required'), a.effect_authority(original['review_digest']):
                pass
        finally:
            await pair.border.close()
            await pair.member.close()
    asyncio.run(exercise())
