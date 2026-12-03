from concurrent.futures import ThreadPoolExecutor
import uuid

import pytest
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from test_ha_group_identity_202 import cluster, OWNER, ENGINEER, REPLACEMENT


@pytest.fixture(params=('standalone','ha'))
def authority(request, tmp_path):
    if request.param == 'ha':
        return cluster()[2][0]
    return OwnerAuthority(tmp_path/'identity', str(uuid.uuid4()))


def test_single_seed_two_person_nomination_last_manager_and_revision(authority):
    a = authority.local
    first = a.bootstrap('first','Same',OWNER)
    cookie = a.authenticate('first',OWNER)['cookie']
    def seed(_):
        try:
            return a.resource_policy(cookie, {'action':'seed','revision':0})['revision']
        except ProtectedError as exc:
            return exc.code
    with ThreadPoolExecutor(2) as pool:
        assert set(pool.map(seed, range(2))) == {1,'policy_revision_changed'}
    peer = a.administer(cookie,'add',name='peer',display='Same',password=ENGINEER,admin=True)
    peer_cookie = a.authenticate('peer',ENGINEER)['cookie']
    for action in ({'action':'read'}, {'action':'replace','bindings':[],'revision':1}):
        with pytest.raises(ProtectedError,match='policy_manager_required'):
            a.resource_policy(peer_cookie, action)
    with pytest.raises(ProtectedError,match='remove_policy_manager_first'):
        a.administer(peer_cookie,'disable',name='first')
    with pytest.raises(ProtectedError,match='last_policy_administrator'):
        a.resource_policy(cookie,{'action':'remove','revision':1,'target':first['subject']})
    a.resource_policy(cookie,{'action':'nominate','revision':1,'target':peer['subject']})
    with pytest.raises(ProtectedError,match='policy_nomination_required'):
        a.resource_policy(cookie,{'action':'accept','revision':2})
    assert a.resource_policy(peer_cookie,{'action':'accept','revision':2})['revision']==3
    updated = a.resource_policy(peer_cookie,{'action':'remove','revision':3,'target':first['subject']})
    assert updated['managers']==[peer['subject']] and not updated['bindings']
    with pytest.raises(ProtectedError,match='policy_manager_required'):
        a.resource_policy(cookie,{'action':'replace','revision':4,'bindings':[]})
    assert a.resource_policy(peer_cookie,{'action':'replace','revision':4,'bindings':[]})['revision']==5


def test_custodian_restores_identity_only_and_needs_explicit_policy_recovery(authority):
    a = authority.local
    a.bootstrap('first','Admin',OWNER)
    cookie = a.authenticate('first',OWNER)['cookie']
    a.resource_policy(cookie,{'action':'seed','revision':0})
    factor = a.administer(cookie,'enroll-custodian',name='custodian')['factor']
    a.administer(cookie,'restrict')
    grant = a.open_recovery('custodian',factor,'loss of access')['grant']
    a.restore(grant,'first',REPLACEMENT)
    recovered = a.authenticate('first',REPLACEMENT)['cookie']
    a.administer(recovered,'allow')
    with pytest.raises(ProtectedError,match='recovery_session_restricted'):
        a.resource_policy(recovered,{'action':'restore','revision':2})
    normal = a.authenticate('first',REPLACEMENT)['cookie']
    with pytest.raises(ProtectedError,match='policy_manager_required'):
        a.resource_policy(normal,{'action':'read'})
    assert a.resource_policy(normal,{'action':'restore','revision':2})['revision']==3


