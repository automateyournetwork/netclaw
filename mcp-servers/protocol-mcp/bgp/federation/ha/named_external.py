"""Send-once, named subnet diagnostics between independently enrolled organizations."""

import asyncio
import hashlib
import hmac
import secrets
import uuid

from .. import protected_contract as c, policy_management
from ..certs import time_valid
from ..named_delegation import ACK, CLAIM, CLAIM_MS, EXTERNAL, RESULT, TOOL, ack_payload, check_confirm, history_border, scope
from .config import check
from .federation import NAMED_READ
from .identity import HEAD, _bucket
from .internal import border_binding
from .named_records import create, key, lookup
from .named_peer import KEY, TTL, allowed, check_peer, enabled, origin_permission
from .signatures import sign, verify

KIND = 'peer-named-read'


def audit_origin(ops, row, state, evidence=None):
    payload = row['packet']['payload']['body']
    ops.owner.named_diagnostic_event(
        row['subject'],
        payload['operation_id'],
        scope(row['peer'], payload['member_id']),
        TOOL,
        c.sha256(payload['arguments']),
        payload['revision'],
        state,
        evidence,
    )


def make(federation, peer, verb, body, *, until=None):
    now = federation.now()
    return sign(
        KIND,
        {
            'origin': federation._origin(),
            'target': peer.audience,
            'verb': verb,
            'body': body,
            'issued_ms': now,
            'expires_ms': min(now + TTL, until if until is not None else now + TTL),
            'nonce': str(uuid.uuid4()),
        },
        federation.node.private_key,
    )


async def call(federation, peer, envelope):
    reply = await federation._call(peer.cluster_id, NAMED_READ, {'packet': envelope}, 15)
    proof = federation._verify_response(peer, reply, envelope['payload']['nonce'], kind=KIND + '-response')
    check(time_valid(peer.manifest.node(proof['served_by'])['certificate']), 'peer_certificate_expired', 403)
    return reply['result']


def check_source(federation, channel, peer, envelope):
    node = peer.manifest.node(channel.peer_node_id)
    payload = verify(envelope, node['certificate'], KIND)
    c.exact(payload, 'origin target nonce verb body issued_ms expires_ms')
    c.uuid_field(payload['nonce'])
    c.timestamp(payload['issued_ms'])
    c.timestamp(payload['expires_ms'])
    check(
        payload['origin']
        == {
            **peer.audience,
            'node_id': node['node_id'],
            'installation_id': node['installation_id'],
            'manifest_revision': peer.manifest.revision,
        }
        and time_valid(node['certificate'])
        and payload['target'] == federation.ops.manifest.audience,
        'peer_audience_mismatch',
        403,
    )
    check(
        payload['issued_ms'] <= federation.now() < payload['expires_ms'] <= payload['issued_ms'] + TTL,
        'named_assertion_expired',
        403,
    )
    return payload


def allowed_peer(federation, cluster, member, *, export=False):
    peer = federation.registry.peer(cluster)
    check(allowed(peer.named_export if export else peer.grant, member), 'peer_grant_denied', 403)
    return peer


def public(row, nonce):
    payload = row['packet']['payload']['body']
    receipt = row.get('result')
    return {
        'operation_id': payload['operation_id'],
        'client_nonce': nonce,
        'peer_cluster_id': row['peer'],
        'member_id': payload['member_id'],
        'tool': TOOL,
        'state': receipt['payload']['outcome'] if receipt else 'outcome_unknown',
        'output': receipt['payload']['output'] if receipt else None,
    }


def verify_child(ops, peer, row, child):
    body = row['packet']['payload']['body']
    border = child['payload']['border']
    nodes = [n for n in peer.manifest.nodes if border_binding(peer.manifest, n['node_id']) == border]
    check(len(nodes) == 1, 'named_audience_mismatch', 403)
    payload = c.verify(child, nodes[0]['certificate'], EXTERNAL)
    check(
        payload['parent_sha256'] == c.sha256(row['packet'])
        and payload['operation_id'] == body['operation_id']
        and payload['subject'] == body['alias']
        and payload['recipient'] == peer.audience
        and payload['source'] == ops.manifest.audience
        and c.sha256(payload['member']) == body['member_sha256']
        and payload['member']['member_id'] == body['member_id']
        and c.sha256(payload['tool_call']) == body['tool_sha256']
        and payload['tool_call']['arguments'] == body['arguments']
        and payload['expires_ms'] <= row['packet']['payload']['expires_ms']
        and payload['revision'] == body['revision'],
        'named_result_mismatch',
        403,
    )
    return payload


