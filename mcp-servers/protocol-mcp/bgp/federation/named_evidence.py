"""Signed, single-use named evidence reads for standalone R17 installations."""
from __future__ import annotations

import asyncio
import re
import threading
import uuid
from pathlib import Path

from . import named_change_wire as journal, named_integration_read as link, protected_contract as c
from .named_delegation import enabled

REQUEST = 'netclaw.named.evidence-read.v1'
PERMIT = 'netclaw.named.evidence-permit.v1'
RESULT = 'netclaw.named.evidence-result.v1'
SCHEMAS = (REQUEST,PERMIT,RESULT)
ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}')
MAX_MS = 60000
_LOCK = threading.Lock()


def validate(schema,p):
    if schema==REQUEST:
        c.exact(p,'operation_id subject revision border member profile profile_sha256 binding_sha256 query '
                  'issued_ms expires_ms')
        c.uuid_field(p['subject'])
        c.validate_binding(p['member'],'member')
        c.validate_binding(p['border'],'border')
        c.require(type(p['revision']) is int and 0 <= p['revision'] < 2**53)
        c.timestamp(p['issued_ms'])
        c.timestamp(p['expires_ms'])
        c.require(0 < p['expires_ms']-p['issued_ms'] <= MAX_MS)
        c.require(isinstance(p['profile'],str) and ID.fullmatch(p['profile']))
        for name in ('binding_sha256','profile_sha256'):
            c.digest_field(p[name])
        c.exact(p['query'],'tenant vrf context resource capability flow direction selectors')
        c.require(len(c.encode(p['query']))<=4096)
    elif schema==PERMIT:
        c.exact(p,'operation_id assertion_sha256 claim_id expires_ms')
        c.uuid_field(p['claim_id'])
        c.timestamp(p['expires_ms'])
        c.digest_field(p['assertion_sha256'])
    else:
        c.require(schema==RESULT)
        c.exact(p,'operation_id assertion_sha256 item commands tools')
        c.digest_field(p['assertion_sha256'])
        c.require(type(p['commands']) is int and 0<=p['commands']<=200
                  and type(p['tools']) is int and 1<=p['tools']<=256)
        c.require(isinstance(p['item'],dict) and len(c.encode(p['item']))<=12288)
    c.uuid_field(p['operation_id'])


def wait(loop,coroutine,seconds):
    future=asyncio.run_coroutine_threadsafe(coroutine,loop)
    try:
        return future.result(max(0,seconds))
    except Exception:
        future.cancel()
        raise c.ProtectedError('evidence_result_unknown',409) from None


def claim(service,channel,params):
    """Back-channel admission after tool discovery and just before the read."""
    c.require(enabled(service,'border'),'method_refused',404)
    c.exact(params,'operation_id assertion_sha256 claim_id')
    c.uuid_field(params['operation_id'])
    c.uuid_field(params['claim_id'])
    c.digest_field(params['assertion_sha256'])
    op=params['operation_id']
    with _LOCK:
        active=getattr(service,'_evidence_claims',{}).get(op)
        c.require(active and active['digest']==params['assertion_sha256'] and not active['used'],
                  'evidence_claim_refused',403)
        packet=active['packet']
        service._channel(channel,packet['member'])
        active['used']=True
    c.require(active['current']() and service.now()<packet['expires_ms'],'evidence_claim_refused',403)
    permit=service.signer(PERMIT,dict(params,expires_ms=min(packet['expires_ms'],service.now()+3000)))
    active['granted']=True
    return permit


async def send(service,access,b,q,seconds):
    transport=link.StandaloneLink(service)
    member=transport.binding(b['member'])
    start=service.now()
    op=str(uuid.uuid4())
    packet=dict(operation_id=op,subject=access.actor,revision=access.revision,border=service.identity,member=member,
                profile=access.doc['id'],profile_sha256=access.revision_hash,binding_sha256=c.sha256(b),query=q,
                issued_ms=start,expires_ms=min(start+min(MAX_MS,int(seconds*1000)),access.expires))
    assertion=transport.sign(REQUEST,packet)
    active=dict(digest=c.sha256(assertion),packet=packet,used=False,current=lambda:access.allowed(access.actor,b,q))
    with _LOCK:
        if not hasattr(service,'_evidence_claims'):
            service._evidence_claims={}
        service._evidence_claims[op]=active
    try:
        reply=await transport.send(member,'execution/named-evidence',{'assertion':assertion})
        cert=await transport.certificate(member)
        c.require(active.get('granted') and service.now()<packet['expires_ms'] and transport.binding(b['member'])==member
                  and c.key_id(cert)==member['key_id'],'evidence_result_refused',403)
        result=c.verify(reply,cert,RESULT)
        c.require(result['operation_id']==op and result['assertion_sha256']==active['digest'],
                  'evidence_result_refused',403)
        return access.engine.broker.Receipt(result['item'],result['commands'],result['tools'])
    finally:
        with _LOCK:
            service._evidence_claims.pop(op,None)


