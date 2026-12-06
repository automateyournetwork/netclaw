import copy
import json
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from bgp.federation import named_reviews, gait
from bgp.federation.audit import named_checkpoint, verify_named_checkpoint
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from test_ha_group_identity_202 import cluster, OWNER, ENGINEER, REPLACEMENT
from attestors_209 import second_manager


@pytest.fixture(params=('standalone','group'))
def setup(request,tmp_path):
    is_group = request.param == 'group'
    if is_group:
        _, _, voters, clock = cluster()
        authority, other = voters[:2]
        now = clock[0]
    else:
        now = 1_000_000
        authority = OwnerAuthority(tmp_path/'state',str(uuid.uuid4()),clock_ms=lambda:now)
        other = authority
    a = authority.local
    a.bootstrap('root','Manager',OWNER)
    admin = a.authenticate('root',OWNER)['cookie']
    a.resource_policy(admin,{'action':'seed','revision':0})
    grants = []
    users = {}
    for name, role, acts in [('engineer','Engineer',['prepare','execute']),('reviewer','Approver',['approve']),
                              ('alias','Approver',['approve']),('auditor','Auditor',['audit']),('foreign','Auditor',['audit'])]:
        subj = a.administer(admin,'add',name=name,display='Same',password=ENGINEER,admin=False)['subject']
        grants.append({'subject':{'account':subj},'role':role,'actions':acts,'effect':'allow','from_ms':0,
                       'until_ms':2**53-1,'scope':{'device':['dev-B' if name=='foreign' else 'dev-A'],'other':'*'}})
        users[name]=(other.local if name=='reviewer' else a).authenticate(name,ENGINEER)['cookie']
    a.resource_policy(admin,{'action':'replace','revision':1,'bindings':grants})
    # FR-031 (BDR-07): the approver is vouched for by a different manager than the requester.
    second = second_manager(a, admin, OWNER)
    person = str(uuid.uuid4())
    for name,pid in [('engineer',person),('alias',person),('reviewer',str(uuid.uuid4()))]:
        a.attest_person(second if name == 'reviewer' else admin,name,pid)
    plan = {'operation_id':str(uuid.uuid4()), 'member':'member','action':'execute','tool':'safe-tool',
            'command_template':'change-plan','parameters_sha256':'1'*64,'baseline_sha256':'2'*64,'rollback_sha256':'3'*64,
            'inventory_revision':'revision-A','change_ref':{'mode':'production','number':'CHG13','change_type':'normal','ci_ids':['ci-1']},
            'resources':[{'device':['dev-A'],'tool':['safe-tool'],'member':['member']}],'expires_ms':now+300000}
    return a,other.local,admin,users,plan,grants,tmp_path,now


def flush(a, admin, home):
    if hasattr(a,'manifest'):
        from bgp.federation.ha.identity_delivery import drain_gait
        while drain_gait(a,home):
            pass
    else:
        from bgp.federation.local_audit_delivery import flush
        while flush(a.authority,admin,home)['pending']:
            pass


def decide(b, cookie, row, decision='approve'):
    data={k:row[k] for k in ('review_id','revision','digest','confirmation')}
    return b.named_review(cookie,dict(data,action='decide',decision=decision))