async def settle(ops, peer, row, result):
    """Check the enrolled member's own signature as well as the peer Border endorsement."""
    c.exact(result, 'assertion member_certificate result')
    child = result['assertion']
    payload = verify_child(ops, peer, row, child)
    check(c.key_id(result['member_certificate']) == payload['member']['key_id'], 'named_result_mismatch', 403)
    proof = c.verify(result['result'], result['member_certificate'], RESULT)
    check(
        proof['assertion_sha256'] == c.sha256(child) and proof['operation_id'] == payload['operation_id'],
        'named_result_mismatch',
        403,
    )
    audit_origin(ops, row, proof['outcome'], c.sha256(result['result']))
    path = key('origin', proof['operation_id'])
    upstream = sign(
        'peer-named-accept',
        {
            'origin': ops.federation._origin(),
            'target': peer.audience,
            'operation_id': payload['operation_id'],
            'assertion_sha256': c.sha256(child),
            'result_sha256': c.sha256(result['result']),
            'parent_sha256': c.sha256(row['packet']),
        },
        ops.node.private_key,
    )

    def save(rows):
        old = rows[path]
        check(
            old and old['packet'] == row['packet'] and old.get('result') in (None, result['result']),
            'named_result_conflict',
            409,
        )
        new = dict(
            old,
            result=result['result'],
            upstream=old.get('upstream', upstream),
            member_certificate=result['member_certificate'],
        )
        return {path: new}, new, None

    return await asyncio.to_thread(ops.owner._run, [path], save)


async def start(ops, params, *, status=False):
    permitted = history_border(ops) and ops.federation if status else enabled(ops)
    check(permitted, 'named_peer_unavailable', 403)
    fields = 'auth_context client_nonce peer_cluster_id'
    c.exact(params, fields if status else fields + ' member_id tool arguments')
    c.uuid_field(params['peer_cluster_id'])
    c.ident(params['client_nonce'])
    with ops._owner(params['auth_context']) as who:
        subject = who['subject']
    federation = ops.federation
    peer = federation.registry.peer(params['peer_cluster_id'])

    # Stable and opaque outside the origin. The nonce is never sent to the other organization.
    def reference(rows):
        if status:
            check(rows[KEY], 'operation_not_found', 404)
        secret = rows[KEY] or secrets.token_hex(32)
        message = c.encode(
            [
                'netclaw.named-external.v1',
                ops.manifest.audience,
                peer.audience,
                subject,
                params['client_nonce'],
            ]
        )
        value = hmac.new(bytes.fromhex(secret), message, hashlib.sha256).digest()
        return ({} if rows[KEY] else {KEY: secret}), str(uuid.UUID(bytes=value[:16], version=4)), None

    operation = await asyncio.to_thread(ops.owner._run, [KEY], reference)
    path = key('origin', operation)
    row = await lookup(ops.owner, path)
    if row:
        check(row['subject'] == subject and row['peer'] == peer.cluster_id, 'operation_not_found', 404)
        body = row['packet']['payload']['body']
        if not status:
            check(
                params['member_id'] == body['member_id']
                and params['tool'] == TOOL
                and params['arguments'] == body['arguments'],
                'client_nonce_conflict',
                409,
            )
        allowed_peer(federation, peer.cluster_id, body['member_id'], export=True)
        await asyncio.to_thread(
            origin_permission,
            ops.owner,
            params['auth_context'],
            peer,
            scope(peer.cluster_id, body['member_id']),
        )
        if status and not row.get('result'):
            try:
                packet = make(
                    federation,
                    peer,
                    'status',
                    {'operation_id': operation, 'parent_sha256': c.sha256(row['packet'])},
                )
                row = await settle(ops, peer, row, await call(federation, peer, packet))
            except Exception:
                pass
        return await checked_view(ops, peer, row, params)
    check(not status, 'operation_not_found', 404)
    preflight = await check_peer(ops, {k: v for k, v in params.items() if k != 'client_nonce'})
    resources = scope(peer.cluster_id, params['member_id'])
    decision, alias = await asyncio.to_thread(
        origin_permission, ops.owner, params['auth_context'], peer, resources
    )
    body = {
        'operation_id': operation,
        'member_id': params['member_id'],
        'arguments': params['arguments'],
        'alias': alias,
        'tool': TOOL,
        'revision': decision['revision'],
        **{k: preflight[k] for k in ('member_sha256', 'tool_sha256')},
    }
    packet = make(
        federation, peer, 'dispatch', body, until=min(preflight['expires_ms'], decision['expires_ms'])
    )
    candidate = {
        'packet': packet,
        'peer': peer.cluster_id,
        'subject': subject,
        'session': params['auth_context']['session_hash'],
        'claimed': False,
    }
    won, row = await create(ops.owner, path, candidate)
    if not won:
        return await start(ops, params)
    # A local failure or transport ambiguity after this quorum reservation cannot trigger another send.
    audit_origin(ops, row, 'requested', c.sha256(packet))
    try:
        allowed_peer(federation, peer.cluster_id, body['member_id'], export=True)
        row = await settle(ops, peer, row, await call(federation, peer, packet))
    except Exception:
        audit_origin(ops, row, 'outcome_unknown', c.sha256(packet))
    return await checked_view(ops, peer, row, params)


