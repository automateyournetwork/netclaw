"""Fixed device observations with live NetBox classification and a separate enrolled member ceiling."""

import asyncio
import hashlib
from pathlib import Path
import re
import time
import uuid

from . import named_change_wire as journal, protected_contract as c, resource_catalog, resource_policy
from .ha.effect import CURRENT, EffectScope
from .local_accounts import digest as session_hash
from .named_delegation import enabled
from .protected_owner import private_file

SUMMARY = 'netbox-device-summary'
SHOW = 'pyats_run_show_command'
TOOLS = (SUMMARY, SHOW)
ASSERTION = 'netclaw.named.device-read.v1'
PERMIT = 'netclaw.named.device-read-permit.v1'
RESULT = 'netclaw.named.device-read-result.v1'
SCHEMAS = (ASSERTION, PERMIT, RESULT)
DEVICE = re.compile(r'([A-Za-z0-9][A-Za-z0-9_.:-]{0,100})/device-([1-9][0-9]{0,14})')
TTL = 60000


def ssh_adapter():
    return (Path(__file__).resolve().parents[4] / 'scripts' / 'named-device-tool-broker.py').read_bytes()


def ssh_profile_digest(call, adapter):
    return c.sha256({'tool_call': call, 'command_broker_sha256': hashlib.sha256(adapter).hexdigest()})


def validate_resources(rows, tool):
    c.require(tool in TOOLS and isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict))
    unit = rows[0]
    c.exact(unit, 'site device device_role tag device_group border member tool integration')
    c.require(unit['tool'] == [tool] and unit['integration'] == ['netbox' if tool == SUMMARY else 'ssh'])
    for key, values in unit.items():
        c.require(
            isinstance(values, list)
            and (len(values) <= 128 if key in ('device_group', 'tag') else len(values) == 1)
        )
        for value in values:
            c.ident(value)
    c.require(DEVICE.fullmatch(unit['device'][0]) is not None)
    return unit


def validate(schema, packet):
    if schema == ASSERTION:
        c.exact(
            packet,
            'operation_id subject revision border member device tool resources inventory_revision endpoint_digest issued_ms expires_ms',
        )
        c.validate_binding(packet['border'], 'border')
        c.validate_binding(packet['member'], 'member')
        c.uuid_field(packet['subject'])
        unit = validate_resources(packet['resources'], packet['tool'])
        c.require(
            unit['device'] == [packet['device']]
            and unit['border'] == [packet['border']['installation_id']]
            and unit['member'] == [packet['member']['member_id']]
        )
        c.digest_field(packet['endpoint_digest'])
        c.digest_field(packet['inventory_revision'])
        for k in ('issued_ms', 'expires_ms', 'revision'):
            c.timestamp(packet[k])
        c.require(packet['revision'] > 0 and 0 < packet['expires_ms'] - packet['issued_ms'] <= TTL)
    elif schema == PERMIT:
        c.exact(packet, 'operation_id assertion_sha256 challenge stage expires_ms')
        c.require(packet['stage'] in ('prepare', 'effect'))
        c.digest_field(packet['assertion_sha256'])
        c.uuid_field(packet['challenge'])
        c.timestamp(packet['expires_ms'])
    else:
        c.exact(packet, 'operation_id assertion_sha256 state output')
        c.digest_field(packet['assertion_sha256'])
        c.require(packet['state'] in ('succeeded', 'refused', 'outcome_unknown'))
        if packet['state'] == 'succeeded':
            c.require(isinstance(packet['output'], dict) and len(c.encode(packet['output'])) <= 32768)
        else:
            c.require(packet['output'] is None)
    c.uuid_field(packet['operation_id'])


def recovery_available(ops, role):
    directory = getattr(ops, 'named_state_dir', None)
    return (
        ops.role == role
        and not ops.open_lab
        and not hasattr(ops, 'manifest')
        and directory is not None
        and (directory / 'named-device-reads.json').is_file()
    )


def available(ops, role):
    return enabled(ops, role) and recovery_available(ops, role)


