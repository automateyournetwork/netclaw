"""Broker contracts exercised at the provider boundary, including the negative cases."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import threading
import time

import pytest

from reachability.evidence_broker import Broker, Denied, Receipt, Journal
from reachability.evidence_contract import demand, profile, ObservationError

NOW = 1800000000000
FLOW = dict(source='192.0.2.12', destination='203.0.113.51', protocol='tcp', destination_port=443)
REF = dict(FLOW, source='192.0.2.14')
FORWARD = dict(prefix='203.0.113.0/24', disposition='via', protocol='static',
               paths=[dict(next_hop='198.51.100.1', interface='GigabitEthernet2')])
RETURN = dict(prefix='192.0.2.0/24', disposition='connected', protocol='connected',
              paths=[dict(next_hop=None, interface='GigabitEthernet1')])


def entry(platform='iosxe', controls=None, **kw):
    return dict(platform=platform, context='edge', controls=controls or [], **kw)


def settings(**changes):
    return {**dict(schema=1, id='alpha', subject='alice', tenant='acme', vrf='BLUE',
                   expires_ms=NOW+300000, entry='edge', mode='adaptive', flows=[FLOW],
                   limits=dict(devices=3, commands=10, tools=20, seconds=10, age_ms=60000, tokens=24000),
                   resources={'edge':entry()}, bindings=[], archive=[]), **changes}


def bind(doc, cap='route.lookup', device='edge', provider='operational', **options):
    item = dict(resource=device, capability=cap, integration=provider,
                tool='read_fact', adapter='fact', commands=1, tools=1)
    doc['bindings'].append({**item, **options})
    return doc['bindings'][-1]


def value(q, fact=FORWARD, now=NOW, **changes):
    return {**dict(query=deepcopy(q), integration='operational', tool='read_fact',
                   capture='obs1', observed_ms=now, classification='operational',
                   quality='complete', fact=deepcopy(fact)), **changes}


def archive(doc, cap, fact, *, device='edge', flow=FLOW, direction='forward',
            selectors=None, provider='operational', **changes):
    if not any(r['resource']==device and r['capability']==cap for r in doc['bindings']):
        bind(doc, cap, device, provider, adapter='archive', commands=0)
    q = demand(doc, device, cap, flow, direction, selectors or {})
    observation = value(q, fact, **dict({'integration':provider, 'capture':'s'+str(len(doc['archive']))}, **changes))
    doc['archive'].append(observation)
    return observation


def runtime(doc, *, invoke=None, authorize=None, clock=None, journal=None):
    return Broker(doc, 'alice', authorize=authorize or (lambda *args: True),
                  invoke=invoke, clock=clock or (lambda:NOW), journal=journal)


def test_coalesce_across_threads_and_check_grant_on_each_hit():
    doc = settings()
    bind(doc)
    calls, accepted = [], [True]
    def call(binding, q, remaining):
        assert engine.budget.commands == engine.budget.tool_calls == 1
        calls.append(q)
        time.sleep(.02)
        return Receipt(value(q), commands=1, tools=1)

    engine = runtime(doc, invoke=call, authorize=lambda subject, binding, q: accepted[0])
    query = demand(doc, 'edge','route.lookup', FLOW)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(engine.request, [query]*4))
    rows[0]['fact']['paths'].clear()
    assert rows[1]['fact']==FORWARD and len(calls)==1
    assert engine.stats['cache_hits']==3 and engine.budget.device_queries==1
    accepted[0] = False
    with pytest.raises(Denied, match='evidence_denied'):
        engine.request(query)
    assert len(calls)==1


def test_replay_has_no_transport_or_credential_fallback():
    doc = settings(mode='replay')
    bind(doc)
    row = archive(doc,'route.lookup',FORWARD)
    engine = runtime(doc, invoke=lambda *a: pytest.fail('replay dispatch'))
    assert engine.request(row['query'])['fact']==FORWARD
    assert engine.stats['archive_hits']==1 and engine.budget.tool_calls==0
    with pytest.raises(Denied, match='unavailable'):
        engine.request(demand(doc,'edge','route.lookup',FLOW,'return'))
    assert engine.budget.device_queries==0


def test_scope_before_use_and_after_return():
    doc=settings()
    bind(doc)
    query=demand(doc,'edge','route.lookup',FLOW)
    for changes in ({'tenant':'other'}, {'context':'other'}, {'vrf':'elsewhere'}, {'flow':REF},
                    {'resource':'other'}, {'command':'show version'}, {'selectors':{'path':'/tmp'}}):
        with pytest.raises((Denied,ObservationError)):
            runtime(doc,invoke=lambda *a:pytest.fail('forbidden dispatch')).request({**query,**changes})
    for changes in ({'subject':'other'}, {'expires_ms':NOW}, {'schema':True}):
        with pytest.raises((Denied,ObservationError)):
            runtime({**doc,**changes})
    current=[True]
    def revoked(binding,q,remaining):
        current[0]=False
        return Receipt(value(q), 1, 1)
    denied=runtime(doc,authorize=lambda *a:current[0],invoke=revoked)
    with pytest.raises(Denied,match='evidence_denied'):
        denied.request(query)
    assert denied.budget.commands==1 and not denied.cache


def test_cache_age_refresh_and_conflict():
    doc=settings()
    bind(doc)
    row=archive(doc,'route.lookup',FORWARD)
    clock=[NOW]
    def fetch(binding,q,remaining):
        return Receipt(value(q,now=clock[0],capture='fresh'),1,1)
    broker=runtime(doc,invoke=fetch,clock=lambda:clock[0])
    assert broker.request(row['query'])['capture']=='s0'
    clock[0]+=60001
    assert broker.request(row['query'])['capture']=='fresh'
    assert broker.budget.commands==1
    archive(doc,'route.lookup',dict(FORWARD,protocol='ospf'))
    with pytest.raises(Denied,match='conflict'):
        runtime(doc,invoke=fetch).request(row['query'])


@pytest.mark.parametrize('dimension', ['commands', 'devices', 'tools'])
def test_refuse_before_dispatch(dimension):
    doc=settings()
    doc['limits'][dimension]=0
    bind(doc)
    broker=runtime(doc, invoke=lambda *a:pytest.fail('over budget'))
    with pytest.raises(Denied, match='budget'):
        broker.request(demand(doc,'edge','route.lookup',FLOW))
    assert not broker.budget.commands and not broker.budget.tool_calls


def test_unknown_worker_is_charged_and_cannot_replay_after_restart(tmp_path):
    tmp_path.chmod(0o700)
    doc=settings()
    bind(doc, commands=2, tools=3)
    query=demand(doc,'edge','route.lookup',FLOW)
    seen=[]
    def failed(binding,q,remaining):
        seen.append(q)
        raise RuntimeError('SECRET must not escape')
    def start():
        return runtime(doc, invoke=failed, journal=Journal(tmp_path.resolve()/'requests.db'))
    broker=start()
    with pytest.raises(Denied,match='unknown') as caught:
        broker.request(query)
    assert 'SECRET' not in str(caught.value) and len(seen)==1
    assert broker.budget.commands==2 and broker.budget.tool_calls==3
    with pytest.raises(Denied,match='unknown'):
        start().request(query)
    assert len(seen)==1 and (tmp_path/'requests.db').stat().st_mode & 0o077 == 0


def test_overspend_or_bad_evidence_cannot_be_returned():
    doc=settings()
    bind(doc)
    q=demand(doc,'edge','route.lookup',FLOW)
    for response in [Receipt(value(q),2,1), Receipt(value(q, integration='other'),1,1),
                     Receipt(value({**q, 'tenant':'other'}),1,1), Receipt(value(q,now=NOW+1),1,1),
                     Receipt(value(q,fact={**FORWARD,'password':'hidden'}),1,1),
                     Receipt(value(q,dict(FORWARD,prefix='192.0.2.0/24')),1,1),
                     Receipt(value(q,quality='unexpected'),1,1), Receipt(value(q),True,1)]:
        broker=runtime(doc,invoke=lambda *a:response)
        with pytest.raises(Denied):
            broker.request(q)
        assert not broker.cache and broker.budget.commands==1


def test_unreturned_dispatch_cannot_issue_more_calls():
    doc=settings()
    doc['limits']['seconds']=1
    bind(doc)
    release=threading.Event()
    def stall(*args):
        release.wait(4)
        return Receipt(value(args[1]),1,1)
    broker=runtime(doc,invoke=stall)
    then=time.monotonic()
    try:
        with pytest.raises(Denied,match='unknown'):
            broker.request(demand(doc,'edge','route.lookup',FLOW))
        assert time.monotonic()-then<2 and broker.stats['unknown']==1
        with pytest.raises(Denied):
            broker.request(demand(doc,'edge','route.lookup',FLOW,'return'))
    finally:
        release.set()


@pytest.mark.parametrize('changes', [{'commands':-1}, {'tools':0}, {'adapter':'shell'}, {'tool':'configure'},
                                     {'capability':'traffic.generate'}, {'extra':'grant'}])
def test_profile_rejects_unreviewed_dispatch(changes):
    doc=settings()
    bind(doc,**changes)
    with pytest.raises(ObservationError):
        profile(doc)


def test_large_private_directory_only_selected_read_is_charged():
    directory = {'r'+str(i):entry() for i in range(300)}
    doc = settings(entry='r28', resources=directory)
    for name in directory:
        bind(doc, device=name)
    doc['limits'].update(devices=1, tools=1, commands=1)
    touched = []
    def dispatch(binding, query, seconds):
        touched.append(binding['resource'])
        return Receipt(value(query),1,1)
    broker = runtime(doc,invoke=dispatch)
    row = broker.request(demand(doc, 'r28','route.lookup',FLOW))
    assert row['fact']==FORWARD and touched==['r28']
    with pytest.raises(Denied,match='budget'):
        broker.request(demand(doc, 'r29','route.lookup',FLOW))
    assert touched==['r28']


def test_disclosure_rechecks_every_used_capture_even_after_refresh():
    doc = settings()
    bind(doc)
    clock = [NOW]
    row = archive(doc,'route.lookup',FORWARD)
    broker = runtime(doc,clock=lambda:clock[0],
        invoke=lambda b,q,s: Receipt(value(q,now=clock[0],capture='refresh'),1,1))
    broker.request(row['query'])
    clock[0] += 60001
    broker.request(row['query'])
    with pytest.raises(Denied,match='expired'):
        broker.verify_disclosure()
