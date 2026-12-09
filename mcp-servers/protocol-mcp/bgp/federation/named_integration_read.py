"""Spec 209 FR-023 (A-07): integration reads happen at the member that holds the credential.

The Border signs a short assertion naming the principal, the devices and the purpose. The member
checks it against its own machine policy, reads NetBox with its own token and trust roots, and
returns a signed result. The Border verifies the member's signature, then the caller re-checks the
session's ``diagnose`` decision on the returned rows (the claim-back) before using them.
"""

import asyncio
import uuid
from pathlib import Path

from . import protected_contract as c, resource_catalog, resource_policy

INVENTORY = 'netclaw.named.inventory-resolve.v1'
INVENTORY_RESULT = 'netclaw.named.inventory-resolve-result.v1'
FACT = 'netclaw.named.knowledge-fact.v1'
FACT_RESULT = 'netclaw.named.knowledge-fact-result.v1'
SCHEMAS = (INVENTORY, INVENTORY_RESULT, FACT, FACT_RESULT)
METHOD = 'execution/named-inventory-resolve'
FACT_METHOD = 'execution/named-knowledge-fact'
TOOL = 'netbox-inventory'
FACT_TOOL = 'ise-authentication-observation'
# Member-side ceiling on ISE reads per principal, above the Border's verify limits (FR-024).
FACT_LIMIT, FACT_WINDOW_MS = 60, 600000
_FACTS = {}
PURPOSES = ('classify', 'verify')
TTL = 60000
WAIT_S = 20
MAX_DEVICES = 128
# Border configuration files that name an integration. None may carry a credential reference.
BORDER_FILES = ('resource-netbox.json', 'team-knowledge-profiles.json', 'named-servicenow.json')


def _secret_paths(value, path=''):
    if isinstance(value, dict):
        for key, item in value.items():
            here = f'{path}.{key}' if path else str(key)
            if key in resource_catalog.SECRET_FIELDS:
                yield here
            yield from _secret_paths(item, here)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from _secret_paths(item, f'{path}[{i}]')


def border_secrets(directory):
    """Every credential reference found in this Border's integration configuration."""
    found = []
    for name in BORDER_FILES:
        path = Path(directory) / name
        if not path.exists():
            continue
        try:
            data = c.decode(path.read_bytes())
        except (OSError, ValueError):
            found.append(name)
            continue
        found += [f'{name}:{where}' for where in _secret_paths(data)]
    return found


def refuse_border_secrets(directory):
    c.require(not border_secrets(directory), 'integration_secret_on_border', 503)


def _assertion_common(packet):
    c.uuid_field(packet['subject'])
    c.require(isinstance(packet['border'], dict) and isinstance(packet['member'], dict))
    c.require(type(packet['revision']) is int and 0 <= packet['revision'] < 2**53)
    for k in ('issued_ms', 'expires_ms'):
        c.timestamp(packet[k])
    c.require(0 < packet['expires_ms'] - packet['issued_ms'] <= TTL)


def validate(schema, packet):
    if schema == FACT:
        from .team_knowledge_facts import FACT_FIELDS, MAC
        c.exact(packet, 'operation_id subject revision border member profile issued_ms expires_ms')
        _assertion_common(packet)
        profile = packet['profile']
        c.exact(profile, ' '.join(FACT_FIELDS))
        c.uuid_field(profile['policy_id'])
        c.digest_field(profile['condition_sha256'])
        c.require(isinstance(profile['mac'], str) and MAC.fullmatch(profile['mac']) is not None)
        c.require(isinstance(profile['failure_code'], str) and profile['failure_code'].isdigit()
                  and 3 <= len(profile['failure_code']) <= 8)
        c.require(isinstance(profile['network_device'], str) and 0 < len(profile['network_device']) <= 128
                  and profile['network_device'].isprintable())
    elif schema == FACT_RESULT:
        from .team_knowledge_facts import validate_fact
        c.exact(packet, 'operation_id assertion_sha256 release policy_name policy_state condition_sha256 '
                        'matched ise_roots_sha256')
        c.digest_field(packet['assertion_sha256'])
        validate_fact({k: v for k, v in packet.items() if k not in ('operation_id', 'assertion_sha256')})
    elif schema == INVENTORY:
        c.exact(packet, 'operation_id subject revision border member purpose devices issued_ms expires_ms')
        _assertion_common(packet)
        c.require(packet['purpose'] in PURPOSES)
        c.require(isinstance(packet['devices'], list) and 0 < len(packet['devices']) <= MAX_DEVICES)
        for device in packet['devices']:
            resource_catalog._object_id(device)
    else:
        c.exact(packet, 'operation_id assertion_sha256 rows groups origin instance ca_roots_sha256')
        c.digest_field(packet['assertion_sha256'])
        raw = {k: packet[k] for k in ('rows', 'groups', 'origin', 'instance', 'ca_roots_sha256')}
        resource_catalog.validate_inventory(raw, [r.get('device') for r in packet['rows']
                                                  if isinstance(r, dict)])
    c.uuid_field(packet['operation_id'])