def test_approved_review_exact_decision_single_claim_and_audit(setup):
    a,b,admin,users,plan,grants,home,now=setup
    who, reviewer=users['engineer'],users['reviewer']
    rid=plan['operation_id']
    row=a.named_prepare(who,plan)
    assert a.named_prepare(who,copy.deepcopy(plan))==row
    assert a.named_review(users['alias'],{'action':'inbox'})=={'reviews':[]}
    with pytest.raises(ProtectedError,match='review_not_found'):
        a.named_review(users['alias'],{'action':'review','review_id':rid})
    assert b.named_review(reviewer,{'action':'inbox'})['reviews']==[{'review_id':rid,'revision':1}]
    opened=b.named_review(reviewer,{'action':'review','review_id':rid})
    assert b.named_review(reviewer,{'action':'review','review_id':rid})==opened
    approved=decide(b,reviewer,opened)
    assert approved['state']=='approved' and decide(b,reviewer,opened)==approved
    with pytest.raises(ProtectedError,match='review_closed'):
        decide(b,reviewer,opened,'reject')
    def claim():
        return a.named_claim(rid,row['digest'],rid,0,'member',current_plan=plan)
    with pytest.raises(ProtectedError,match='named_audit_unconfirmed'):
        claim()
    flush(a,admin,home)
    with pytest.raises(ProtectedError):
        a.named_claim(rid,row['digest'],rid,0,'member',current_plan=dict(plan,command_template='different'))
    def attempt(_):
        try:
            return claim()['state']
        except ProtectedError as exc:
            return exc.code
    with ThreadPoolExecutor(2) as pool:
        assert set(pool.map(attempt,range(2)))=={'claimed','named_claim_refused'}
    assert a.named_review(who,{'action':'status','review_id':rid})['state']=='claimed'
    assert b.named_review(reviewer,{'action':'status','review_id':rid})['state']=='claimed'
    query={'action':'audit','from_ms':now-100,'to_ms':now+100,'limit':2}
    seen=[]
    page=a.named_review(users['auditor'],query)
    cursor=page['cursor']
    assert cursor and len(page['events'])==2
    while True:
        seen.extend(page['events'])
        if not page['cursor']: break
        page=a.named_review(users['auditor'],dict(query,cursor=page['cursor']))
    assert {'claimed','approved','prepared','refused'} <= {e['event'] for e in seen}
    assert [e['sequence'] for e in seen]==list(range(1,len(seen)+1))
    assert a.named_review(users['foreign'],query)=={'events':[],'cursor':None}
    with pytest.raises(ProtectedError,match='invalid_audit_cursor'):
        a.named_review(users['foreign'],dict(query,cursor=cursor))
    flush(a,admin,home)
    data=(home/'n2n/gait'/gait.TRAIL_FILE).read_text()
    assert row['digest'] in data and users['reviewer'] not in data and opened['confirmation'] not in data
    audience=a.manifest.audience if hasattr(a,'manifest') else [a.authority.installation_id,1]
    assert gait.named_head(home/'n2n/gait',audience)['sequence']>=len(seen)


def test_revision_reset_alias_and_revoke_while_review_is_open(setup):
    a,b,admin,u,plan,grants,home,now=setup
    rid=plan['operation_id']
    a.named_prepare(u['engineer'],plan)
    open_review=lambda:b.named_review(u['reviewer'],{'action':'review','review_id':rid})
    old=open_review()
    revised=dict(plan,parameters_sha256='9'*64)
    with pytest.raises(ProtectedError,match='revision_changed'):
        a.named_prepare(u['engineer'],revised)
    new=a.named_prepare(u['engineer'],revised,expected_revision=1)
    assert old['digest']!=new['digest']
    with pytest.raises(ProtectedError,match='revision_changed'):decide(b,u['reviewer'],old)
    fresh=open_review()
    a.administer(admin,'reset-password',name='reviewer',password=REPLACEMENT)
    with pytest.raises(ProtectedError,match='invalid_session'):decide(b,u['reviewer'],fresh)
    reset=b.authenticate('reviewer',REPLACEMENT)['cookie']
    assert b.named_review(reset,{'action':'inbox'})=={'reviews':[]}
    a.resource_policy(admin,{'action':'replace','revision':4,'bindings':grants[1:]})
    with pytest.raises(ProtectedError,match='resource_denied'):a.named_prepare(u['engineer'],revised)


def test_claim_unknown_never_replays_and_witness_detects_truncation(setup):
    from bgp.federation.certs import create_self_signed
    a,b,admin,u,plan,grants,home,now=setup
    rid=plan['operation_id']
    row=a.named_prepare(u['engineer'],plan)
    opened=b.named_review(u['reviewer'],{'action':'review','review_id':rid})
    decide(b,u['reviewer'],opened)
    flush(a,admin,home)
    a.named_claim(rid,row['digest'],rid,0,'member',current_plan=plan)
    mark=lambda status,key:a.named_effect_state(rid,row['digest'],'member',status,key*64)
    with pytest.raises(ProtectedError, match='named_audit_unconfirmed'):
        mark('possibly_sent','a')
    flush(a,admin,home)
    assert mark('possibly_sent','a')['state']=='possibly_sent'
    assert mark('unknown','b')['state']=='unknown'
    assert mark('unknown','b')['state']=='unknown'
    with pytest.raises(ProtectedError,match='effect_already_settled'):mark('possibly_sent','a')
    with pytest.raises(ProtectedError,match='named_claim_refused'):
        a.named_claim(rid,row['digest'],rid,0,'member',current_plan=plan)
    flush(a,admin,home)
    audience=a.manifest.audience if hasattr(a,'manifest') else [a.authority.installation_id,1]
    d=home/'n2n/gait'
    cert,key=create_self_signed('independent-audit-witness')
    sealed=named_checkpoint(d,audience,key.encode())
    assert verify_named_checkpoint(d,audience,sealed,cert.encode())==sealed['head']
    with pytest.raises(ProtectedError,match='untrusted_audit_checkpoint'):
        verify_named_checkpoint(d,audience,dict(sealed,head=dict(sealed['head'],sequence=1)),cert.encode())
    # A committed, consistent old prefix still fails the independently retained checkpoint.
    lines=(d/gait.TRAIL_FILE).read_text().splitlines(keepends=True)
    (d/gait.TRAIL_FILE).write_text(''.join(lines[:-1]))
    subprocess.run(['git','-C',str(d),'commit','-qam','simulate truncated replica'],check=True)
    with pytest.raises(ProtectedError,match='named_audit_checkpoint_missing'):
        verify_named_checkpoint(d,audience,sealed,cert.encode())
    assert not any(row['event'].startswith('named_') for row in a.events(admin))


