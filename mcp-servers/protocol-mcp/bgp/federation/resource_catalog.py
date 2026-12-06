"""Managed change templates and trusted, fresh NetBox resource resolution."""

import hashlib
import http.client
import re
import ssl
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from .protected_contract import ProtectedError, decode, digest_field, encode, exact, ident, require, timestamp

KEY = 'identity/resource-catalog'
EMPTY = {'revision': 0, 'plans': {}}
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}')


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value), 'invalid_catalog_identifier')
    return value


def _object_id(value):
    require(type(value) is int and 0 < value < 2**53, 'invalid_inventory_record')
    return value


def _origin(value):
    require(
        isinstance(value, str)
        and value.isascii()
        and all(33 <= ord(c) <= 126 for c in value)
        and not any(c in value for c in '@\\?#'),
        'invalid_inventory_origin',
    )
    origin = urlsplit(value)
    require(
        origin.scheme == 'https'
        and origin.hostname
        and origin.netloc
        and not origin.username
        and not origin.password
        and not origin.query
        and not origin.fragment
        and not origin.path
        and value == 'https://' + origin.netloc,
        'invalid_inventory_origin',
    )
    return origin


def validate_template(plan):
    leaf = isinstance(plan, dict) and (plan.get('tool'), plan.get('command_template')) == (
        'restconf-interface-description',
        'set-interface-description',
    )
    exact(
        plan,
        'member tool command_template parameters_sha256 baseline_sha256 rollback_sha256 '
        'inventory_origin inventory_instance devices change_ref expires_ms'
        + (' description_change' if leaf else ''),
    )
    ident(plan['member'])
    for field in ('tool', 'command_template', 'inventory_instance'):
        identifier(plan[field])
    for field in ('parameters_sha256', 'baseline_sha256', 'rollback_sha256'):
        digest_field(plan[field])
    _origin(plan['inventory_origin'])
    require(isinstance(plan['devices'], list) and 0 < len(plan['devices']) <= 16, 'invalid_inventory_record')
    devices = [_object_id(item) for item in plan['devices']]
    require(devices == sorted(set(devices)), 'invalid_inventory_record')
    if leaf:
        from .named_change_adapter import validate_intent, intent_sha256

        change = validate_intent(plan['description_change'])
        require(
            len(devices) == 1
            and change['device'] == f"{plan['inventory_instance']}/device-{devices[0]}"
            and plan['parameters_sha256'] == intent_sha256(change),
            'invalid_change_intent',
        )
    timestamp(plan['expires_ms'])
    cr = plan['change_ref']
    require(isinstance(cr, dict) and cr.get('mode') in ('production', 'local-lab'), 'invalid_change_ref')
    if cr['mode'] == 'production':
        exact(cr, 'mode number change_type ci_ids')
        require(
            isinstance(cr['number'], str) and re.fullmatch(r'CHG[0-9]{1,18}', cr['number']), 'invalid_change_ref'
        )
        identifier(cr['change_type'])
        targets = cr['ci_ids']
    else:
        exact(cr, 'mode id endpoint_ids')
        identifier(cr['id'])
        targets = cr['endpoint_ids']
    require(isinstance(targets, list) and len(targets) == len(devices), 'invalid_change_ref')
    for target in targets:
        identifier(target)
    require(len(set(targets)) == len(targets), 'invalid_change_ref')