class StandaloneLink:
    """Border primitives of a standalone ProtectedOperations."""

    def __init__(self, ops):
        self.ops = ops

    @property
    def identity(self):
        return self.ops.identity

    def now(self):
        return self.ops.now()

    def sign(self, schema, packet):
        return self.ops.signer(schema, packet)

    def binding(self, member_id):
        member = self.ops.named_change_binding(member_id)
        c.require(isinstance(member, dict), 'inventory_unavailable', 503)
        return member

    async def certificate(self, member):
        return self.ops._trust(member)

    async def send(self, member, method, params):
        return await self.ops._send(member['member_id'], method, params)


class ClusterLink(StandaloneLink):
    """Border primitives of an HA ClusterBorderOperations node."""

    def now(self):
        return self.ops.owner.now()

    def sign(self, schema, packet):
        return c.sign(schema, packet, self.ops.node.private_key)

    def binding(self, member_id):
        channel = self.ops.member_channels.get(member_id)
        member = getattr(channel, 'protected_peer_binding', None)
        c.require(isinstance(member, dict) and member.get('member_id') == member_id, 'inventory_unavailable', 503)
        return member

    async def certificate(self, member):
        return (await self.ops.node.member_current(member))['certificate']

    async def send(self, member, method, params):
        return await self.ops._send(member, method, params)


async def relay(link, member_id, schemas, method, fields, actor):
    """Sign one assertion for member_id, send it, and return the member-signed result."""
    c.require(isinstance(actor, tuple) and len(actor) == 2, 'inventory_subject_required', 503)
    subject, revision = actor
    member = link.binding(member_id)
    now = link.now()
    packet = {'operation_id': str(uuid.uuid4()), 'subject': subject, 'revision': revision,
              'border': link.identity, 'member': member, **fields, 'issued_ms': now, 'expires_ms': now + TTL}
    assertion, result_schema = schemas
    validate(assertion, packet)
    signed = link.sign(assertion, packet)
    reply = await link.send(member, method, {'assertion': signed})
    certificate = await link.certificate(member)
    c.require('key_id' not in member or c.key_id(certificate) == member['key_id'], 'integration_result_mismatch', 403)
    result = c.verify(reply, certificate, result_schema)
    c.require(result['operation_id'] == packet['operation_id'] and result['assertion_sha256'] == c.sha256(signed),
              'integration_result_mismatch', 403)
    return {k: v for k, v in result.items() if k not in ('operation_id', 'assertion_sha256')}


async def request(link, cfg, devices, purpose, actor):
    return await relay(link, cfg['member'], (INVENTORY, INVENTORY_RESULT), METHOD,
                       {'purpose': purpose, 'devices': list(devices)}, actor)


async def fact_request(link, profile, actor):
    from .team_knowledge_facts import FACT_FIELDS
    return await relay(link, profile['member'], (FACT, FACT_RESULT), FACT_METHOD,
                       {'profile': {k: profile[k] for k in FACT_FIELDS}}, actor)


def knowledge_fact(directory, profile):
    """Border side: the member-held ISE observation for one knowledge profile."""
    run = _FACTS.get(resource_catalog._directory_key(directory))
    c.require(run is not None, 'knowledge_facts_unavailable', 503)
    return run(profile, resource_catalog.ACTOR.get())


def install(ops, directory, link=None):
    """Border startup: refuse any credential in integration configuration, then route inventory
    reads for this state directory through the named member. Call from the running event loop."""
    refuse_border_secrets(directory)
    link = link or StandaloneLink(ops)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:   # Built outside the daemon loop (tools, tests): delegated reads stay refused.
        loop = None

    def blocking(coroutine):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:  # A blocking wait on the loop thread would deadlock the relay.
            coroutine.close()
            raise c.ProtectedError('inventory_unavailable', 503)
        if loop is None or loop.is_closed():
            coroutine.close()
            raise c.ProtectedError('inventory_unavailable', 503)
        future = asyncio.run_coroutine_threadsafe(coroutine, loop)
        try:
            return future.result(WAIT_S)
        except c.ProtectedError:
            raise
        except Exception:  # noqa: BLE001 - timeout or transport failure: the read did not complete
            future.cancel()
            raise c.ProtectedError('inventory_unavailable', 503) from None

    def resolver(cfg, devices, purpose, actor):
        return blocking(request(link, cfg, devices, purpose, actor))

    def fact(profile, actor):
        return blocking(fact_request(link, profile, actor))

    _FACTS[resource_catalog._directory_key(directory)] = fact
    resource_catalog.register_remote(directory, resolver)
    return resolver