def test_attestation_requires_root_manager_and_an_independent_operator(setup):
    a,b,admin,u,plan,grants,home,now=setup
    with pytest.raises(ProtectedError,match='independent_attestor_required'):
        a.attest_person(admin,'root',str(uuid.uuid4()))
    with pytest.raises(ProtectedError,match='policy_manager_required'):
        a.attest_person(u['engineer'],'reviewer',str(uuid.uuid4()))
    with pytest.raises(ProtectedError,match='person_binding_immutable'):
        a.attest_person(admin,'reviewer',str(uuid.uuid4()))


def test_older_custody_receipt_does_not_poison_other_reviews(setup):
    a,b,_,u,plan,_,_,_=setup
    who, reviewer = u['engineer'],u['reviewer']
    rid = plan['operation_id']
    first = a.named_prepare(who,plan)
    def legacy(tx):
        key = named_reviews.item(rid)
        old = tx.get(key)
        old.pop('request_attestor')
        tx.put(key,old)
        pending = tx.get(named_reviews.PENDING)
        pending[rid].pop('request_attestor')
        tx.put(named_reviews.PENDING,pending)
    a._named_tx(None,'effect',{'review_id':rid},legacy)
    next_id = str(uuid.uuid4())
    a.named_prepare(who,dict(plan,operation_id=next_id))
    assert b.named_review(reviewer,{'action':'inbox'})=={'reviews':[{'review_id':next_id,'revision':1}]}
    with pytest.raises(ProtectedError,match='review_not_found'):
        b.named_review(reviewer,{'action':'review','review_id':rid})
    assert a.named_review(who,{'action':'status','review_id':rid}) == first


def test_signed_presend_refusal_is_terminal_and_digest_bound(setup):
    a,b,_,u,plan,_,_,_=setup
    who, reviewer = u['engineer'],u['reviewer']
    row = a.named_prepare(who,plan)
    rid = plan['operation_id']
    opened = b.named_review(reviewer,{'action':'review','review_id':rid})
    decide(b,reviewer,opened)
    finish = lambda state,evidence: a.named_effect_state(rid,row['digest'],'member',state,evidence)
    refused = finish('refused','a'*64)
    assert refused['state']=='refused' and finish('refused','a'*64)==refused
    with pytest.raises(ProtectedError,match='effect_receipt_mismatch'):
        finish('refused','b'*64)
    with pytest.raises(ProtectedError,match='effect_already_settled'):
        finish('possibly_sent','a'*64)
    with pytest.raises(ProtectedError,match='named_claim_refused'):
        a.named_claim(rid,row['digest'],rid,0,'member',current_plan=plan)


