"""Current, scoped inventory and ISE evidence for a team finding. All target selection is installation-owned."""
import base64
import hashlib
import http.client
import re
import ssl
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

from . import protected_contract as c, resource_catalog
from .protected_owner import private_file

TOOL = 'ise-authentication-observation'
INVENTORY = 'netbox-inventory'
INVENTORY_TOOL = 'netbox-device-summary'
PROFILE_FILE = 'team-knowledge-profiles.json'
MAX_BODY = 64 * 1024
WINDOW = 300
MAC = re.compile(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}')
VERSION = re.compile(r'[0-9][0-9A-Za-z._-]{0,63}')
ISE_FIELDS = ('inventory_origin inventory_instance device member classification origin '
              'policy_id condition_sha256 mac network_device failure_code')
FACT_FIELDS = ('policy_id', 'mac', 'network_device', 'failure_code', 'condition_sha256')


def valid(value):
    c.require(value, 'knowledge_facts_unavailable', 503)


def validate_classification(instance, classification):
    prefixes = {'site': 'site-', 'device_role': 'role-', 'device_group': 'group-', 'tag': 'tag-'}
    c.exact(classification, 'site device_role device_group tag')
    for key, values in classification.items():
        valid(isinstance(values, list) and (len(values) == 1 if key in ('site', 'device_role') else len(values) <= 128))
        for value in values:
            valid(isinstance(value, str) and len(value) <= 255 and value.startswith(instance + '/' + prefixes[key]))
        valid(len(values) == len(set(values)))
        classification[key] = sorted(values)


