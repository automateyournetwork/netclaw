"""Cross-organization permission preflight on pinned HA peer channels.

The two replies describe one candidate. Neither is a member send permit.
"""

import asyncio
import hashlib
import hmac
import os
import secrets
import uuid

from .. import protected_contract as c, policy_management
from ..named_delegation import scope, TOOL
from ..certs import time_valid
from .config import check
from .identity import HEAD, _bucket
from .signatures import sign, verify
from .federation import NAMED_CHECK

KIND = 'peer-named-check'
KEY = 'identity/named-alias-key'
TTL = 30000


def enabled(ops):
    return bool(
        ops.federation
        and not ops.open_lab
        and ops.owner
        and getattr(ops, 'named_launch_opt_in', False)
        and os.environ.get('NETCLAW_R17_NAMED_EXECUTION') == '1'
    )


def allowed(grant, member):
    return bool(
        grant
        and 'named_diagnose' in grant['actions']
        and (grant['members'] == ['*'] or member in grant['members'])
        and (grant['tools'] == ['*'] or TOOL in grant['tools'])
    )


def origin_permission(identity, context, peer, resources):
    hashed = context['session_hash']
    bucket = _bucket('sessions', hashed)

    def current(rows):
        decision = identity.resource_decision_rows(rows, bucket, hashed, 'diagnose', resources)
        check(
            decision['allowed'] and decision['subject'] == context['principal']['subject'],
            'named_resource_refused',
            403,
        )
        original = rows[KEY]
        secret = original or secrets.token_hex(32)
        message = c.encode(
            ['netclaw.named-peer.alias.v1', identity.manifest.audience, peer.audience, decision['subject']]
        )
        alias = str(
            uuid.UUID(bytes=hmac.new(bytes.fromhex(secret), message, hashlib.sha256).digest()[:16], version=4)
        )
        return ({} if original else {KEY: secret}), (decision, alias), None

    return identity._run(
        [bucket, HEAD, policy_management.KEY, KEY],
        current,
        joins=lambda rows: identity._session_join(rows, bucket, hashed),
    )


async def check_peer(ops, params):
    check(enabled(ops), 'named_peer_unavailable', 403)
    c.exact(params, 'auth_context peer_cluster_id member_id tool arguments')
    c.uuid_field(params['peer_cluster_id'])
    c.ident(params['member_id'])
    check(params['tool'] == TOOL, 'named_effect_unavailable', 403)
    c.validate_tool_arguments(TOOL, params['arguments'])
    federation = ops.federation
    peer = federation.registry.peer(params['peer_cluster_id'])
    check(allowed(peer.named_export, params['member_id']), 'named_export_denied', 403)
    auth = params['auth_context']
    with ops._owner(auth):
        resources = scope(peer.cluster_id, params['member_id'])
    current, alias = await asyncio.to_thread(origin_permission, ops.owner, auth, peer, resources)
    issued = federation.now()
    request_id = str(uuid.uuid4())
    packet = {
        'origin': federation._origin(),
        'target': peer.audience,
        'nonce': request_id,
        'alias': alias,
        'action': 'diagnose',
        'member_id': params['member_id'],
        'tool': TOOL,
        'arguments': params['arguments'],
        'policy_revision': current['revision'],
        'issued_ms': issued,
        'expires_ms': min(current['expires_ms'], issued + TTL),
    }
    check(issued < packet['expires_ms'], 'named_assertion_expired', 403)
    await federation.node.current(federation.node.node_id)
    envelope = sign(KIND, packet, federation.node.private_key)
    reply = await federation._call(peer.cluster_id, NAMED_CHECK, {'assertion': envelope}, 10)
    proof = federation._verify_response(peer, reply, request_id, kind=KIND + '-response')
    result = reply['result']
    c.exact(result, 'phase eligible assertion_sha256 member_sha256 tool_sha256')
    check(
        result['phase'] == 'preflight'
        and result['eligible'] is True
        and result['assertion_sha256'] == c.sha256(envelope),
        'peer_response_invalid',
        403,
    )
    c.digest_field(result['member_sha256'])
    c.digest_field(result['tool_sha256'])
    check(
        time_valid(peer.manifest.node(proof['served_by'])['certificate'])
        and issued <= federation.now() < packet['expires_ms'],
        'named_assertion_expired',
        403,
    )
    latest, again = await asyncio.to_thread(
        origin_permission, ops.owner, auth, federation.registry.peer(peer.cluster_id), resources
    )
    check(
        allowed(federation.registry.peer(peer.cluster_id).named_export, params['member_id']),
        'named_export_denied',
        403,
    )
    check(latest['revision'] == current['revision'] and alias == again, 'named_policy_changed', 403)
    federation._audit(
        'protected_named_peer_origin',
        dict(auth['principal'], display_name='Named operator'),
        request_id,
        peer,
        'diagnose',
        {
            'pairwise_alias': alias,
            'member_id': params['member_id'],
            'tool': TOOL,
            'assertion_sha256': c.sha256(envelope),
            'phase': 'preflight',
        },
    )
    return dict(
        result,
        peer_cluster_id=peer.cluster_id,
        member_id=params['member_id'],
        tool=TOOL,
        expires_ms=packet['expires_ms'],
    )