def test_scoped_audit_positions_ignore_foreign_effects_and_denied_filters_stay_private(setup):
    a,_,admin,u,plan,_,home,now=setup
    # Insert otherwise valid matching events with interleaved resources, directly
    # at the private audit boundary to simulate already-classified operations.
    for name in ('dev-A','dev-B','dev-A','dev-B','dev-A'):
        op=str(uuid.uuid4())
        def add(tx):
            head=named_reviews.audit_head(tx)
            event={'previous':head['hash'],'sequence':head['sequence']+1,'audience':tx.audience,
                   'event':'fixture','actor':tx.subject(admin_hash),'at_ms':tx.now,'resources':[{'device':[name]}],'review_id':op}
            with pytest.raises(ProtectedError,match='invalid_audit_fields'):
                named_reviews.append_payload(tx,dict(event,private_future_field='private-canary'))
            named_reviews.append_payload(tx,event)
        from bgp.federation.local_accounts import digest
        admin_hash=digest(admin)
        a._named_tx(admin_hash,'test-event',{},add)
    query={'action':'audit','from_ms':now-5,'to_ms':now+5,'limit':1}
    result=a.named_review(u['auditor'],query)
    public=[]
    cursor_lengths=[]
    while True:
        public.extend(result['events'])
        if not result['cursor']:break
        cursor_lengths.append(len(result['cursor']))
        result=a.named_review(u['auditor'],dict(query,cursor=result['cursor']))
    assert [e['sequence'] for e in public]==[1,2,3] and len(set(cursor_lengths))==1
    assert 'private-canary' not in json.dumps(public)
    with pytest.raises(ProtectedError,match='resource_denied'):
        a.named_review(u['engineer'],query)
    flush(a,admin,home)
    trail=(home/'n2n/gait'/gait.TRAIL_FILE).read_text()
    assert 'audit_refused' in trail and 'from_ms' not in trail and 'private-canary' not in trail


def test_separate_executing_session_revoked_at_claim_or_send(setup):
    from bgp.federation.local_accounts import digest
    a,b,admin,users,plan,_,home,_=setup
    requester,reviewer=users['engineer'],users['reviewer']
    row=a.named_prepare(requester,plan)
    rid=plan['operation_id']
    decide(b,reviewer,b.named_review(reviewer,{'action':'review','review_id':rid}))
    flush(a,admin,home)
    owner=a if hasattr(a,'manifest') else a.authority
    session=a.authenticate('engineer',ENGINEER)
    owner.logout(session['cookie'],session['csrf_token'])
    with pytest.raises(ProtectedError):
        a.named_claim(rid,row['digest'],rid,0,'member',current_plan=plan,executing_session=digest(session['cookie']))
    fresh=a.authenticate('engineer',ENGINEER)
    a.named_claim(rid,row['digest'],rid,0,'member',current_plan=plan,executing_session=digest(fresh['cookie']))
    flush(a,admin,home)
    owner.logout(fresh['cookie'],fresh['csrf_token'])
    with pytest.raises(ProtectedError):
        a.named_effect_state(rid,row['digest'],'member','possibly_sent','c'*64,current_plan=plan,executing_session=digest(fresh['cookie']))
    assert a.named_review(requester,{'action':'status','review_id':rid})['state']=='claimed'


def test_audit_listing_stops_at_a_verified_floor_and_detects_a_forged_one(setup):
    # Spec 209 T035: once delivered pages below the floor are pruned, the audit listing
    # verifies the chain down to the floor's recorded hash and refuses a forged floor.
    from bgp.federation import named_retention
    from bgp.federation.protected_contract import encode
    a,b,admin,u,plan,_grants,home,now=setup
    for _ in range(6):   # at least one full page of named audit events
        p=dict(plan,operation_id=str(uuid.uuid4()))
        a.named_prepare(u['engineer'],p)
        decide(b,u['reviewer'],b.named_review(u['reviewer'],{'action':'review','review_id':p['operation_id']}),'reject')
    flush(a,admin,home)
    group=hasattr(a,'manifest')
    store=a.authority.store if group else None
    sweep=(lambda: named_retention.group_floor(a.authority,now+1,500,now)) if group else (
        lambda: named_retention.local_sweep(a.authority,now+1,500,now))
    assert sweep()>0
    query={'action':'audit','from_ms':now-100,'to_ms':now+100,'limit':32}
    assert a.named_review(u['auditor'],query)['events'] is not None
    forged={'sequence':named_reviews.PAGE,'hash':'f'*64}
    if group:
        _,revision=store.read(named_reviews.AUDIT_FLOOR)
        store.txn([(named_reviews.AUDIT_FLOOR,'revision',revision)],[(named_reviews.AUDIT_FLOOR,forged,None)])
    else:
        with a.authority.locked() as db:
            db.execute('UPDATE named_review_data SET value=? WHERE key=?',(encode(forged),named_reviews.AUDIT_FLOOR))
    with pytest.raises(ProtectedError,match='named_audit_corrupt'):
        a.named_review(u['auditor'],dict(query,limit=32))
