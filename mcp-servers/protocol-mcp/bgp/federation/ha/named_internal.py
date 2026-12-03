"""Group-owned named diagnostic. The group's quorum and the enrolled member each admit a single tool effect."""

import asyncio
import os
import uuid

from .. import protected_contract as c, policy_management
from ..named_delegation import (
    ACK,
    CLAIM,
    CLAIM_MS,
    INTERNAL,
    RESULT,
    TOOL,
    TTL_MS,
    ack_payload,
    check_confirm,
    history_border,
    scope,
)
from .config import check
from .identity import HEAD, _bucket
from .named_records import create, key, lookup
from .operations import member_key


def enabled(ops):
    return (
        ops.role == 'border'
        and ops.owner
        and not ops.open_lab
        and ops.manifest.value.get('identity_policy') == 'named-local-v1'
        and getattr(ops, 'named_launch_opt_in', False)
        and os.environ.get('NETCLAW_R17_NAMED_EXECUTION') == '1'
    )


def audit(ops, row, event, evidence=None):
    payload = row['assertion']['payload']
    ops.owner.named_diagnostic_event(
        payload['subject'],
        payload['operation_id'],
        payload['resources'],
        TOOL,
        payload['tool_call']['arguments_sha256'],
        payload['revision'],
        event,
        evidence,
    )


async def current(ops, session, member, subject):
    decision = await asyncio.to_thread(
        ops.owner.resource_decision_hash, session, 'diagnose', scope(ops.manifest.cluster_id, member)
    )
    check(
        decision['allowed'] and decision['subject'] == subject and ops.owner.now() < decision['expires_ms'],
        'named_resource_refused',
        403,
    )
    return decision


async def accept_result(ops, row, result):
    payload = row['assertion']['payload']
    certificate = row['certificate']
    proof = c.verify(result, certificate, RESULT)
    check(
        proof['operation_id'] == payload['operation_id']
        and proof['assertion_sha256'] == c.sha256(row['assertion']),
        'named_result_mismatch',
        403,
    )
    audit(ops, row, proof['outcome'], c.sha256(result))
    path = key('group', payload['operation_id'])
    ack = c.sign(
        ACK,
        ack_payload(row['assertion'], result, ops.identity, proof['assertion_sha256']),
        ops.node.private_key,
    )

    def save(rows):
        original = rows[path]
        check(
            original
            and original['assertion'] == row['assertion']
            and original.get('result') in (None, result),
            'named_result_conflict',
            409,
        )
        next_row = dict(original, result=result, ack=original.get('ack', ack))
        return {path: next_row}, next_row, None

    return await asyncio.to_thread(ops.owner._run, [path], save)


async def view(ops, row, params):
    payload = row['assertion']['payload']
    await current(
        ops, params['auth_context']['session_hash'], payload['member']['member_id'], payload['subject']
    )
    if row.get('ack') and not row.get('confirmation'):
        try:
            reply = await ops._send(payload['member'], 'execution/named-ack', {'ack': row['ack']})
            check_confirm(reply, row['certificate'], row['ack'])
            path = key('group', payload['operation_id'])

            def save(rows):
                old = rows[path]
                check(
                    old and old['ack'] == row['ack'] and old.get('confirmation') in (None, reply),
                    'named_ack_conflict',
                    409,
                )
                return {path: dict(old, confirmation=reply)}, None, None

            await asyncio.to_thread(ops.owner._run, [path], save)
        except Exception:
            pass
        await current(
            ops, params['auth_context']['session_hash'], payload['member']['member_id'], payload['subject']
        )
    audit(ops, row, 'status_read')
    proof = row.get('result')
    return {
        'operation_id': payload['operation_id'],
        'client_nonce': params['client_nonce'],
        'state': proof['payload']['outcome'] if proof else 'outcome_unknown',
        'output': proof['payload']['output'] if proof else None,
    }


