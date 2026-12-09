"""One group-bound RESTCONF change, fenced to its elected ingress and enrolled attachment."""
import asyncio
import os

from .. import protected_contract as c, named_change as gates, named_change_wire as wire, named_reviews, resource_policy
from ..certs import time_valid
from ..local_accounts import digest as session_hash
from ..protected_owner import private_file
from .identity import GroupIdentity
from .identity_delivery import drain_gait
from .internal import border_binding
from .operations import member_key

CHANGE = 'netclaw.ha.named.change.v1'
PERMIT = 'netclaw.ha.named.change-permit.v1'
RESULT = 'netclaw.ha.named.change-result.v1'
SCHEMAS = {CHANGE:wire.CHANGE, PERMIT:wire.PERMIT, RESULT:wire.RESULT}
COUNT = 'identity/named-change/count'


def validate(schema, packet):
    c.require(isinstance(packet,dict) and isinstance(packet.get('group'),dict))
    group = packet['group']
    c.digest_field(group.get('manifest_sha256'))
    c.validate_cluster_binding({k:v for k,v in group.items() if k!='manifest_sha256'})
    wire.validate(SCHEMAS[schema],{k:v for k,v in packet.items() if k!='group'})


def domain(manifest):
    return {**manifest.audience, 'manifest_revision':manifest.revision, 'manifest_sha256':c.sha256(manifest.value)}


def recovery_available(ops, role):
    manifest = getattr(ops,'manifest',None)
    return bool(manifest and manifest.anchor_key_id and manifest.value.get('identity_policy')=='named-local-v1'
                and ops.role==role and not ops.open_lab and not getattr(ops,'named_diagnostics_only',False)
                and getattr(ops,'named_state_dir',None) is not None
                and (role != 'border' or getattr(ops,'owner',None) is not None))


def available(ops, role):
    manifest = getattr(ops,'manifest',None)
    if (not recovery_available(ops,role) or not getattr(ops,'named_launch_opt_in',False)
            or os.getenv('NETCLAW_R17_NAMED_EXECUTION') != '1'):
        return False
    try:
        state = ops.named_state_dir
        marker = c.decode(private_file(state/'named-group-change.json',4096))
        return (isinstance(marker,dict) and type(marker.get('schema')) is int
                and marker == {'schema':1,'group':domain(manifest)} and (state/'named-servicenow.json').is_file())
    except (AttributeError,OSError,ValueError):
        return False


def _domain(ops, proof):
    expected = domain(ops.manifest)
    c.require(all(proof[k] == v for k,v in expected.items()), 'change_group_mismatch',403)


def _key(rid):
    c.uuid_field(rid)
    return 'identity/named-change/dispatch/' + rid


class _FencedIssuer(GroupIdentity):
    """Every underlying authority CAS compares this dispatch's leader and active member enrollment."""
    def __init__(self, ops, packet):
        base = ops.owner
        super().__init__(base.authority,base.installation_id,current=base.current,clock_ms=base.now,state_dir=base.state_dir)
        self.packet = packet
        self.registration = member_key(packet['member'])

    def _snapshot(self, keys):
        rows = super()._snapshot(set(keys) | {self.registration})
        binding = self.packet['group']
        leader, epoch = rows['leader']
        reg = rows[self.registration][0]
        c.require(leader == self.authority.leader and leader['node_id'] == self.authority.node_id
                  == binding['issuer_node_id'] and epoch == self.authority.epoch == binding['authority_epoch'],
                  'change_leader_changed',403)
        c.require(reg and reg['state']=='active' and reg['binding']==self.packet['member'] and
                  c.key_id(reg['certificate'])==reg['binding']['key_id'] and time_valid(reg['certificate']),
                  'member_not_enrolled',403)
        return rows


def _fetch(group, rid):
    path = _key(rid)
    return group._run([path],lambda rows:({},rows[path],None))


def _reserve(group, record):
    path = _key(record['assertion']['payload']['operation_id'])
    def write(rows):
        if rows[path]:
            return {},False,None
        count = rows[COUNT] or 0
        c.require(count < group.manifest.limits['max_operations'], 'change_capacity',503)
        return {path:record,COUNT:count+1},True,None
    return group._run([path,COUNT],write)


