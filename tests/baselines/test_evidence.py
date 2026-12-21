import json
from concurrent.futures import ThreadPoolExecutor
import pytest

from baselines.evidence import (Adapter, Broker, Budget, Evidence, configuration, ownership,
                                route_adapter, resource, validate)
from baselines.schema import Error
from samples import observation, EDGE, NOW


def test_only_safe_reusable_configuration_is_returned():
    lines = 'ip ssh version 2\nusername admin secret MARKER\nntp server 192.0.2.1\nno ip http server'
    result = configuration(lines, observation(), complete=True)
    assert result['facts'] == {'ssh.version': 2, 'ntp.servers': ['192.0.2.1'], 'http.enabled': False}
    assert 'MARKER' not in json.dumps(result)
    assert not configuration(lines+'\n--More--', observation(), complete=True)['complete']
    assert not configuration(lines+'\nip ssh version 1', observation(), complete=True)['complete']
    assert not configuration('ip ssh version 2', observation(), complete=False)['complete']


@pytest.mark.parametrize('change', [dict(resource='wrong'), dict(tenant='red'), dict(complete=1),
                                    dict(complete=False), dict(paginated=True), dict(truncated=True),
                                    dict(observed_ms=NOW+1), dict(observed_ms=NOW-900001),
                                    dict(observed_ms=True), dict(facts={'password': 'X'}),
                                    dict(kind='inventory'), dict(source='invalid?')])
def test_no_unscoped_evidence(change):
    e = Evidence(EDGE, [observation(**change)], NOW)
    assert e.read('configuration', 'ssh.version')['state'] != 'known'


def test_no_inference_from_omission_or_conflict():
    assert Evidence(EDGE, [observation({})], NOW).read('configuration','ssh.version')['state'] == 'unknown'
    known = observation({}, covered=['ssh.version'])
    assert Evidence(EDGE, [known], NOW).read('configuration','ssh.version')['state'] == 'absent'
    a, b = observation(), observation({'ssh.version': 1}, id='second')
    assert Evidence(EDGE, [a,b], NOW).read('configuration','ssh.version')['state'] == 'conflict'
    assert Evidence(EDGE, [a,dict(b, observed_ms=NOW, complete=False)], NOW).read('configuration','ssh.version')['state'] == 'unknown'
    with pytest.raises(Error):
        resource(dict(EDGE, role='bad role'))


def inventory_adapter(replies, granted, calls, budget=None):
    def build(res, params):
        assert not params
        return {'name': res['id']}
    def invoke(server, tool, args):
        calls.append((server, tool, args))
        assert b.used['calls'] == 1 and b.used['devices'] == 1
        return replies.pop(0)
    def authorize(actor, tenant, target, server, tool, args):
        assert actor=='engineer' and server=='netbox' and tool=='devices'
        return granted() and tenant=='blue' and target==args['name']=='edge'
    b = budget or Budget()
    provider = Adapter('netbox', 'devices', 'inventory', build, lambda result, *_: result)
    return Broker('engineer', {'inventory':provider}, authorize, invoke, b, lambda: NOW)


def test_authorization_precedes_budget_and_every_cache_hit():
    rights = [False]
    calls = []
    broker = inventory_adapter([observation(kind='inventory')], lambda: rights[0], calls)
    with pytest.raises(Error, match='denied'):
        broker.request(EDGE, 'inventory', {})
    assert not calls
    rights[0] = True
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda _: broker.request(EDGE, 'inventory', {}), range(6)))
    assert all(r['complete'] for r in rows) and len(calls)==1
    assert broker.budget.used['cache_hits']==5
    rows[0]['facts'].clear()
    assert broker.request(EDGE, 'inventory', {})['facts']
    rights[0] = False
    with pytest.raises(Error, match='denied'):
        broker.request(EDGE, 'inventory', {})
    assert len(calls)==1


@pytest.mark.parametrize('limit', ['calls', 'devices', 'units'])
def test_reserve_before_dispatch_and_no_fallback(limit):
    calls=[]
    broker = inventory_adapter([], lambda: True, calls, Budget(**{limit:0}))
    with pytest.raises(Error, match='budget'):
        broker.request(EDGE, 'inventory', {})
    with pytest.raises(Error, match='unsupported'):
        broker.request(EDGE, 'shell', {})
    assert not calls


def test_no_retry_on_unknown_cross_context_or_cancellation():
    for items in ([], [observation(kind='inventory', tenant='red')], [observation(kind='inventory', resource='other')]):
        calls = []
        broker = inventory_adapter(items, lambda: True, calls)
        for _ in range(2):
            with pytest.raises(Error):
                broker.request(EDGE, 'inventory', {})
        assert len(calls)==1