async def checked_view(ops, peer, row, params):
    body = row['packet']['payload']['body']
    allowed_peer(ops.federation, peer.cluster_id, body['member_id'], export=True)
    await asyncio.to_thread(
        origin_permission, ops.owner, params['auth_context'], peer, scope(peer.cluster_id, body['member_id'])
    )
    if row.get('upstream') and not row.get('confirmation'):
        try:
            await acknowledge(ops, peer, row)
        except Exception:
            # Acceptance is read-only for the effect. Retain the original signed result;
            # a later status request can deliver the original acknowledgment.
            pass
        allowed_peer(ops.federation, peer.cluster_id, body['member_id'], export=True)
        await asyncio.to_thread(
            origin_permission,
            ops.owner,
            params['auth_context'],
            peer,
            scope(peer.cluster_id, body['member_id']),
        )
    audit_origin(ops, row, 'status_read')
    return public(row, params['client_nonce'])


async def receive(federation, channel, params):
    check(enabled(federation.ops), 'named_peer_unavailable', 403)
    c.exact(params, 'packet')
    peer = federation.registry.peer(channel.peer_cluster_id)
    payload = check_source(federation, channel, peer, params['packet'])
    await federation.node.current(federation.node.node_id)
    body = payload['body']
    c.uuid_field(body['operation_id'])
    if payload['verb'] == 'spend':
        result = await origin_spend(federation, peer, body)
    elif payload['verb'] == 'ack':
        result = await accept_origin(federation, peer, body)
    elif payload['verb'] == 'dispatch':
        result = await forward(federation, peer, params['packet'])
    else:
        check(payload['verb'] == 'status', 'peer_action_refused', 403)
        c.exact(body, 'operation_id parent_sha256')
        row = await lookup(federation.ops.owner, key('recipient', body['operation_id']))
        check(
            row and row['peer'] == peer.cluster_id and c.sha256(row['packet']) == body['parent_sha256'],
            'operation_not_found',
            404,
        )
        child = row['child']
        allowed_peer(federation, peer.cluster_id, child['payload']['member']['member_id'])
        result = await member_result(
            federation,
            row,
            'execution/named-external-result',
            {'operation_id': body['operation_id'], 'assertion_sha256': c.sha256(child)},
        )
    return federation._sign_response(KIND, payload, result, await federation._epoch())


async def forward(federation, peer, packet):
    payload = packet['payload']
    body = payload['body']
    c.exact(body, 'operation_id member_id arguments alias tool revision member_sha256 tool_sha256')
    c.uuid_field(body['alias'])
    c.ident(body['member_id'])
    c.digest_field(body['member_sha256'])
    c.digest_field(body['tool_sha256'])
    c.timestamp(body['revision'])
    c.validate_tool_arguments(TOOL, body['arguments'])
    check(body['revision'] > 0 and body['tool'] == TOOL, 'peer_action_refused', 403)
    allowed_peer(federation, peer.cluster_id, body['member_id'])
    attachment = federation.ops.member_channels.get(body['member_id'])
    check(attachment is not None, 'member_transport_unavailable', 503)
    member = attachment.protected_peer_binding
    check(c.sha256(member) == body['member_sha256'], 'named_audience_mismatch', 403)
    selected = await federation.ops._send(member, 'execution/named-catalog', {'arguments': body['arguments']})
    check(
        selected['member'] == member
        and c.sha256(selected['tool_call']) == body['tool_sha256']
        and selected['tool_call']['arguments'] == body['arguments'],
        'named_catalog_changed',
        403,
    )
    data = {
        'source': peer.audience,
        'recipient': federation.ops.manifest.audience,
        'parent_sha256': c.sha256(packet),
        'operation_id': body['operation_id'],
        'subject': body['alias'],
        'border': federation.ops.identity,
        'action': 'diagnose',
        'resources': scope(federation.ops.identity['installation_id'], body['member_id']),
        'revision': body['revision'],
        'issued_ms': federation.now(),
        'expires_ms': payload['expires_ms'],
        'member': member,
        'tool_call': selected['tool_call'],
    }
    child = c.sign(EXTERNAL, data, federation.node.private_key)
    new, row = await create(
        federation.ops.owner,
        key('recipient', body['operation_id']),
        {'peer': peer.cluster_id, 'packet': packet, 'child': child},
    )
    check(new and row['packet'] == packet, 'named_claim_spent', 409)
    allowed_peer(federation, peer.cluster_id, body['member_id'])
    federation._audit(
        'protected_named_peer_forward',
        {'issuer': 'peer-org', 'subject': body['alias']},
        body['operation_id'],
        peer,
        'diagnose',
        {'phase': 'dispatch', 'member_id': body['member_id'], 'parent_sha256': data['parent_sha256']},
    )
    return await member_result(federation, row, 'execution/named-external-submit', {'assertion': child})