def resolve(ops, border, member, device, tool, subject=None, revision=0):
    c.require(isinstance(device, str) and DEVICE.fullmatch(device) and tool in TOOLS, 'device_unavailable', 404)
    cfg = c.decode(private_file(ops.named_state_dir / 'named-device-reads.json', 48 * 1024))
    c.exact(cfg, 'schema targets')
    c.require(
        type(cfg['schema']) is int and cfg['schema'] == 1 and isinstance(cfg['targets'], dict),
        'device_unavailable',
        404,
    )
    target = cfg['targets'].get(device) or {}
    c.exact(target, 'origin member tools')
    c.require(
        target['member'] == member and isinstance(target['tools'], dict) and tool in target['tools'],
        'device_unavailable',
        404,
    )
    endpoint = target['tools'][tool]
    c.digest_field(endpoint)
    instance, pk = DEVICE.fullmatch(device).groups()
    lookup = {
        'inventory_instance': instance,
        'inventory_origin': target['origin'],
        'devices': [int(pk)],
        'member': member,
        'tool': tool,
    }
    with resource_catalog.acting(subject, revision):
        rows, inventory_revision = resource_catalog.resolve_devices(ops.named_state_dir, lookup)
    unit = dict(rows[0], border=[border['installation_id']], integration=['netbox' if tool == SUMMARY else 'ssh'])
    validate_resources([unit], tool)
    if tool == SUMMARY:
        c.require(endpoint == c.sha256([SUMMARY, target['origin'], device]), 'device_endpoint_changed', 403)
    return [unit], inventory_revision, endpoint


def decision(ops, hashed, packet):
    result = ops.owner.local.resource_decision_hash(hashed, 'diagnose', packet['resources'])
    c.require(result['allowed'] and result['subject'] == packet['subject'], 'device_unavailable', 404)
    return result


def event(ops, packet, name, evidence=None):
    ops.owner.local.named_diagnostic_event(
        packet['subject'],
        packet['operation_id'],
        packet['resources'],
        packet['tool'],
        c.sha256([packet['tool'], packet['device']]),
        packet['revision'],
        name,
        evidence,
    )


def operation(ops, subject, nonce):
    resource_catalog.identifier(nonce)
    return str(
        uuid.uuid5(uuid.UUID(subject), 'netclaw.named.device/' + ops.identity['installation_id'] + '/' + nonce)
    )


async def start(ops, cookie, req):
    c.require(available(ops, 'border'), 'method_refused', 404)
    c.exact(req, 'action client_nonce member_id device tool')
    c.require(req['tool'] in TOOLS, 'device_unavailable', 404)
    principal = await asyncio.to_thread(ops.owner.session, cookie)
    subject = principal['principal']['subject']
    rid = operation(ops, subject, req['client_nonce'])
    previous = journal.get(ops, 'device-origin', rid)
    if previous:
        packet = c.decode(previous['assertion'])['payload']
        c.require(
            (packet['member']['member_id'], packet['tool'], packet['device'])
            == (req['member_id'], req['tool'], req['device']),
            'client_nonce_conflict',
            409,
        )
        return await status(ops, cookie, req['client_nonce'])
    try:
        rows, revision, endpoint = await asyncio.to_thread(
            resolve, ops, ops.identity, req['member_id'], req['device'], req['tool'], subject
        )
        packet = {'subject': subject, 'resources': rows}
        allow = await asyncio.to_thread(decision, ops, session_hash(cookie), packet)
        member = ops.named_change_binding(req['member_id'])
        ops._trust(member)
    except (ValueError, OSError, TypeError, KeyError):
        await asyncio.to_thread(
            ops.owner.local.named_diagnostic_event,
            subject,
            rid,
            [{'border': [ops.identity['installation_id']]}],
            'unclassified',
            c.sha256(['device-refused']),
            0,
            'refused',
        )
        raise c.ProtectedError('device_unavailable', 404) from None
    now = ops.now()
    packet.update(
        operation_id=rid,
        revision=allow['revision'],
        border=ops.identity,
        member=member,
        device=req['device'],
        tool=req['tool'],
        inventory_revision=revision,
        endpoint_digest=endpoint,
        issued_ms=now,
        expires_ms=min(now + TTL, allow['expires_ms']),
    )
    assertion = ops.signer(ASSERTION, packet)
    if journal.register(ops, 'device-origin', assertion, session_hash(cookie)):
        event(ops, packet, 'requested')
        try:
            reply = await ops._send(req['member_id'], 'execution/named-device-read', {'assertion': assertion})
            settle(ops, assertion, reply)
        except Exception:
            event(ops, packet, 'dispatch_unknown')
    return await status(ops, cookie, req['client_nonce'])