def test_withdrawal_during_call_withholds_results():
    grants=iter((True,False))
    broker = inventory_adapter([observation(kind='inventory')], lambda: next(grants), [])
    with pytest.raises(Error, match='denied'):
        broker.request(EDGE, 'inventory', {})


def test_owner_needs_unique_authorized_match():
    assert ownership(['fw-a','fw-b']) == {'state':'ambiguous','needs':'next_hop_owner'}
    assert ownership([])['state']=='unknown'
    assert ownership(['fw-a','fw-a'])['resource']=='fw-a'


def route_reply():
    from reachability.route_evidence import Invocation, Capture, reconcile
    call=Invocation('a'*32, 'blue', 'edge', 'iosxe', 'show ip route vrf BLUE 192.0.2.10', NOW-10, '25.2')
    raw=('Routing Table: BLUE\nRouting entry for 192.0.2.10/32\n  Known via "static", distance 1, metric 0\n'
         '  Routing Descriptor Blocks:\n  * 198.51.100.1, via GigabitEthernet0/1\n'
         '      Route metric is 0, traffic share count is 1\n')
    parsed={'entry':{'192.0.2.10/32':{'ip':'192.0.2.10','mask':'32','known_via':'static','metric':'0',
                                        'distance':'1','paths':{0:{'metric':'0','share_count':'1'}}}}}
    return {'status':'completed','attempts_made':1,'evidence':reconcile(call,parsed,Capture(call,raw),now_ms=NOW)}


def test_managed_route_broker_retains_exact_question_and_no_second_read():
    calls=[]
    def run(server,tool,args):
        calls.append([server,tool,args])
        return route_reply()
    broker=Broker('me',{'route':route_adapter()}, lambda *_:True, run, Budget(), lambda:NOW)
    params={'vrf':'BLUE','destination':'192.0.2.10'}
    result=broker.request(EDGE,'route',params)
    assert result['kind']=='route_lookup' and result['facts']['next_hops']==['198.51.100.1']
    assert result['lookup']['quality']=='recovered'
    assert not result['complete'] and result['selector']==params
    assert Evidence(EDGE,[result],NOW).read('configuration','next_hops')['state']=='unknown'
    assert broker.request(EDGE,'route',params)==result
    assert calls==[['pyats-mcp','pyats_run_show_command',{'device_name':'edge','output_mode':'route_evidence',
                    'retries':1,'timeout':30,'command':'show ip route vrf BLUE 192.0.2.10'}]]
    for bad in (dict(params, command='anything'),dict(params,vrf='a | more'),dict(params,destination='1.2.3.999')):
        with pytest.raises(Error):
            broker.request(EDGE,'route',bad)
    assert len(calls)==1


def test_budget_scope_cannot_be_forged():
    with pytest.raises(Error):
        validate(observation(complete=True, raw='ignored'))
    with pytest.raises(Error):
        Budget(calls=True)


@pytest.mark.parametrize('lines', [
    'banner motd ^C\nip ssh version 2\n^C',
    'interface GigabitEthernet1\n ip ssh version 2',
    'ip ssh version 2\nntp server vrf B 192.0.2.1',
    'ip ssh version 2\n% Invalid input detected at marker',
    'ip ssh version 2\nno ip ssh version 2',
    'ip ssh version 2\nmacro name arbitrary\nip ssh version 1\n@'
])
def test_ambiguous_ios_input_does_not_establish_compliance(lines):
    row = configuration(lines, observation(), complete=True)
    assert Evidence(EDGE,[row],NOW).read('configuration','ssh.version')['state']=='unknown'


def test_unsupported_fields_and_empty_raw_text_cannot_prove_absence():
    for raw,key in (('ip ssh version 2','firewall.policy'),('','ssh.version'),('!','ssh.version')):
        row=configuration(raw,observation(covered=[key]),complete=True)
        assert Evidence(EDGE,[row],NOW).read('configuration',key)['state']=='unknown'


def test_duplicate_evidence_ids_require_type_preserving_equality():
    rows=[observation({'ssh.version':True}),observation({'ssh.version':1})]
    rows.append(observation(id='new',observed_ms=NOW))
    assert Evidence(EDGE,rows,NOW).read('configuration','ssh.version')['state']=='unknown'
    assert Evidence(EDGE,[observation(),observation(kind=[])],NOW).read('configuration','ssh.version')['state']=='unknown'