def read_local(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='resource_catalog'").fetchone():
        return EMPTY
    row = db.execute('SELECT document FROM resource_catalog WHERE id=1').fetchone()
    return decode(row[0]) if row else EMPTY


def write_local(db, document):
    db.execute(
        'CREATE TABLE IF NOT EXISTS resource_catalog(id INTEGER PRIMARY KEY CHECK(id=1), document BLOB NOT NULL)'
    )
    db.execute('INSERT OR REPLACE INTO resource_catalog VALUES(1,?)', (encode(document),))


def publish(current, actor, policy, name, template, revision):
    require(
        policy
        and actor['roles'] == ['owner']
        and actor['subject'] in policy['managers']
        and actor['subject'] not in policy['suspended'],
        'policy_manager_required',
        403,
    )
    identifier(name)
    current = current or EMPTY
    require(type(revision) is int and revision == current['revision'] < 2**53 - 1, 'catalog_revision_changed', 409)
    plans = dict(current['plans'])
    if template is None:
        require(name in plans, 'unknown_plan', 404)
        del plans[name]
    else:
        validate_template(template)
        plans[name] = template
    updated = {'revision': revision + 1, 'plans': plans}
    require(len(plans) <= 128 and len(encode(updated)) <= 48 * 1024, 'catalog_capacity', 409)
    return updated


def _bound_digest(document, plan_id):
    template = document['plans'][plan_id]
    return hashlib.sha256(
        encode(['netclaw.change-template.v1', plan_id, document['revision'], template])
    ).hexdigest()


def matches_current(document, plan_id, plan):
    return bool(
        document
        and plan_id in document['plans']
        and plan.get('parameters_sha256') == _bound_digest(document, plan_id)
    )


def resolve_devices(directory, template):
    """Connect only to the installed origin. Device selection comes from the managed template."""
    from .protected_owner import private_directory, private_file

    cfg = decode(private_file(Path(directory) / 'resource-netbox.json', 65536))
    exact(cfg, 'origin instance ca_file token_file groups')
    require(
        (cfg['origin'], cfg['instance']) == (template['inventory_origin'], template['inventory_instance']),
        'inventory_authority_changed',
        409,
    )
    origin = _origin(cfg['origin'])
    groups = cfg['groups']
    require(isinstance(groups, dict) and len(groups) <= 128, 'invalid_inventory_record')
    for name, members in groups.items():
        identifier(name)
        require(isinstance(members, list) and len(members) <= 256, 'invalid_inventory_record')
        for member in members:
            _object_id(member)
    # Explicit private trust roots and token. Ignore user proxies, redirects and environment credentials.
    ca = Path(cfg['ca_file'])
    token_file = Path(cfg['token_file'])
    require(ca.is_absolute() and token_file.is_absolute(), 'invalid_inventory_credentials')
    private_directory(ca.parent)
    private_directory(token_file.parent)
    context = ssl.create_default_context(cadata=private_file(ca, 64 * 1024).decode('ascii'))
    token = private_file(token_file, 2048).decode('ascii').strip()
    require(token and all(33 <= ord(c) <= 126 for c in token), 'inventory_credential_unavailable', 503)
    scheme = 'Bearer' if token.startswith('nbt_') else 'Token'
    connection = http.client.HTTPSConnection(origin.hostname, origin.port or 443, timeout=4, context=context)
    resources, versions = [], []
    try:
        for device in template['devices']:
            connection.request(
                'GET',
                f'/api/dcim/devices/{device}/?fields=id,site,role,tags,last_updated',
                headers={'Authorization': scheme + ' ' + token, 'Accept': 'application/json'},
            )
            response = connection.getresponse()
            require(response.status == 200, 'inventory_unavailable', 503)
            row = decode(response.read(64 * 1024 + 1), 64 * 1024)
            require(
                isinstance(row, dict)
                and _object_id(row.get('id')) == device
                and isinstance(row.get('site'), dict)
                and isinstance(row.get('role'), dict)
                and isinstance(row.get('tags'), list)
                and len(row['tags']) <= 128
                and isinstance(row.get('last_updated'), str)
                and 0 < len(row['last_updated']) <= 80,
                'invalid_inventory_record',
            )
            prefix = cfg['instance'] + '/'
            resource = {
                'device': [f'{prefix}device-{device}'],
                'site': [prefix + 'site-' + str(_object_id(row['site'].get('id')))],
                'device_role': [prefix + 'role-' + str(_object_id(row['role'].get('id')))],
                'member': [template['member']],
                'tool': [template['tool']],
            }
            if 'description_change' in template:
                resource['integration'] = ['restconf']
            tags = set()
            for tag in row['tags']:
                require(isinstance(tag, dict), 'invalid_inventory_record')
                tags.add(prefix + 'tag-' + str(_object_id(tag.get('id'))))
            resource['tag'] = sorted(tags)
            member_groups = sorted(
                prefix + 'group-' + name for name, members in groups.items() if device in members
            )
            resource['device_group'] = member_groups
            resources.append(resource)
            versions.append(row['last_updated'])
    finally:
        connection.close()
    return resources, hashlib.sha256(encode([cfg['origin'], cfg['instance'], versions, resources])).hexdigest()


def resolve(document, name, nonce, subject, directory, now):
    identifier(name)
    identifier(nonce)
    template = (document or EMPTY)['plans'].get(name)
    require(template and now < template['expires_ms'], 'unknown_plan', 404)
    try:
        resources, inventory_revision = resolve_devices(directory, template)
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException):
        raise ProtectedError('inventory_unavailable', 503) from None
    ref = operation_id(subject, name, nonce)
    return {
        **{
            k: template[k]
            for k in (
                'member',
                'tool',
                'command_template',
                'baseline_sha256',
                'rollback_sha256',
                'change_ref',
                'expires_ms',
            )
        },
        **({'description_change': template['description_change']} if 'description_change' in template else {}),
        'operation_id': ref,
        'action': 'execute',
        'parameters_sha256': _bound_digest(document, name),
        'inventory_revision': inventory_revision,
        'resources': resources,
    }


def operation_id(subject, name, nonce):
    return str(uuid.uuid5(uuid.UUID(subject), identifier(name) + '/' + identifier(nonce)))