def profile_for(service, name):
    resource_catalog.identifier(name)
    config = c.decode(private_file(service.named_state_dir / PROFILE_FILE, MAX_BODY))
    c.exact(config, 'schema profiles')
    valid(type(config['schema']) is int and config['schema'] == 1 and
          isinstance(config['profiles'], dict) and len(config['profiles']) <= 128)
    profile = config['profiles'].get(name)
    valid(isinstance(profile, dict))
    resource_catalog._origin(profile.get('inventory_origin'))
    resource_catalog.identifier(profile.get('inventory_instance'))
    c.ident(profile.get('member'))   # a member id, e.g. risk/member
    if profile.get('kind') == INVENTORY:
        c.exact(profile, 'kind inventory_origin inventory_instance member targets')
        valid(isinstance(profile['targets'], list) and 0 < len(profile['targets']) <= 8)
        devices = []
        for target in profile['targets']:
            c.exact(target, 'device classification')
            devices.append(resource_catalog._object_id(target['device']))
            validate_classification(profile['inventory_instance'], target['classification'])
        valid(devices == sorted(set(devices)))
        return profile
    # Spec 209 FR-023: a Border profile names no credential; the member holds the ISE account.
    legacy = 'ca_file' in profile or 'credential_file' in profile
    c.exact(profile, ISE_FIELDS + (' ca_file credential_file' if legacy else ''))
    c.require(not (legacy and resource_catalog.is_border(service.named_state_dir)), 'integration_secret_on_border', 503)
    resource_catalog._origin(profile['origin'])
    resource_catalog._object_id(profile['device'])
    c.uuid_field(profile['policy_id'])
    c.digest_field(profile['condition_sha256'])
    valid(isinstance(profile['mac'], str) and MAC.fullmatch(profile['mac']))
    valid(isinstance(profile['failure_code'], str) and re.fullmatch(r'[1-9][0-9]{2,7}', profile['failure_code']))
    valid(isinstance(profile['network_device'], str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', profile['network_device']))
    for key in ('ca_file', 'credential_file') if legacy else ():
        valid(isinstance(profile[key], str) and Path(profile[key]).is_absolute())
    validate_classification(profile['inventory_instance'], profile['classification'])
    return profile


def scope(service, profile, row):
    generic = profile.get('kind') == INVENTORY
    return [dict(row, member=[profile['member']], border=[service.identity['installation_id']],
                 tool=[INVENTORY_TOOL if generic else TOOL], integration=['netbox' if generic else 'ise'])]


def inventory(service, profile):
    template = {'inventory_origin': profile['inventory_origin'], 'inventory_instance': profile['inventory_instance'],
                'member': profile['member'], 'devices': [profile['device']], 'tool': TOOL}
    rows, revision = resource_catalog.resolve_devices(service.named_state_dir, template)
    return scope(service, profile, rows[0]), revision


def inventory_set(service, profile, authorize=None):
    # Admit the complete target set first, then refresh authorization as each actual classification arrives.
    rows = [scope(service, profile, dict(t['classification'], device=[
        profile['inventory_instance'] + '/device-' + str(t['device'])]))[0] for t in profile['targets']]
    revisions = []
    for i, target in enumerate(profile['targets']):
        if authorize:
            authorize(rows)
        template = {'inventory_origin': profile['inventory_origin'], 'inventory_instance': profile['inventory_instance'],
                    'member': profile['member'], 'devices': [target['device']], 'tool': INVENTORY_TOOL}
        actual, version = resource_catalog.resolve_devices(service.named_state_dir, template)
        rows[i] = scope(service, profile, actual[0])[0]
        revisions.append(version)
    if authorize:
        authorize(rows)
    return rows, c.sha256(revisions)


def evidence_kind(rows):
    if not rows:
        return 'historical'
    if all(row['tool'] == [INVENTORY_TOOL] and row['integration'] == ['netbox'] for row in rows):
        return 'netbox-inventory'
    valid(len(rows) == 1 and rows[0]['tool'] == [TOOL] and rows[0]['integration'] == ['ise'])
    return 'ise-authentication'


def classify_version(service, profile):
    if profile == '':
        return [], ''
    try:
        selected = profile_for(service, profile)
        return inventory_set(service, selected) if selected.get('kind') == INVENTORY else inventory(service, selected)
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        raise c.ProtectedError('knowledge_facts_unavailable', 503) from None


def classify(service, profile):
    return classify_version(service, profile)[0]


def trust_roots(ca_file):
    # Anchor ordering and per-installation filenames do not identify a logical data source.
    context = ssl.create_default_context(cadata=private_file(ca_file, MAX_BODY).decode('ascii'))
    roots = sorted(hashlib.sha256(cert).hexdigest() for cert in context.get_ca_certs(binary_form=True))
    valid(roots)
    return roots


def inventory_trust(service):
    config = resource_catalog.inventory_config(service.named_state_dir)
    if 'member' in config:
        # The member's NetBox trust roots are bound into every inventory revision.
        return [config['origin'], config['instance'], config['member']]
    return trust_roots(config['ca_file'])


def validate_fact(fact):
    c.exact(fact, 'release policy_name policy_state condition_sha256 matched ise_roots_sha256')
    valid(isinstance(fact['release'], str) and VERSION.fullmatch(fact['release']))
    valid(isinstance(fact['policy_name'], str) and 0 < len(fact['policy_name']) <= 128)
    valid(fact['policy_state'] in ('enabled', 'disabled', 'monitor') and type(fact['matched']) is bool)
    c.digest_field(fact['condition_sha256'])
    c.digest_field(fact['ise_roots_sha256'])
    return fact


def ise_fact(profile, now):
    """The three fixed ISE reads, made where the ISE account is held (the member, or a legacy local profile)."""
    ise_anchor = trust_roots(profile['ca_file'])
    version = read_ise(profile, '/admin/API/mnt/Version', 'application/xml')
    release = version.findtext('version', '')
    valid(version.tag == 'product' and version.get('name') == 'Cisco Identity Services Engine' and
          VERSION.fullmatch(release) and version.findtext('type_of_node') in ('0', '1', '2'))
    policy = read_ise(profile, '/api/v1/policy/network-access/policy-set/' + profile['policy_id'],
                      'application/json').get('response')
    valid(isinstance(policy, dict) and policy.get('id') == profile['policy_id'] and
          isinstance(policy.get('name'), str) and 0 < len(policy['name']) <= 128 and
          policy.get('state') in ('enabled', 'disabled', 'monitor') and isinstance(policy.get('condition'), dict))
    condition = c.sha256(policy['condition'])
    path = f"/admin/API/mnt/AuthStatus/MACAddress/{profile['mac']}/{WINDOW}/1/All"
    event = read_ise(profile, path, 'application/xml')
    valid(trust_roots(profile['ca_file']) == ise_anchor)
    matched = bool(policy['state'] == 'enabled' and condition == profile['condition_sha256'] and
                   matches_event(event, profile, policy['name'], now))
    return validate_fact({'release': release, 'policy_name': policy['name'], 'policy_state': policy['state'],
                          'condition_sha256': condition, 'matched': matched,
                          'ise_roots_sha256': hashlib.sha256(c.encode(ise_anchor)).hexdigest()})


def read_ise(profile, route, media):
    origin = resource_catalog._origin(profile['origin'])
    ca = private_file(profile['ca_file'], MAX_BODY).decode('ascii')
    credentials = c.decode(private_file(profile['credential_file'], 2048))
    c.exact(credentials, 'username password')
    user, password = credentials['username'], credentials['password']
    valid(all(isinstance(item, str) and 0 < len(item) <= 512 and item.isprintable() for item in (user, password))
          and ':' not in user)
    token = base64.b64encode((user + ':' + password).encode()).decode('ascii')
    conn = http.client.HTTPSConnection(origin.hostname, origin.port or 443, timeout=3,
                                       context=ssl.create_default_context(cadata=ca))
    try:
        conn.request('GET', route, headers={'Authorization': 'Basic ' + token, 'Accept': media,
                                          'Cache-Control': 'no-cache, no-store'})
        response = conn.getresponse()
        valid(response.status == 200)
        raw = response.read(MAX_BODY + 1)
        valid(0 < len(raw) <= MAX_BODY)
        if media == 'application/json':
            return c.decode(raw, MAX_BODY)
        # Only UTF-8 with no DTD/entity declarations. Do not resolve external information.
        text = raw.decode('utf-8')
        valid('<!' not in text and '\x00' not in text)
        return ElementTree.fromstring(text)
    finally:
        conn.close()


def matches_event(doc, profile, policy_name, now):
    valid(doc.tag == 'authStatusOutputList')
    lists = doc.findall('authStatusList')
    if not lists:
        return False
    valid(len(lists) == 1 and lists[0].get('macAddress', '').upper() == profile['mac'])
    rows = lists[0].findall('authStatusElements')
    if not rows:
        return False
    # The fixed request asks for one most recent record for one MAC.
    valid(len(rows) == 1)
    event = rows[0]
    def field(name):
        values = event.findall(name)
        valid(len(values) <= 1)
        return (values[0].text or '') if values else ''
    observed = field('acs_timestamp')
    if not observed:
        return False
    stamp = datetime.fromisoformat(observed.replace('Z', '+00:00'))
    valid(stamp.tzinfo is not None)
    reason = re.fullmatch(r'([0-9]{3,8})(?:\s+[^\r\n]{1,512})?', field('failure_reason'))
    return bool(0 <= now - stamp.timestamp() * 1000 <= WINDOW * 1000 and
                field('failed') == 'true' and field('passed') == 'false' and
                field('calling_station_id').upper() == profile['mac'] and
                field('network_device_name') == profile['network_device'] and
                field('access_service') == policy_name and reason and reason[1] == profile['failure_code'])


def resolve(service, profile, authorize, *, include_inventory=False):
    """authorize checks the current caller's diagnose permission and raises on refusal."""
    if profile == '':
        return ([], '', False, '') if include_inventory else ([], '', False)

    def permit(rows):
        valid(callable(authorize))
        response = authorize(rows)
        c.require(response is None or response is True, 'knowledge_diagnostic_refused', 403)

    try:
        selected = profile_for(service, profile)
        anchor = inventory_trust(service)
        if selected.get('kind') == INVENTORY:
            rows, revision = inventory_set(service, selected, permit)
            # A target checked early in a batch can move while the remaining targets are read.
            valid(inventory_set(service, selected, permit) == (rows, revision))
            valid(profile_for(service, profile) == selected and inventory_trust(service) == anchor)
            matches = all(all(row[k] == v for k, v in target['classification'].items())
                          for row, target in zip(rows, selected['targets']))
            fingerprint = c.sha256([profile, selected, revision, anchor])
            result = rows, fingerprint, matches
            return (*result, revision) if include_inventory else result
        device = selected['inventory_instance'] + '/device-' + str(selected['device'])
        initial = scope(service, selected, dict(selected['classification'], device=[device]))
        permit(initial)
        rows, revision = inventory(service, selected)
        permit(rows)
        if 'ca_file' in selected:
            fact = ise_fact(selected, service.now())
        else:
            from .named_integration_read import knowledge_fact
            fact = validate_fact(knowledge_fact(service.named_state_dir, selected))
        permit(rows)
        valid(inventory(service, selected) == (rows, revision) and profile_for(service, profile) == selected and
              inventory_trust(service) == anchor)
        permit(rows)
        matched = (fact['policy_state'] == 'enabled' and fact['condition_sha256'] == selected['condition_sha256']
                   and fact['matched'])
        # Bind the reviewed predicate and authority, not a previous endpoint's timestamp or raw diagnostics.
        target = {key: value for key, value in selected.items() if key not in ('ca_file', 'credential_file', 'classification')}
        fingerprint = c.sha256([profile, target, revision, anchor, fact['ise_roots_sha256'], fact['release'],
                                fact['policy_name'], fact['policy_state'], fact['condition_sha256']])
        result = rows, fingerprint, matched
        return (*result, revision) if include_inventory else result
    except c.ProtectedError:
        raise
    except (OSError, ValueError, TypeError, KeyError, AttributeError, http.client.HTTPException, ElementTree.ParseError):
        raise c.ProtectedError('knowledge_facts_unavailable', 503) from None