def _verified(ops, channel, req, schema):
    c.require(getattr(ops, 'role', 'member') == 'member' and getattr(ops, 'named_state_dir', None) is not None,
              'method_refused', 404)
    c.exact(req, 'assertion')
    signed = req['assertion']
    border = getattr(channel, 'protected_peer_binding', None)
    ops._channel(channel, border)
    packet = c.verify(signed, ops._trust(border), schema)
    c.require(packet['member'] == ops.identity and packet['border'] == border, 'foreign_integration_read', 403)
    c.require(packet['issued_ms'] <= ops.now() < packet['expires_ms'], 'integration_assertion_expired', 403)
    return signed, packet


def _audit(ops, packet, tool, **fields):
    principal = {'issuer': 'local', 'subject': packet['subject'], 'display_name': 'Named operator',
                 'roles': ['operator']}
    proof = ops.audit_writer('protected_named_integration_read', {
        'operation_id': packet['operation_id'], 'principal': principal, 'member': packet['member'],
        'action': 'read', 'tool': tool, **fields})
    c.require(isinstance(proof, str) and proof, 'audit_unavailable', 503)


def _policy(ops, packet, tool=TOOL, integration='netbox'):
    """The member's own machine policy must let this principal read the integration it holds."""
    from .protected_owner import private_file

    resource = [{'member': [ops.identity['member_id']], 'tool': [tool], 'integration': [integration]}]
    if getattr(ops, 'manifest', None) is not None:   # HA member: one policy for the whole group
        from .ha.named_change import domain

        cfg = c.decode(private_file(Path(ops.named_state_dir) / 'named-change-policy.json', 60 * 1024))
        c.exact(cfg, 'schema group bindings')
        scoped = type(cfg['schema']) is int and cfg['schema'] == 2 and cfg['group'] == domain(ops.manifest)
    else:
        cfg = c.decode(private_file(Path(ops.named_state_dir) / 'named-device-policy.json', 60 * 1024))
        c.exact(cfg, 'schema border bindings')
        scoped = type(cfg['schema']) is int and cfg['schema'] == 1 and cfg['border'] == packet['border']
    c.require(scoped and resource_policy.machine_permits(cfg['bindings'], packet['subject'], 'read', resource,
                                                         ops.now()), 'member_read_refused', 403)


def member_resolve(ops, channel, req):
    """Member side of execution/named-inventory-resolve."""
    signed, packet = _verified(ops, channel, req, INVENTORY)
    _policy(ops, packet)
    cfg = resource_catalog.inventory_config(ops.named_state_dir)
    raw = resource_catalog.read_netbox(cfg, packet['devices'])
    _audit(ops, packet, TOOL, purpose=packet['purpose'], devices_sha256=c.sha256(packet['devices']))
    return ops.signer(INVENTORY_RESULT, {'operation_id': packet['operation_id'],
                                         'assertion_sha256': c.sha256(signed), **raw})


def _fact_admit(ops, subject):
    """A bounded in-memory window per principal; refusals are not counted."""
    now = ops.now()
    window = getattr(ops, '_knowledge_fact_window', None)
    if window is None:
        window = ops._knowledge_fact_window = {}
    recent = [t for t in window.get(subject, ()) if now - t < FACT_WINDOW_MS]
    c.require(len(recent) < FACT_LIMIT, 'verify_rate_limited', 429)
    window[subject] = recent + [now]
    if len(window) > 4096:
        for key in [k for k, v in window.items() if not v or now - v[-1] >= FACT_WINDOW_MS]:
            window.pop(key, None)


def ise_config(directory):
    from .protected_owner import private_file

    cfg = c.decode(private_file(Path(directory) / 'named-ise.json', 8192))
    c.exact(cfg, 'origin ca_file credential_file')
    resource_catalog._origin(cfg['origin'])
    for key in ('ca_file', 'credential_file'):
        c.require(isinstance(cfg[key], str) and Path(cfg[key]).is_absolute(), 'knowledge_facts_unavailable', 503)
    return cfg


def member_fact(ops, channel, req):
    """Member side of execution/named-knowledge-fact: the fixed ISE reads with the member's own account."""
    from .team_knowledge_facts import ise_fact

    signed, packet = _verified(ops, channel, req, FACT)
    _policy(ops, packet, FACT_TOOL, 'ise')
    _fact_admit(ops, packet['subject'])
    fact = ise_fact(dict(packet['profile'], **ise_config(ops.named_state_dir)), ops.now())
    _audit(ops, packet, FACT_TOOL, profile_sha256=c.sha256(packet['profile']))
    return ops.signer(FACT_RESULT, {'operation_id': packet['operation_id'],
                                    'assertion_sha256': c.sha256(signed), **fact})