async def member_result(federation, row, method, params):
    child = row['child']
    member = child['payload']['member']
    entry = await federation.node.member_current(member)
    result = await federation.ops._send(member, method, params)
    proof = c.verify(result, entry['certificate'], RESULT)
    check(
        proof['assertion_sha256'] == c.sha256(child)
        and proof['operation_id'] == child['payload']['operation_id'],
        'named_result_mismatch',
        403,
    )
    return {'assertion': child, 'member_certificate': entry['certificate'], 'result': result}


async def member_claim(ops, channel, request):
    """Only the selected enrolled machine can call back while its native pipe is waiting."""
    check(enabled(ops), 'named_peer_unavailable', 403)
    c.exact(request, 'operation_id assertion_sha256 challenge')
    c.uuid_field(request['operation_id'])
    c.uuid_field(request['challenge'])
    c.digest_field(request['assertion_sha256'])
    federation = ops.federation
    row = await lookup(ops.owner, key('recipient', request['operation_id']))
    check(row and c.sha256(row['child']) == request['assertion_sha256'], 'named_claim_mismatch', 403)
    child = row['child']['payload']
    member = child['member']
    check(
        ops.member_channels.get(member['member_id']) is channel
        and channel.protected_peer_binding == member
        and not channel._closed
        and channel.strict
        and channel.trusted
        and child['border'] == ops.identity,
        'foreign_member',
        403,
    )
    await federation.node.member_current(member)
    peer = allowed_peer(federation, row['peer'], member['member_id'])
    spend = dict(
        request,
        assertion=row['child'],
        parent_sha256=child['parent_sha256'],
        member_sha256=c.sha256(member),
        tool_sha256=c.sha256(child['tool_call']),
    )
    packet = make(federation, peer, 'spend', spend, until=child['expires_ms'])
    response = await call(federation, peer, packet)
    c.exact(response, 'spend_sha256 expires_ms')
    check(
        response['spend_sha256'] == c.sha256(spend)
        and federation.now() < response['expires_ms'] <= child['expires_ms'],
        'named_claim_mismatch',
        403,
    )
    await federation.node.member_current(member)
    allowed_peer(federation, row['peer'], member['member_id'])
    check(
        ops.member_channels.get(member['member_id']) is channel and not channel._closed, 'foreign_member', 403
    )
    return c.sign(CLAIM, dict(request, expires_ms=response['expires_ms']), federation.node.private_key)


async def origin_spend(federation, peer, body):
    c.exact(body, 'operation_id assertion assertion_sha256 challenge parent_sha256 member_sha256 tool_sha256')
    c.uuid_field(body['challenge'])
    for field in ('assertion_sha256', 'parent_sha256', 'member_sha256', 'tool_sha256'):
        c.digest_field(body[field])
    path = key('origin', body['operation_id'])
    original = await lookup(federation.ops.owner, path)
    check(
        original
        and original['peer'] == peer.cluster_id
        and c.sha256(original['packet']) == body['parent_sha256'],
        'named_claim_mismatch',
        403,
    )
    packet = original['packet']['payload']
    target = packet['body']
    check(all(target[k] == body[k] for k in ('member_sha256', 'tool_sha256')), 'named_claim_mismatch', 403)
    child = verify_child(federation.ops, peer, original, body['assertion'])
    check(
        c.sha256(body['assertion']) == body['assertion_sha256']
        and child['issued_ms'] <= federation.now() < child['expires_ms'],
        'named_claim_mismatch',
        403,
    )
    session_hash = original['session']
    bucket = _bucket('sessions', session_hash)
    identity = federation.ops.owner
    allowed_peer(federation, peer.cluster_id, target['member_id'], export=True)

    def spend(rows):
        row = rows[path]
        check(
            row and row['packet'] == original['packet'] and not row['claimed'] and not row.get('result'),
            'named_claim_spent',
            409,
        )
        allowed_peer(federation, peer.cluster_id, target['member_id'], export=True)
        decision = identity.resource_decision_rows(
            rows, bucket, session_hash, 'diagnose', scope(peer.cluster_id, target['member_id'])
        )
        check(
            decision['allowed']
            and decision['subject'] == row['subject']
            and decision['revision'] == target['revision'],
            'named_policy_changed',
            403,
        )
        now = federation.now()
        deadline = min(decision['expires_ms'], packet['expires_ms'], now + CLAIM_MS)
        check(packet['issued_ms'] <= now < deadline, 'named_claim_expired', 403)
        return {path: dict(row, claimed=True)}, {'spend_sha256': c.sha256(body), 'expires_ms': deadline}, None

    permit = await asyncio.to_thread(
        identity._run,
        [path, bucket, HEAD, policy_management.KEY],
        spend,
        joins=lambda rows: identity._session_join(rows, bucket, session_hash),
    )
    audit_origin(federation.ops, original, 'admitted', c.sha256(body))
    check(federation.now() < permit['expires_ms'], 'named_claim_expired', 403)
    return permit