def test_scoped_delegate_can_only_assign_current_scope_and_sees_no_hidden_grants(authority):
    a = authority.local
    admin = a.bootstrap('first','Admin',OWNER)
    root = a.authenticate('first',OWNER)['cookie']
    reader = a.administer(root,'add',name='reader',display='Same',password=ENGINEER)
    delegate = a.administer(root,'add',name='delegate',display='Same',password=REPLACEMENT)
    cookie = a.authenticate('delegate',REPLACEMENT)['cookie']
    a.resource_policy(root,{'action':'seed','revision':0})
    def grant(subject, role, actions, site):
        return {'subject':{'account':subject},'role':role,'actions':actions,'scope':{'site':[site],'other':'*'},
                'effect':'allow','from_ms':0,'until_ms':2**53-1}
    delegation = grant(delegate['subject'],'Administrator',['administer','diagnose'],'site-1')
    hidden = grant(reader['subject'],'Viewer',['read'],'site-2')
    a.resource_policy(root,{'action':'replace','revision':1,'bindings':[delegation,hidden]})
    filtered = a.resource_policy(cookie,{'action':'read'})
    assert not filtered['bindings'] and not filtered['managers']
    allowed = grant(reader['subject'],'Viewer',['diagnose'],'site-1')
    for invalid in (dict(allowed, actions=['read']), dict(allowed, subject={'account':delegate['subject']}),
                    dict(allowed, scope={'other':'*'}), dict(allowed, subject={'account':admin['subject']}),
                    dict(allowed, effect='deny'), grant(reader['subject'],'Administrator',['administer'],'site-1')):
        with pytest.raises(ProtectedError,match='outside_delegated_policy_scope'):
            a.resource_policy(cookie,{'action':'replace','revision':2,'bindings':[invalid]})
    assert a.resource_policy(cookie,{'action':'replace','revision':2,'bindings':[allowed]})['bindings']==[allowed]
    assert a.resource_policy(root,{'action':'read'})['bindings']==[delegation,hidden,allowed]
    deny = dict(delegation, actions=['diagnose'], effect='deny')
    a.resource_policy(root,{'action':'replace','revision':3,'bindings':[delegation,hidden,deny]})
    with pytest.raises(ProtectedError,match='outside_delegated_policy_scope'):
        a.resource_policy(cookie,{'action':'replace','revision':4,'bindings':[allowed]})


def test_legacy_ticket_upgrade_preserves_owner_subject_without_resource_grants(tmp_path):
    old=OwnerAuthority(tmp_path/'border',str(uuid.uuid4()))
    principal=old.init('Original administrator')
    ticket=old.ticket()
    with pytest.raises(ProtectedError):
        old.local.bootstrap('admin','Original administrator',OWNER,legacy_ticket='unbound')
    assert old.local.bootstrap('admin','Original administrator',OWNER,legacy_ticket=ticket)==principal
    cookie=old.local.authenticate('admin',OWNER)['cookie']
    assert old.local.resource_enabled() is False
    policy=old.local.resource_policy(cookie,{'action':'seed','revision':0})
    assert policy['managers']==[principal['subject']] and policy['bindings']==[]
    assert old.local.resource_decision(cookie,'execute',[{'tool':['sample']}])['allowed'] is False
    with pytest.raises(ProtectedError):
        old.local.bootstrap('another','Another administrator',ENGINEER,legacy_ticket=ticket)


def test_scoped_administration_respects_disjoint_sites_but_intersecting_tags_and_future_denies():
    from bgp.federation.policy_management import edit, EMPTY
    root, actor, target = (str(uuid.uuid4()) for _ in range(3))
    principal = {'subject':actor,'roles':['engineer']}
    authority = {'subject':{'account':actor},'role':'Administrator','actions':['administer','diagnose'],
                 'scope':{'other':'*'},'effect':'allow','from_ms':0,'until_ms':100}
    allowed = dict(authority,subject={'account':target},actions=['diagnose'],role='Viewer',
                   scope={'site':['a'],'other':'*'})
    def change(deny, requested):
        policy = dict(EMPTY, revision=10, managers=[root], bindings=[authority,deny])
        return edit(policy,principal,None,{},20,{'action':'replace','revision':10,'bindings':requested})
    denied_b = dict(authority,effect='deny',scope={'site':['b'],'other':'*'})
    assert change(denied_b,[allowed])[0]['bindings'][-1] == allowed
    assert change(denied_b,[])[0]['revision'] == 10
    for requested, deny in (
        (allowed,dict(denied_b,scope=allowed['scope'],from_ms=50)),
        (dict(allowed,scope={'tag':['blue'],'other':'*'}),dict(denied_b,scope={'tag':['red'],'other':'*'})),
        (dict(allowed,scope={'device_group':['one'],'other':'*'}),
         dict(denied_b,scope={'device_group':['two'],'other':'*'})),
    ):
        with pytest.raises(ProtectedError,match='outside_delegated_policy_scope'):
            change(deny,[requested])
    with pytest.raises(ProtectedError,match='policy_manager_required'):
        change(dict(authority,effect='deny'),[])