def _drain(group):
    # A backlog larger than 128 events requires the ordinary installed
    # background exporter. The named approval and claim check their own receipts.
    for _ in range(4):
        if drain_gait(group,group.state_dir.parent) == 0:
            break


def _active_leader(ops):
    leader, epoch = ops.node.authority.current()
    c.require(leader == ops.node.authority.leader and leader['node_id'] == ops.node.node_id and
              epoch == ops.node.authority.epoch, 'change_elected_ingress_required',409)
    return {**domain(ops.manifest),'issuer_node_id':leader['node_id'],'authority_epoch':epoch}


def _channel(ops, ch, member):
    c.require(ch is not None and ch is ops.member_channels.get(member['member_id']) and
              getattr(ch,'protected_peer_binding',None)==member and getattr(ch,'strict',False) and
              getattr(ch,'trusted',False) and getattr(ch,'attestation',None)=='possession' and not ch._closed,
              'member_transport_unavailable',403)


def check_attachment(ops, channel, packet):
    _domain(ops,packet['group'])
    c.require(channel.protected_peer_binding == packet['border'] ==
              border_binding(ops.manifest,packet['group']['issuer_node_id']) and
              ops.attachments.channels.get(packet['group']['issuer_node_id']) is channel,
              'change_elected_attachment_required',403)
    ops._channel(channel,packet['border'])


def member_policy(ops, packet, resources):
    config = c.decode(private_file(ops.named_state_dir/'named-change-policy.json',60*1024))
    c.exact(config, 'schema group bindings')
    c.require(type(config['schema']) is int and config['schema']==2 and config['group']==domain(ops.manifest) and
              resources==packet['plan']['resources'] and resource_policy.machine_permits(config['bindings'],
              packet['subject'],'execute',resources,ops.now()),'member_change_refused',403)


def member_result(ops, channel, request):
    c.require(recovery_available(ops,'member'),'method_refused',404)
    c.exact(request,'operation_id assertion_sha256')
    c.uuid_field(request['operation_id'])
    c.digest_field(request['assertion_sha256'])
    ops._channel(channel,channel.protected_peer_binding)
    row = wire.get(ops,'member',request['operation_id'])
    c.require(row and row['result'] is not None,'change_not_found',404)
    assertion = c.decode(row['assertion'])
    packet = assertion['payload']
    c.require(assertion['schema']==CHANGE and request['assertion_sha256']==c.sha256(assertion) and
              packet['operation_id']==request['operation_id'] and packet['member']==ops.identity,'change_not_found',404)
    _domain(ops,packet['group'])
    issuer = ops.manifest.node(packet['group']['issuer_node_id'])
    c.require(packet['border']==border_binding(ops.manifest,issuer['node_id']),'change_group_mismatch',403)
    c.verify(assertion,issuer['certificate'],CHANGE)
    result = c.decode(row['result'])
    proof = c.verify(result,ops._trust(ops.identity),RESULT)
    c.require(proof['group']==packet['group'] and proof['digest']==packet['digest'] and
              proof['assertion_sha256']==c.sha256(assertion) and proof['operation_id']==packet['operation_id'],
              'change_result_mismatch',403)
    wire.publish_member_result(ops,packet,result)
    ops._channel(channel,channel.protected_peer_binding)
    return result


async def member_apply(ops, channel, request):
    return await wire.member_apply(ops,channel,request,clustered=True)


