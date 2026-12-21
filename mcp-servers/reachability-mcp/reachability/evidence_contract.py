"""Closed, data-only demand and observation contracts shared by the broker and named member."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import ipaddress
import json
import re

from .evidence_adapters import ObservationError, check
from .model import EvidenceClass, instruction_like
from .platforms import LABEL, canonical

CAPABILITIES = {
    'route.lookup': '', 'route.intent': '', 'forwarding.decision': '', 'neighbor.owner': 'ip interface',
    'inventory.discovery': 'ip interface', 'policy.binding': 'interface', 'policy.acl': 'interface acl',
    'nat.rules': 'ingress egress', 'nat.translation': 'ingress egress',
    'vpn.binding': 'interface', 'vpn.selectors': 'tunnel', 'vpn.state': 'tunnel',
    'state.return': '', 'fabric.contract': '', 'identity.session': '', 'policy.deployment': '', 'service.vip': '',
    'memory.reference': '', 'flow.observed': '', 'memory.vpn': '',
}
CONTROLS = {'policy', 'nat', 'vpn', 'fabric', 'identity', 'deployment', 'service'}
LIMITS = {'commands': 200, 'devices': 50, 'tools': 256, 'age_ms': 86400000, 'tokens': 200000, 'seconds': 600}
QUALITIES = {'complete', 'partial', 'truncated', 'conflicting', 'unavailable'}
IFACE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_./:-]{0,79}')
CLASS = frozenset(x.value for x in EvidenceClass)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def fields(value, required, optional=''):
    check(isinstance(value, dict) and set(required.split()) <= value.keys()
          and value.keys() <= set((required + ' ' + optional).split()), 'invalid_fields')


def number(n, lo=0, hi=2**53-1):
    check(type(n) is int and lo <= n <= hi, 'invalid_number')
    return n


def label(s, pattern=LABEL):
    check(isinstance(s, str) and pattern.fullmatch(s) and not instruction_like(s), 'invalid_label')
    return s


def boolean(b):
    check(type(b) is bool, 'invalid_boolean')


def address(s):
    try:
        check(isinstance(s, str) and '%' not in s and str(ipaddress.ip_address(s)) == s, 'invalid_address')
    except ValueError:
        raise ObservationError('invalid_address') from None
    return s


def network(prefix, expected=None):
    try:
        check(isinstance(prefix, str) and '%' not in prefix)
        net = ipaddress.ip_network(prefix)
        check(str(net) == prefix and (expected is None or ipaddress.ip_address(expected) in net))
        return net
    except ValueError:
        raise ObservationError('invalid_prefix') from None


def flow(value):
    fields(value, 'source destination protocol', 'source_port destination_port')
    src, dst = address(value['source']), address(value['destination'])
    check(src != dst and (':' in src) == (':' in dst), 'invalid_flow')
    proto = value['protocol']
    if proto in ('tcp', 'udp'):
        number(value.get('destination_port'), 1, 65535)
        if 'source_port' in value:
            number(value['source_port'], 1, 65535)
    else:
        check(proto == ('icmpv6' if ':' in src else 'icmp') and len(value) == 3, 'invalid_protocol')
    return deepcopy(value)


def from_request(request):
    value = dict(source=request.source.address, destination=request.destination.address,
                 protocol=request.protocol)
    check(not request.source.is_network and not request.destination.is_network, 'exact_hosts_required')
    for name, ports in (('source_port', request.source_ports), ('destination_port', request.destination_ports)):
        if ports is not None:
            check(ports.low == ports.high, 'exact_port_required')
            value[name] = ports.low
    return flow(value)


def _resource(resource):
    fields(resource, 'platform context controls', 'ingress addresses')
    check(label(resource['platform']).islower() and canonical(resource['platform'])==resource['platform'],
          'canonical_platform_required')
    label(resource['context'])
    controls = resource['controls']
    check(isinstance(controls, list) and len(controls) <= len(CONTROLS)
          and all(isinstance(x, str) and x in CONTROLS for x in controls)
          and len(set(controls)) == len(controls))
    if 'ingress' in resource:
        label(resource['ingress'], IFACE)
    check(not {'policy', 'nat'}.intersection(controls) or 'ingress' in resource, 'ingress_required')
    # Omitting a firewall or VIP dependency cannot turn the host into a plain router.
    if resource['platform'] in ('asa', 'ftd'):
        check({'policy','nat'} <= set(controls), 'firewall_controls_required')
    if resource['platform'] in ('bigip', 'netscaler'):
        check('service' in controls, 'vip_controls_required')
    if 'addresses' in resource:
        check(isinstance(resource['addresses'], list) and len(resource['addresses']) <= 64)
        for item in resource['addresses']:
            address(item)


def _binding(item, doc):
    fields(item, 'resource capability integration tool adapter commands tools', 'member')
    check(label(item['resource']) in doc['resources'] and label(item['capability']) in CAPABILITIES)
    label(item['integration'])
    if 'member' in item:
        label(item['member'], re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,199}'))
    label(item['tool'])
    number(item['commands'], 0, LIMITS['commands'])
    number(item['tools'], 1, LIMITS['tools'])
    adapter, cap = item['adapter'], item['capability']
    if adapter == 'pyats':
        check(item['tool'] == 'pyats_run_show_command' and item['commands'] == item['tools'] == 1)
        platform = doc['resources'][item['resource']]['platform']
        check((platform == 'iosxe' and cap == 'route.lookup')
              or (platform == 'asa' and cap in ('route.lookup', 'policy.acl', 'policy.binding')))
    elif adapter == 'memory':
        check(cap in ('memory.reference','memory.vpn') and item['tool']=='memory_get_facts'
              and item['commands']==0 and item['tools']==1)
    elif adapter == 'fact':
        # The provider must additionally advertise an exact read-only demand schema.
        check(re.fullmatch(r'(?:read|get|lookup|resolve)_[a-z][a-z0-9_]{0,60}', item['tool']))
    else:
        check(adapter == 'archive' and item['commands']==0)


def profile(doc):
    """A trusted, reviewed grant. Never accept one as a model tool argument."""
    fields(doc, 'schema id subject tenant vrf expires_ms entry mode limits flows resources bindings archive',
           'engine_sha256')
    number(doc['schema'], 1, 1)
    for k in ('id','subject','tenant','vrf','entry'):
        label(doc[k])
    number(doc['expires_ms'], 1)
    if 'engine_sha256' in doc:
        check(isinstance(doc['engine_sha256'], str) and re.fullmatch('[0-9a-f]{64}', doc['engine_sha256']))
    check(doc['mode'] in ('replay', 'adaptive'))
    fields(doc['limits'], ' '.join(LIMITS))
    for key, maximum in LIMITS.items():
        number(doc['limits'][key], 1 if key in ('seconds','age_ms','tokens') else 0, maximum)
    check(doc['limits']['tokens'] >= 128, 'result_budget_too_small')
    resources = doc['resources']
    check(isinstance(resources, dict) and 1 <= len(resources) <= 10000 and doc['entry'] in resources)
    for name, resource in resources.items():
        label(name)
        _resource(resource)
    check(isinstance(doc['flows'], list) and 1 <= len(doc['flows']) <= 256)
    check(len({digest(flow(f)) for f in doc['flows']}) == len(doc['flows']))
    check(isinstance(doc['bindings'], list) and len(doc['bindings']) <= 4096)
    keys = set()
    for item in doc['bindings']:
        _binding(item, doc)
        key = item['resource'], item['capability']
        check(key not in keys, 'ambiguous_binding')
        keys.add(key)
    check(isinstance(doc['archive'], list) and len(doc['archive']) <= 4096)
    check(len(encode(doc)) <= 4194304, 'profile_size')
    return deepcopy(doc)


def demand(doc, resource, capability, packet, direction='forward', selectors=None):
    check(label(resource) in doc['resources'] and label(capability) in CAPABILITIES, 'unsupported_capability')
    check(direction in ('forward', 'return'), 'invalid_direction')
    packet = flow(packet)
    check(packet in doc['flows'], 'flow_denied')
    selectors = {} if selectors is None else selectors
    fields(selectors, CAPABILITIES[capability])
    for key, value in selectors.items():
        if key == 'ip':
            address(value)
        else:
            label(value, IFACE if key in ('interface', 'ingress', 'egress') else LABEL)
    return {'tenant':doc['tenant'], 'vrf':doc['vrf'], 'context':doc['resources'][resource]['context'],
            'resource':resource, 'capability':capability, 'flow':packet, 'direction':direction,
            'selectors':deepcopy(selectors)}


def check_demand(doc, q):
    fields(q, 'tenant vrf context resource capability flow direction selectors')
    expected = demand(doc, q['resource'], q['capability'], q['flow'], q['direction'], q['selectors'])
    check(encode(q) == encode(expected), 'demand_mismatch')
    return expected


def _route(f, destination):
    fields(f, 'disposition paths', 'prefix protocol reconciliation')
    if 'reconciliation' in f:
        check(f['reconciliation'] in ('recovered', 'corroborated'))
    state = f['disposition']
    check(isinstance(f['paths'], list) and len(f['paths']) <= 32)
    if state == 'missing':
        check(not f['paths'] and len(f) == 2)
        return
    check(state in ('via', 'connected', 'drop', 'tunnel'))
    network(f.get('prefix'), destination)
    label(f.get('protocol'), re.compile(r'[A-Za-z][a-zA-Z0-9_.:-]{0,47}(?: [0-9.]{1,20})?'))
    check(bool(f['paths']) != (state == 'drop'))
    check(len({digest(p) for p in f['paths']}) == len(f['paths']))
    for path in f['paths']:
        fields(path, 'interface next_hop')
        label(path['interface'], IFACE)
        if state == 'via':
            ip = ipaddress.ip_address(address(path['next_hop']))
            check(not ip.is_unspecified and not ip.is_multicast and ip.version == ipaddress.ip_address(destination).version)
        else:
            check(path['next_hop'] is None)


def _fact(q, f):
    cap, sel, packet = q['capability'], q['selectors'], q['flow']
    target = packet['destination' if q['direction']=='forward' else 'source']
    if cap == 'route.lookup':
        _route(f, target)
    elif cap == 'forwarding.decision':
        fields(f,'action interface next_hop')
        check(f['action'] in ('deliver','forward','drop','unknown'))
        if f['action'] in ('drop','unknown'):
            check(f['interface'] is None and f['next_hop'] is None)
        else:
            label(f['interface'],IFACE)
            if f['next_hop'] is not None:
                check(f['action']=='forward')
                address(f['next_hop'])
    elif cap == 'route.intent':
        fields(f, 'prefix protocol next_hop interface dependency')
        network(f['prefix'], target)
        hop = ipaddress.ip_address(address(f['next_hop']))
        check(not hop.is_unspecified and not hop.is_multicast and not hop.is_loopback
              and hop.version==ipaddress.ip_address(target).version and str(hop)!=target)
        label(f['interface'], IFACE)
        label(f['protocol'])
        label(f['dependency'])
    elif cap in ('neighbor.owner', 'inventory.discovery'):
        fields(f, 'ip interface segment mac' + (' owner context ha' if cap=='inventory.discovery' else ''))
        check(f['ip'] == sel['ip'] and f['interface'] == sel['interface'])
        label(f['segment'])
        check(isinstance(f['mac'],str) and re.fullmatch(r'[0-9a-f]{2}(?::[0-9a-f]{2}){5}', f['mac'])
              and int(f['mac'][:2],16) % 2 == 0 and f['mac'] != '00:00:00:00:00:00')
        if cap == 'inventory.discovery':
            label(f['owner'])
            label(f['context'])
            check(f['ha'] in ('standalone','active','standby','ambiguous','unknown'))
    elif cap == 'policy.binding':
        fields(f, 'interface acl')
        check(f['interface'] == sel['interface'])
        label(f['acl'])
    elif cap == 'policy.acl':
        fields(f,'interface rule decision effective')
        check(f['interface'] == sel['interface'] and f['decision'] in ('permit','deny','unknown'))
        check(label(f['rule']).startswith(sel['acl'] + ':'))
        boolean(f['effective'])
    elif cap in ('identity.session','fabric.contract','policy.deployment','state.return'):
        fields(f,'decision rule effective')
        check(f['decision'] in ('permit','deny','unknown'))
        label(f['rule'])
        boolean(f['effective'])
    elif cap == 'nat.rules':
        fields(f,'action rule ordered translated')
        check(f['action'] in ('identity','exempt','translate','no_match'))
        label(f['rule'])
        boolean(f['ordered'])
        check((flow(f['translated']) != packet) == (f['action']=='translate'))
        check(f['translated']['protocol']==packet['protocol'])
    elif cap == 'nat.translation':
        fields(f,'translated reverse')
        flow(f['translated'])
        boolean(f['reverse'])
    elif cap in ('vpn.binding','memory.vpn'):
        fields(f,'tunnel mode remote')
        label(f['tunnel'])
        check(f['mode'] in ('policy','route'))
        network(f['remote'], target)
    elif cap == 'vpn.selectors':
        fields(f,'tunnel local remote')
        check(f['tunnel']==sel['tunnel'])
        network(f['local'])
        network(f['remote'])
    elif cap == 'vpn.state':
        fields(f,'tunnel state remote_visible')
        check(f['tunnel']==sel['tunnel'] and f['state'] in ('established','inactive','on_demand','unknown'))
        boolean(f['remote_visible'])
    elif cap == 'memory.reference':
        fields(f,'flow')
        flow(f['flow'])
    elif cap == 'flow.observed':
        fields(f,'outcome')
        check(f['outcome'] in ('success','failure','unknown'))
    elif cap == 'service.vip':
        fields(f,'vip backend healthy')
        check(address(f['vip'])==packet['destination'])
        check(flow(f['backend'])['protocol'] == packet['protocol'] and f['backend'] != packet)
        boolean(f['healthy'])
    else:
        raise ObservationError('unrecognized_fact')


def observation(item, binding, query, now_ms, max_age_ms):
    """Validate original coverage, provenance, class and selectors before disclosure."""
    fields(item, 'query integration tool capture observed_ms classification quality fact')
    check(encode(item['query']) == encode(query)
          and item['integration'] == binding['integration'] and item['tool'] == binding['tool'],
          'observation_scope_mismatch')
    label(item['capture'])
    check(item['classification'] in CLASS and item['quality'] in QUALITIES)
    check(0 <= now_ms - number(item['observed_ms'],1) <= max_age_ms, 'stale_evidence')
    fact = item['fact']
    if item['quality'] in ('truncated','conflicting','unavailable'):
        check(fact == {})
    else:
        _fact(query, fact)
    check(len(encode(item)) <= 12288, 'observation_size')
    return deepcopy(item)