async def receive(federation, channel, params):
    ops = federation.ops
    check(enabled(ops), 'named_peer_unavailable', 403)
    c.exact(params, 'assertion')
    envelope = params['assertion']
    peer = federation.registry.peer(channel.peer_cluster_id)
    node = peer.manifest.node(channel.peer_node_id)
    packet = verify(envelope, node['certificate'], KIND)
    c.exact(
        packet,
        'origin target nonce alias action member_id tool arguments policy_revision issued_ms expires_ms',
    )
    origin = packet['origin']
    check(
        origin
        == {
            **peer.audience,
            'manifest_revision': peer.manifest.revision,
            'node_id': node['node_id'],
            'installation_id': node['installation_id'],
        }
        and time_valid(node['certificate'])
        and packet['target'] == ops.manifest.audience,
        'peer_audience_mismatch',
        403,
    )
    c.uuid_field(packet['alias'])
    c.uuid_field(packet['nonce'])
    c.ident(packet['member_id'])
    c.timestamp(packet['policy_revision'])
    c.timestamp(packet['issued_ms'])
    c.timestamp(packet['expires_ms'])
    c.validate_tool_arguments(TOOL, packet['arguments'])
    check(
        packet['action'] == 'diagnose' and packet['tool'] == TOOL and packet['policy_revision'] > 0,
        'peer_action_refused',
        403,
    )

    def current():
        now = federation.now()
        check(
            packet['issued_ms'] <= now < packet['expires_ms'] <= packet['issued_ms'] + TTL,
            'named_assertion_expired',
            403,
        )
        grant = federation.registry.peer(peer.cluster_id).grant
        check(allowed(grant, packet['member_id']), 'peer_grant_denied', 403)

    current()
    # A replayed preflight must not trigger repeated discovery. The cache is
    # only a per-ingress read guard; no resulting response can start an effect.
    check(packet['nonce'] not in federation.guard.nonces.get(peer.cluster_id, {}), 'peer_replay', 409)
    federation.guard._remember(peer.cluster_id, packet['nonce'], packet['expires_ms'])
    await federation.node.current(federation.node.node_id)
    attachment = ops.member_channels.get(packet['member_id'])
    check(attachment is not None, 'member_transport_unavailable', 503)
    member = attachment.protected_peer_binding
    check(member['member_id'] == packet['member_id'], 'foreign_member', 403)
    candidate = await ops._send(member, 'execution/named-catalog', {'arguments': packet['arguments']})
    c.exact(candidate, 'member tool_call')
    c.validate_tool(candidate['tool_call'])
    check(
        candidate['member'] == member
        and candidate['tool_call']['tool'] == TOOL
        and candidate['tool_call']['arguments'] == packet['arguments'],
        'named_catalog_changed',
        403,
    )
    current()
    result = {
        'phase': 'preflight',
        'eligible': True,
        'assertion_sha256': c.sha256(envelope),
        'tool_sha256': c.sha256(candidate['tool_call']),
        'member_sha256': c.sha256(member),
    }
    federation._audit(
        'protected_named_peer_check',
        {'issuer': 'peer-org', 'subject': packet['alias']},
        packet['nonce'],
        peer,
        'diagnose',
        {
            'member_id': packet['member_id'],
            'tool': TOOL,
            'phase': 'preflight',
            'assertion_sha256': result['assertion_sha256'],
        },
    )
    return federation._sign_response(KIND, packet, result, await federation._epoch())