async def start(ops, cookie, request):
    c.require(available(ops,'border'),'method_refused',404)
    c.exact(request,'action review_id revision digest')
    rid, digest = request['review_id'], request['digest']
    c.uuid_field(rid)
    c.digest_field(digest)
    local = ops.owner
    view = await asyncio.to_thread(local.named_review,cookie,{'action':'status','review_id':rid})
    user = await asyncio.to_thread(local.session,cookie)
    subject = user['principal']['subject']
    c.require(type(request['revision']) is int and view['requester']==subject and view['digest']==digest and
              view['revision']==request['revision'],'change_refused',403)
    if await asyncio.to_thread(_fetch,local,rid):
        return await status(ops,cookie,rid)
    c.require(view['state']=='approved','change_unapproved',409)
    binding = await asyncio.to_thread(_active_leader,ops)
    ref = await asyncio.to_thread(local.named_catalog_ref,rid)
    plan, intent = await asyncio.to_thread(local.catalog_plan_hash,ref['session_hash'],ref['plan_id'],
                                           ref['client_nonce'],include_intent=True)
    plan = named_reviews.frozen(plan)
    c.require(plan['tool']==wire.TOOL and plan['operation_id']==rid and ref['subject']==subject
              and ref['session_hash']==session_hash(cookie), 'change_original_session_required',403)
    await asyncio.to_thread(local.named_catalog_ref,rid,expected_digest=digest,current_plan=plan)
    decision = await asyncio.to_thread(local.resource_decision,cookie,'execute',plan['resources'])
    c.require(decision['allowed'] and decision['subject']==subject,'change_refused',403)
    channel = ops.member_channels.get(plan['member'])
    c.require(channel and channel.protected_peer_binding['member_id']==plan['member'],'member_transport_unavailable',503)
    member = channel.protected_peer_binding
    _channel(ops,channel,member)
    reg = await ops.node.member_current(member)
    now = local.now()
    packet = {'operation_id':rid,'subject':subject,'revision':view['revision'],'digest':digest,'border':ops.identity,
              'member':member,'plan':plan,'intent_sha256':intent,'issued_ms':now,'group':binding,
              'expires_ms':min(now+wire.WINDOW,plan['expires_ms'],decision['expires_ms'])}
    signed = c.sign(CHANGE,packet,ops.node.private_key)
    issuer = _FencedIssuer(ops,packet)
    await asyncio.to_thread(_drain,issuer)
    record = {'assertion':signed,'actor_session':session_hash(cookie),'member_certificate':reg['certificate'],'result':None}
    if await asyncio.to_thread(_reserve,issuer,record):
        try:
            wire.audit(ops,'protected_named_change_dispatch',packet)
            signed_result = await ops._send(member,'execution/named-group-change',{'assertion':signed})
            await asyncio.to_thread(_settle,ops,record,signed_result)
        except Exception:
            pass  # Original quorum row remains fenced; status polls only the signed receipt.
    return await status(ops,cookie,rid)


def _settle(ops, record, signed):
    assertion = record['assertion']
    packet = assertion['payload']
    _domain(ops,packet['group'])
    proof = c.verify(signed,record['member_certificate'],RESULT)
    c.require(proof['group']==packet['group'] and proof['digest']==packet['digest'] and
              proof['assertion_sha256']==c.sha256(assertion) and proof['operation_id']==packet['operation_id'],
              'change_result_mismatch',403)
    path = _key(packet['operation_id'])
    def stage(rows):
        old = rows[path]
        c.require(old and old['assertion']==assertion and old.get('received_result') in (None,signed)
                  and old.get('result') in (None,signed),'change_result_conflict',409)
        return ({} if old.get('received_result') or old.get('result') else {path:dict(old,received_result=signed)}),None,None
    ops.owner._run([path],stage)
    wire.audit(ops,'protected_named_change_result',packet,outcome=proof['state'],evidence_sha256=proof['evidence_sha256'])
    ops.owner.named_effect_state(packet['operation_id'],packet['digest'],packet['plan']['member'],
                                 proof['state'],proof['evidence_sha256'])
    def save(rows):
        old = rows[path]
        c.require(old and old['assertion']==assertion and old['result'] in (None,signed),'change_result_conflict',409)
        published = {k:v for k,v in old.items() if k!='received_result'}
        return ({path:dict(published,result=signed)} if not old['result'] else {}),None,None
    ops.owner._run([path],save)