def verify_result(assertion, reply, certificate):
    packet = assertion['payload']
    c.require(c.key_id(certificate) == packet['member']['key_id'], 'device_result_mismatch', 403)
    result = c.verify(reply, certificate, RESULT)
    c.require(
        result['operation_id'] == packet['operation_id'] and result['assertion_sha256'] == c.sha256(assertion),
        'device_result_mismatch',
        403,
    )
    return result


def publish_original(ops, assertion, pending):
    digest, certificate, signature = pending
    c.require(digest == c.sha256(assertion), 'device_result_mismatch', 403)
    reply = c.decode(signature)
    result = verify_result(assertion, reply, certificate)
    packet = assertion['payload']
    event(ops, packet, result['state'], c.sha256(reply))
    journal.save_result(ops, 'device-origin', packet, reply)


def settle(ops, assertion, reply):
    packet = assertion['payload']
    certificate = ops._trust(packet['member'])
    verify_result(assertion, reply, certificate)
    pending = journal.pending_result(
        ops, packet['operation_id'], (c.sha256(assertion), certificate, c.encode(reply))
    )
    publish_original(ops, assertion, pending)


def check_status_scope(ops, cookie, packet):
    # Check the original scope and its current inventory classification before disclosure.
    try:
        live, _, _ = resolve(
            ops, packet['border'], packet['member']['member_id'], packet['device'], packet['tool'],
            packet['subject'], packet['revision'],
        )
        decision(ops, session_hash(cookie), dict(packet, resources=live))
        decision(ops, session_hash(cookie), packet)
    except (ValueError, OSError, TypeError, KeyError):
        raise c.ProtectedError('operation_not_found', 404) from None


async def status(ops, cookie, nonce):
    c.require(recovery_available(ops, 'border'), 'operation_not_found', 404)
    principal = await asyncio.to_thread(ops.owner.session, cookie)
    rid = operation(ops, principal['principal']['subject'], nonce)
    row = journal.get(ops, 'device-origin', rid)
    c.require(row, 'operation_not_found', 404)
    assertion = c.decode(row['assertion'])
    packet = c.verify(assertion, ops._trust(ops.identity), ASSERTION)
    c.require(packet['border'] == ops.identity, 'operation_not_found', 404)
    await asyncio.to_thread(check_status_scope, ops, cookie, packet)
    if not row['result']:
        try:
            pending = journal.pending_result(ops, rid)
            if pending:
                publish_original(ops, assertion, pending)
            else:
                member = packet['member']
                c.require(ops.named_change_binding(member['member_id']) == member, 'device_unavailable', 404)
                reply = await ops._send(
                    member['member_id'],
                    'execution/named-device-result',
                    {'operation_id': rid, 'assertion_sha256': c.sha256(assertion)},
                )
                c.require(ops.named_change_binding(member['member_id']) == member, 'device_unavailable', 404)
                settle(ops, assertion, reply)
            row = journal.get(ops, 'device-origin', rid)
        except Exception:
            pass
        await asyncio.to_thread(check_status_scope, ops, cookie, packet)
    event(ops, packet, 'status_read')
    if not row['result']:
        return {'operation_id': rid, 'state': 'outcome_unknown', 'output': None}
    result = c.decode(row['result'])['payload']
    return {k: result[k] for k in ('operation_id', 'state', 'output')}