async def acknowledge(ops, peer, row):
    upstream = row['upstream']
    ref = upstream['payload']
    result = await call(
        ops.federation,
        peer,
        make(ops.federation, peer, 'ack', {'operation_id': ref['operation_id'], 'receipt': upstream}),
    )
    c.exact(result, 'ack confirmation')
    envelope = result['ack']
    border = envelope['payload']['border']
    node = next(
        (n for n in peer.manifest.nodes if border_binding(peer.manifest, n['node_id']) == border), None
    )
    check(node is not None, 'named_ack_mismatch', 403)
    ack = c.verify(envelope, node['certificate'], ACK)
    check(
        ack['operation_id'] == ref['operation_id']
        and ack['assertion_sha256'] == ref['assertion_sha256']
        and ack['result_sha256'] == ref['result_sha256']
        and ack['upstream_sha256'] == c.sha256(upstream)
        and c.sha256(ack['member']) == row['packet']['payload']['body']['member_sha256'],
        'named_ack_mismatch',
        403,
    )
    check_confirm(result['confirmation'], row['member_certificate'], envelope)
    path = key('origin', ref['operation_id'])

    def record(rows):
        old = rows[path]
        check(
            old['upstream'] == upstream and old.get('confirmation') in (None, result),
            'named_ack_conflict',
            409,
        )
        return {path: dict(old, confirmation=result)}, None, None

    await asyncio.to_thread(ops.owner._run, [path], record)


async def accept_origin(federation, peer, body):
    c.exact(body, 'operation_id receipt')
    path = key('recipient', body['operation_id'])
    row = await lookup(federation.ops.owner, path)
    check(row and row['peer'] == peer.cluster_id, 'operation_not_found', 404)
    child = row['child']
    member = child['payload']['member']
    allowed_peer(federation, peer.cluster_id, member['member_id'])
    upstream = body['receipt']
    node = peer.manifest.node(upstream['payload']['origin']['node_id'])
    proof = verify(upstream, node['certificate'], 'peer-named-accept')
    receipt = await member_result(
        federation,
        row,
        'execution/named-external-result',
        {'operation_id': body['operation_id'], 'assertion_sha256': c.sha256(child)},
    )
    check(
        proof
        == {
            'origin': {
                **peer.audience,
                'node_id': node['node_id'],
                'installation_id': node['installation_id'],
                'manifest_revision': peer.manifest.revision,
            },
            'target': federation.ops.manifest.audience,
            'operation_id': body['operation_id'],
            'parent_sha256': c.sha256(row['packet']),
            'assertion_sha256': c.sha256(child),
            'result_sha256': c.sha256(receipt['result']),
        },
        'named_ack_mismatch',
        403,
    )
    envelope = c.sign(
        ACK,
        ack_payload(child, receipt['result'], federation.ops.identity, c.sha256(upstream)),
        federation.node.private_key,
    )

    def once(rows):
        old = rows[path]
        check(
            old and old['packet'] == row['packet'] and old.get('upstream') in (None, upstream),
            'named_ack_conflict',
            409,
        )
        if 'ack' in old:
            return {}, old['ack'], None
        return {path: dict(old, upstream=upstream, ack=envelope)}, envelope, None

    ack = await asyncio.to_thread(federation.ops.owner._run, [path], once)
    confirmation = await federation.ops._send(member, 'execution/named-ack', {'ack': ack})
    check_confirm(confirmation, receipt['member_certificate'], ack)
    return {'ack': ack, 'confirmation': confirmation}