async def status(ops, cookie, rid):
    c.uuid_field(rid)
    c.require(recovery_available(ops,'border'),'method_refused',404)
    view = await asyncio.to_thread(ops.owner.named_review,cookie,{'action':'status','review_id':rid})
    record = await asyncio.to_thread(_fetch,ops.owner,rid)
    c.require(record and record['assertion']['payload']['digest']==view['digest'],'change_not_found',404)
    signed, packet = record['assertion'],record['assertion']['payload']
    c.require(signed['schema']==CHANGE and packet['operation_id']==rid,'change_not_found',404)
    _domain(ops,packet['group'])
    if record['result'] is None:
        try:
            reply = record.get('received_result')
            if reply is None:
                member = packet['member']
                channel = ops.member_channels.get(member['member_id'])
                _channel(ops,channel,member)
                reply = await ops._send(member,'execution/named-group-change-result',
                                        {'operation_id':rid,'assertion_sha256':c.sha256(signed)})
                _channel(ops,channel,member)
            await asyncio.to_thread(_settle,ops,record,reply)
            record = await asyncio.to_thread(_fetch,ops.owner,rid)
        except Exception:
            pass
    # Authorization can change while the member's recovered receipt is being read.
    current = await asyncio.to_thread(ops.owner.named_review,cookie,{'action':'status','review_id':rid})
    c.require(current['digest']==packet['digest'],'change_not_found',404)
    if record['result']:
        result = record['result']['payload']
        return {'review_id':rid,'state':result['state'],'evidence_sha256':result['evidence_sha256']}
    return {'review_id':rid,'state':'unknown'}


async def origin_permit(ops, channel, request):
    c.require(available(ops,'border'),'method_refused',404)
    c.exact(request,'operation_id assertion_sha256 stage challenge observation control')
    rid, stage = request['operation_id'],request['stage']
    c.uuid_field(rid)
    c.uuid_field(request['challenge'])
    c.require(stage in ('claim','send'),'invalid_change_stage')
    record = await asyncio.to_thread(_fetch,ops.owner,rid)
    c.require(record and record['result'] is None,'change_unavailable',403)
    assertion = record['assertion']
    node_cert = ops.manifest.node(ops.node.node_id)['certificate']
    packet = c.verify(assertion,node_cert,CHANGE)
    c.require(packet['border']==ops.identity and packet['group']==await asyncio.to_thread(_active_leader,ops) and
              request['assertion_sha256']==c.sha256(assertion) and packet['issued_ms'] <= ops.owner.now() < packet['expires_ms'],
              'change_leader_changed',403)
    member = packet['member']
    _channel(ops,channel,member)
    issuer = _FencedIssuer(ops,packet)
    observed = request['observation']
    c.exact(observed,'baseline_sha256 rollback_sha256')
    c.require(all(observed[k]==packet['plan'][k] for k in observed),'change_baseline_changed',403)
    def admit():
        decision = issuer.resource_decision_hash(record['actor_session'],'execute',packet['plan']['resources'])
        c.require(decision['allowed'] and decision['subject']==packet['subject'],'change_refused',403)
        _drain(issuer)
        control = wire.verified_control(issuer.state_dir,request,packet,record['member_certificate'],issuer.now())
        checks = {'read_change':lambda ref:control,'observe_artifacts':lambda _:observed,
                  'clock_ms':issuer.now}
        if stage=='claim':
            until = gates.claim_change(issuer,rid,packet['digest'],member['member_id'],**checks)['expires_ms']
        else:
            until = gates.mark_change_send(issuer,rid,packet['digest'],member['member_id'],c.sha256(observed),**checks)
        issuer._snapshot(set())
        return min(until,decision['expires_ms'],packet['expires_ms'],issuer.now()+wire.SEND_WINDOW)
    deadline = await asyncio.to_thread(admit)
    _channel(ops,channel,member)
    c.require(issuer.now()<deadline,'change_expired',403)
    return c.sign(PERMIT,{'operation_id':rid,'digest':packet['digest'],'group':packet['group'],
                  'assertion_sha256':request['assertion_sha256'],'stage':stage,'challenge':request['challenge'],
                  'expires_ms':deadline},ops.node.private_key)