async def start(ops, params, *, status=False):
    check(history_border(ops) if status else enabled(ops), 'named_execution_unavailable', 403)
    c.exact(
        params,
        'auth_context client_nonce' if status else 'auth_context client_nonce member_id tool arguments',
    )
    nonce = params['client_nonce']
    c.ident(nonce)
    auth = params['auth_context']
    with ops._owner(auth) as actor:
        subject = actor['subject']
    operation_id = str(
        uuid.uuid5(uuid.UUID(subject), 'netclaw.named-group.v1/' + ops.manifest.generation + '/' + nonce)
    )
    path = key('group', operation_id)
    row = await lookup(ops.owner, path)
    if row:
        payload = row['assertion']['payload']
        check(
            payload['subject'] == subject and payload['recipient'] == ops.manifest.audience,
            'operation_not_found',
            404,
        )
        if not status:
            check(
                params['member_id'] == payload['member']['member_id']
                and params['tool'] == TOOL
                and params['arguments'] == payload['tool_call']['arguments'],
                'client_nonce_conflict',
                409,
            )
        await current(ops, auth['session_hash'], payload['member']['member_id'], subject)
        if status and not row.get('result'):
            try:
                result = await ops._send(
                    payload['member'],
                    'execution/named-group-result',
                    {'operation_id': operation_id, 'assertion_sha256': c.sha256(row['assertion'])},
                )
                row = await accept_result(ops, row, result)
            except Exception:
                pass
        return await view(ops, row, params)
    check(not status, 'operation_not_found', 404)
    member_id = params['member_id']
    c.ident(member_id)
    check(params['tool'] == TOOL, 'named_effect_unavailable', 403)
    c.validate_tool_arguments(TOOL, params['arguments'])
    await current(ops, auth['session_hash'], member_id, subject)
    channel = ops.member_channels.get(member_id)
    check(channel is not None, 'member_transport_unavailable', 503)
    member = channel.protected_peer_binding
    candidate = await ops._send(member, 'execution/named-catalog', {'arguments': params['arguments']})
    c.exact(candidate, 'member tool_call')
    check(
        candidate['member'] == member
        and member['member_id'] == member_id
        and candidate['tool_call']['tool'] == TOOL
        and candidate['tool_call']['arguments'] == params['arguments'],
        'named_catalog_changed',
        403,
    )
    entry = await ops.node.member_current(member)
    decision = await current(ops, auth['session_hash'], member_id, subject)
    now = ops.owner.now()
    payload = {
        'operation_id': operation_id,
        'subject': subject,
        'border': ops.identity,
        'member': member,
        'recipient': ops.manifest.audience,
        'action': 'diagnose',
        'resources': scope(ops.manifest.cluster_id, member_id),
        'tool_call': candidate['tool_call'],
        'revision': decision['revision'],
        'issued_ms': now,
        'expires_ms': min(now + TTL_MS, decision['expires_ms']),
    }
    assertion = c.sign(INTERNAL, payload, ops.node.private_key)
    won, row = await create(
        ops.owner,
        path,
        {
            'assertion': assertion,
            'certificate': entry['certificate'],
            'session': auth['session_hash'],
            'claimed': False,
        },
    )
    if not won:
        return await start(ops, params)
    audit(ops, row, 'requested', c.sha256(assertion))
    try:
        result = await ops._send(member, 'execution/named-group-submit', {'assertion': assertion})
        row = await accept_result(ops, row, result)
    except Exception:
        audit(ops, row, 'dispatch_unknown', c.sha256(assertion))
    return await view(ops, row, params)


async def member_claim(ops, channel, request):
    check(enabled(ops), 'named_execution_unavailable', 403)
    c.exact(request, 'operation_id assertion_sha256 challenge')
    c.uuid_field(request['operation_id'])
    c.uuid_field(request['challenge'])
    c.digest_field(request['assertion_sha256'])
    path = key('group', request['operation_id'])
    row = await lookup(ops.owner, path)
    check(row and c.sha256(row['assertion']) == request['assertion_sha256'], 'named_claim_mismatch', 403)
    payload = row['assertion']['payload']
    member = payload['member']
    check(
        ops.member_channels.get(member['member_id']) is channel
        and channel.strict
        and channel.trusted
        and not channel._closed
        and channel.protected_peer_binding == member,
        'foreign_member',
        403,
    )
    enroll = member_key(member)
    session_hash = row['session']
    bucket = _bucket('sessions', session_hash)
    await ops.node.member_current(member)

    def spend(rows):
        original = rows[path]
        check(
            original
            and original['assertion'] == row['assertion']
            and not original['claimed']
            and not original.get('result'),
            'named_claim_spent',
            409,
        )
        check(
            rows[enroll]
            and rows[enroll]['state'] == 'active'
            and rows[enroll]['binding'] == member
            and rows[enroll]['certificate'] == row['certificate'],
            'member_authority_changed',
            403,
        )
        decision = ops.owner.resource_decision_rows(
            rows, bucket, session_hash, 'diagnose', payload['resources']
        )
        check(
            decision['allowed']
            and decision['subject'] == payload['subject']
            and decision['revision'] == payload['revision'],
            'named_policy_changed',
            403,
        )
        now = ops.owner.now()
        deadline = min(payload['expires_ms'], decision['expires_ms'], now + CLAIM_MS)
        check(payload['issued_ms'] <= now < deadline, 'named_claim_expired', 403)
        return {path: dict(original, claimed=True)}, deadline, None

    until = await asyncio.to_thread(
        ops.owner._run,
        [path, enroll, bucket, HEAD, policy_management.KEY],
        spend,
        joins=lambda rows: ops.owner._session_join(rows, bucket, session_hash),
    )
    audit(ops, row, 'admitted', request['assertion_sha256'])
    await ops.node.member_current(member)
    check(
        ops.owner.now() < until
        and ops.member_channels.get(member['member_id']) is channel
        and not channel._closed,
        'named_claim_expired',
        403,
    )
    return c.sign(CLAIM, dict(request, expires_ms=until), ops.node.private_key)