async def _permission(ops,channel,signed,packet):
    params=dict(operation_id=packet['operation_id'],assertion_sha256=c.sha256(signed),claim_id=str(uuid.uuid4()))
    result=await channel.call('execution/named-evidence-claim',params)
    permit=c.verify(result,ops._trust(packet['border']),PERMIT)
    c.require(ops.now()<permit['expires_ms']<=packet['expires_ms'] and all(permit[k]==v for k,v in params.items()),
              'evidence_permit_refused',403)
    return permit['expires_ms']


def _member(ops,channel,params,loop):
    from . import named_reachability as named
    from .protected_owner import private_file

    c.require(enabled(ops,'member'),'method_refused',404)
    signed,packet=link._verified(ops,channel,params,REQUEST)
    state=Path(ops.named_state_dir)
    # Contract selection is bound by the signed request and a separate pinned
    # profile, with distinct R17 effects and installation roots for each domain.
    resource=packet['query']['direction']=='resource'
    folder=state/('baseline-evidence' if resource else 'reachability')
    engine=named.Engine(folder,packet['profile'],resource=resource)
    doc=engine.doc
    c.require(doc['subject']==packet['subject'] and engine.revision==packet['profile_sha256']
              and doc['mode']=='adaptive' and packet['expires_ms']<=doc['expires_ms'],'member_read_refused',403)
    q=engine.contract.check_demand(doc,packet['query'])
    matches=[b for b in doc['bindings'] if c.sha256(b)==packet['binding_sha256']]
    c.require(len(matches)==1,'member_read_refused',403)
    b=matches[0]
    c.require(b['resource']==q['resource'] and b['capability']==q['capability']
              and b.get('member')==ops.identity['member_id'] and b['adapter']!='archive','member_read_refused',403)
    effect=named.scope(packet['border']['installation_id'],doc,b)
    client=engine.runtime.Dispatcher(doc,folder,contract=engine.contract)
    policy=state/'named-device-policy.json'
    def check():
        ops._channel(channel,packet['border'])
        cfg=c.decode(private_file(policy,60*1024))
        c.exact(cfg,'schema border bindings')
        c.require(enabled(ops,'member') and type(cfg['schema']) is int and cfg['schema']==1
                  and cfg['border']==packet['border'] and ops.now()<packet['expires_ms']
                  and client.current() and engine.current()
                  and named.explicit(cfg['bindings'],doc['subject'],'read',effect,ops.now(),machine=True),
                  'member_read_refused',403)
    check()
    c.require(journal.register(ops,'evidence',signed),'evidence_already_attempted',409)
    audit=dict(integration=b['integration'],request_sha256=c.sha256(q))
    link._audit(ops,packet,b['tool'],phase='reserved',**audit)
    def authorize():
        check()
        seconds=(packet['expires_ms']-ops.now())/1000
        deadline=wait(loop,_permission(ops,channel,signed,packet),seconds)
        check()
        return ops.now()<deadline
    receipt=client.dispatch(b,q,(packet['expires_ms']-ops.now())/1000,authorize)
    check()
    result=ops.signer(RESULT,dict(operation_id=packet['operation_id'],assertion_sha256=c.sha256(signed),
                                  item=receipt.item,commands=receipt.commands,tools=receipt.tools))
    link._audit(ops,packet,b['tool'],phase='observed',result_sha256=c.sha256(result),commands=receipt.commands,
                tools=receipt.tools,**audit)
    journal.save_result(ops,'evidence',packet,result)
    check()
    return result


async def member(ops,channel,params):
    try:
        return await asyncio.to_thread(_member,ops,channel,params,asyncio.get_running_loop())
    except c.ProtectedError:
        raise
    except Exception:
        raise c.ProtectedError('member_read_refused',403) from None