def claim(ops, channel, req):
    c.require(available(ops, 'border'), 'method_refused', 404)
    c.exact(req, 'operation_id assertion_sha256 challenge stage')
    c.require(req['stage'] in ('prepare', 'effect'))
    c.uuid_field(req['operation_id'])
    c.uuid_field(req['challenge'])
    row = journal.get(ops, 'device-origin', req['operation_id'])
    c.require(row and not row['result'], 'device_claim_unavailable', 403)
    signed = c.decode(row['assertion'])
    packet = c.verify(signed, ops._trust(ops.identity), ASSERTION)
    ops._channel(channel, packet['member'])
    c.require(c.sha256(signed) == req['assertion_sha256'], 'device_claim_mismatch', 403)
    observed = resolve(ops, packet['border'], packet['member']['member_id'], packet['device'], packet['tool'],
                       packet['subject'], packet['revision'])
    c.require(
        observed == (packet['resources'], packet['inventory_revision'], packet['endpoint_digest']),
        'device_moved',
        403,
    )
    source = dict(
        packet,
        tool_call={'tool': packet['tool'], 'arguments_sha256': c.sha256([packet['tool'], packet['device']])},
    )
    if req['stage'] == 'effect':
        granted = ops.owner.local.named_diagnostic_admit(row['actor_session'], source, req['assertion_sha256'])
    else:
        c.require(packet['tool'] == SHOW, 'device_claim_mismatch', 403)
        granted = decision(ops, row['actor_session'], packet)
        c.require(granted['revision'] == packet['revision'], 'named_policy_changed', 403)
    return ops.signer(
        PERMIT, dict(req, expires_ms=min(ops.now() + 5000, granted['expires_ms'], packet['expires_ms']))
    )


def local_scope(ops, packet):
    cfg = c.decode(private_file(ops.named_state_dir / 'named-device-policy.json', 60 * 1024))
    c.exact(cfg, 'schema border bindings')
    c.require(
        type(cfg['schema']) is int
        and cfg['schema'] == 1
        and cfg['border'] == packet['border']
        and resource_policy.machine_permits(
            cfg['bindings'], packet['subject'], 'diagnose', packet['resources'], ops.now()
        ),
        'member_read_refused',
        403,
    )
    return c.sha256(cfg)


def machine_audit(ops, packet, event, **fields):
    principal = {
        'issuer': 'local',
        'subject': packet['subject'],
        'display_name': 'Named operator',
        'roles': ['operator'],
    }
    proof = ops.audit_writer(
        event,
        dict(
            operation_id=packet['operation_id'],
            principal=principal,
            member=packet['member'],
            action='diagnose',
            tool=packet['tool'],
            **fields,
        ),
    )
    c.require(isinstance(proof, str) and proof, 'audit_unavailable', 503)
    return proof


def original(ops, channel, req):
    c.require(recovery_available(ops, 'member'), 'method_refused', 404)
    c.exact(req, 'operation_id assertion_sha256')
    c.uuid_field(req['operation_id'])
    row = journal.get(ops, 'device-member', req['operation_id'])
    c.require(row and row['result'], 'operation_not_found', 404)
    signed = c.decode(row['assertion'])
    packet = signed['payload']
    ops._channel(channel, packet['border'])
    c.require(packet['member'] == ops.identity, 'operation_not_found', 404)
    c.require(c.sha256(signed) == req['assertion_sha256'], 'operation_not_found', 404)
    result = c.decode(row['result'])

    def record():
        return machine_audit(
            ops,
            packet,
            'protected_named_member_result',
            outcome=result['payload']['state'],
            result_sha256=c.sha256(result),
        )

    journal.ensure_result_audited(ops, packet['operation_id'], result, record)
    return result


async def read(ops, channel, req):
    c.require(available(ops, 'member'), 'method_refused', 404)
    c.exact(req, 'assertion')
    signed = req['assertion']
    border = getattr(channel, 'protected_peer_binding', None)
    ops._channel(channel, border)
    packet = c.verify(signed, ops._trust(border), ASSERTION)
    member = ops.identity
    c.require(packet['member'] == member and packet['border'] == border, 'foreign_device_read', 403)
    lookup = {'operation_id': packet['operation_id'], 'assertion_sha256': c.sha256(signed)}
    if not journal.register(ops, 'device-member', signed):
        return original(ops, channel, lookup)
    guard = None
    command_permitted = False
    try:
        baseline = local_scope(ops, packet)

        async def current_permit(stage):
            observed = await asyncio.to_thread(
                resolve, ops, border, member['member_id'], packet['device'], packet['tool']
            )
            c.require(
                observed == (packet['resources'], packet['inventory_revision'], packet['endpoint_digest']),
                'device_moved',
                403,
            )
            machine_audit(ops, packet, 'protected_named_member_admission')
            challenge = str(uuid.uuid4())
            started = time.monotonic()
            challenge_request = dict(lookup, challenge=challenge, stage=stage)
            permit = await channel.call('execution/named-device-claim', challenge_request)
            verified = c.verify(permit, ops._trust(border), PERMIT)
            c.require(all(verified[k] == v for k, v in challenge_request.items()), 'device_claim_mismatch', 403)

            def fresh():
                ops._channel(channel, border)
                c.require(
                    available(ops, 'member')
                    and local_scope(ops, packet) == baseline
                    and packet['issued_ms'] <= ops.now() < min(verified['expires_ms'], packet['expires_ms'])
                    and (time.monotonic() - started) < 5,
                    'device_claim_expired',
                    403,
                )
                return min(verified['expires_ms'] - ops.now(), 5000 - (time.monotonic() - started) * 1000) / 1000

            return fresh

        async def gate(invoke):
            nonlocal guard
            c.require(guard is None, 'device_claim_spent', 409)
            fresh = await current_permit('effect' if packet['tool'] == SUMMARY else 'prepare')
            fresh()
            guard = EffectScope('tool', fresh)
            token = CURRENT.set(guard)
            try:
                return await invoke()
            finally:
                guard.active = False
                CURRENT.reset(token)

        if packet['tool'] == SUMMARY:

            async def summary():
                guard.handoff('tool')
                latest = await asyncio.to_thread(
                    resolve, ops, border, member['member_id'], packet['device'], SUMMARY
                )
                c.require(
                    latest == (packet['resources'], packet['inventory_revision'], packet['endpoint_digest']),
                    'device_moved',
                    403,
                )
                resource = latest[0][0]
                return {k: resource[k] for k in ('device', 'site', 'device_role', 'device_group', 'tag')}

            output = await gate(summary)
        else:
            from .protected_runtime import invoke_pyats, private_directory
            from .protected_docker import validate_catalog_bindings

            wrapped = ops.config['runtime']
            adapter = ssh_adapter()
            matches = [
                p
                for p in wrapped.get('profiles', [])
                if p['tool_call']['tool'] == SHOW
                and ssh_profile_digest(p['tool_call'], adapter) == packet['endpoint_digest']
            ]
            c.require(len(matches) == 1, 'device_endpoint_changed', 403)
            selected = matches[0]
            call = selected['tool_call']
            c.require(
                call['arguments']['command'] == 'show version' and call['arguments']['retries'] == 1,
                'device_read_only',
                403,
            )
            runtime = selected['runtime']
            validate_catalog_bindings(runtime, {'model_profile': runtime['model_profile'], 'tool_call': call})
            directory = private_directory(ops.named_state_dir / 'named-device-evidence' / packet['operation_id'])
            from .named_command_gate import command_gate

            async def authorize_command():
                nonlocal command_permitted
                c.require(guard and guard.handed_off and not command_permitted, 'device_claim_spent', 409)
                fresh = await current_permit('effect')
                remaining = fresh()
                command_permitted = True
                return remaining

            async with command_gate(authorize_command) as connection:
                evidence = await invoke_pyats(
                    runtime['pyats'],
                    call['arguments'],
                    directory,
                    ha_required=True,
                    ha_admission=gate,
                    named_command=(connection, adapter),
                )
            text = evidence.get('raw_output')
            c.require(isinstance(text, str) and len(text.encode()) <= 30000, 'device_output_unavailable', 503)
            output = {'device': packet['device'], 'command': 'show version', 'output': text}
        c.require(guard and guard.handed_off, 'device_native_handoff_missing', 503)
        state = 'succeeded'
    except Exception:
        possibly_sent = command_permitted if packet['tool'] == SHOW else guard and guard.handed_off
        state = 'outcome_unknown' if possibly_sent else 'refused'
        output = None
    reply = ops.signer(RESULT, dict(lookup, state=state, output=output))
    journal.save_result(ops, 'device-member', packet, reply)
    return original(ops, channel, lookup)
