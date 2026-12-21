"""Targeted MCP read adapters. Never infer negative decisions from missing lines."""
from __future__ import annotations

import ipaddress
import re

from . import acl, asa, route_evidence
from .model import instruction_like

_NAME = r'[A-Za-z0-9][A-Za-z0-9_.-]{0,47}'
_IFACE = r'[A-Za-z0-9][A-Za-z0-9_./:-]{0,79}'
_IP = r'([0-9.]{7,15})'


class ObservationError(ValueError):
    """Constant reason only. Never put provider text in a result or an error."""


def check(ok, reason='invalid_observation'):
    if not ok:
        raise ObservationError(reason)


def checked_response(record, device, command):
    check(isinstance(record, dict) and record.get('status') == 'completed'
          and record.get('device') == device and record.get('command') == command
          and record.get('partial', False) is False and record.get('outcome_unknown', False) is False)
    for flag in ('truncated', 'paginated', 'cut_by_character_budget', 'has_more', 'next_offset', 'preview'):
        check(record.get(flag) in (None, False), 'truncated_output')
    check(type(record.get('attempts_made', 1)) is int and record.get('attempts_made', 1) == 1)


def ios_route(record, *, tenant, device, vrf, address, now_ms, max_age_ms):
    """Revalidate the managed tool's same-capture projection at the point of use."""
    query = 'show ip route' + ('' if vrf == 'default' else ' vrf ' + vrf) + ' ' + address
    checked_response(record, device, query)
    check('attempts_made' in record)
    value, gap = route_evidence.validate_lookup(record.get('evidence'), tenant=tenant, device=device,
        vrf=vrf, destination=address, now_ms=now_ms, max_age_ms=max_age_ms)
    check(value and value['context']['command'] == query, gap or 'route_scope_mismatch')
    paths = [{'next_hop': p['next_hop'], 'interface': p['outgoing_interface']} for p in value['paths']]
    return {'disposition': 'tunnel' if paths[0]['next_hop'] is None else 'via',
            'prefix': value['prefix'], 'protocol': value['protocol'], 'paths': paths}


def asa_command(kind, flow, direction, selectors):
    check(direction in ('forward', 'return'))
    if kind == 'route.lookup':
        address = flow['destination' if direction == 'forward' else 'source']
        check(str(ipaddress.IPv4Address(address)) == address)
        return 'show route ' + address
    if kind == 'policy.binding':
        return 'show running-config access-group'
    if kind == 'policy.acl':
        check(re.fullmatch(_NAME, selectors.get('acl', '')))
        return 'show access-list ' + selectors['acl']
    if kind == 'nat.rules':
        # Accepted only for replay. A full NAT listing is never a live demand.
        return 'show nat detail'
    raise ObservationError('unsupported_observation')


def _asa_route(lines, context, address):
    check(len(lines) >= 6 and lines[0] == 'Routing Table: ' + context, 'route_scope_mismatch')
    entry = re.fullmatch('Routing entry for ' + _IP + ' ' + _IP, lines[1])
    source = re.fullmatch(r'Known via "(static|ospf|bgp|eigrp|rip)", distance [0-9]{1,3}, metric [0-9]{1,10}', lines[2])
    check(entry and source and lines[3] == 'Routing Descriptor Blocks:')
    net = ipaddress.IPv4Network((entry[1], entry[2]))
    check(str(net.netmask) == entry[2] and ipaddress.IPv4Address(address) in net, 'route_scope_mismatch')
    check(len(lines) % 2 == 0 and len(lines) <= 4 + 2 * route_evidence.MAX_PATHS)
    paths, selected = [], 0
    for pos in range(4, len(lines), 2):
        path = re.fullmatch(r'(\* )?' + _IP + ', via (' + _IFACE + ')', lines[pos])
        check(path and re.fullmatch(r'Route metric is [0-9]{1,10}, traffic share count is [0-9]{1,10}', lines[pos+1]))
        hop = ipaddress.IPv4Address(path[2])
        check(not hop.is_unspecified and not hop.is_multicast and int(hop) != 0xffffffff)
        selected += bool(path[1])
        item = {'next_hop': str(hop), 'interface': path[3]}
        check(item not in paths)
        paths.append(item)
    check(selected == 1)
    return dict(disposition='via', protocol=source[1], prefix=str(net), paths=paths)


def _inbound(lines, selectors, flow, complete):
    """A matching excerpt is useful without precedence or implicit-deny authority."""
    check(flow['protocol'] in ('tcp', 'udp', 'icmp'))
    check(ipaddress.ip_address(flow['source']).version == ipaddress.ip_address(flow['destination']).version == 4)
    def ports(key):
        value = flow.get(key)
        return None if value is None else (value, value)
    packet = acl.packet(flow['source'], flow['destination'], flow['protocol'],
                        ports('destination_port'), ports('source_port'))
    match = None
    previous = 0
    ordered = complete
    for text in lines:
        row = re.fullmatch(r'access-list (' + _NAME + r') line ([1-9][0-9]{0,8}) extended (.+)', text)
        check(row and row[1] == selectors['acl'] and int(row[2]) > previous)
        ordered = ordered and int(row[2]) == previous + 1
        previous = int(row[2])
        body = re.sub(r' \(hitcnt=[0-9]+\)(?: 0x[0-9a-fA-F]+)?$', '', row[3])
        check(not set(body.split()).intersection({'inactive', 'time-range', 'log', 'object', 'object-group'}))
        rule = acl.parse_entry(asa.rewrite_entry(body))
        check(rule and not rule.get('unsupported') and rule.get('action') in ('permit', 'deny'))
        applies = acl.entry_matches(rule, packet, {})
        check(applies is not None, 'incomplete_ordered_policy')
        if match is None and applies:
            match = dict(decision=rule['action'], interface=selectors['interface'],
                         rule=f'{row[1]}:{row[2]}', effective=ordered)
    check(match is not None, 'local_match_unresolved')
    return match


def asa_read(record, kind, *, resource, context, flow, direction, selectors, complete=False):
    """Consume an exact raw-response wrapper. Suppress any raw terminal or parser material."""
    try:
        command = asa_command(kind, flow, direction, selectors)
        checked_response(record, resource, command)
        check(record.get('parsed') is False and type(complete) is bool)
        raw = record.get('output')
        problem = route_evidence.capture_problem(raw)
        if problem:
            raise ObservationError(problem[1])
        check(not instruction_like(raw))
        lines = [line.strip() for line in raw.splitlines() if line.strip()]
        if kind == 'route.lookup':
            return _asa_route(lines, context, command.split()[-1])
        if kind == 'nat.rules':
            raise ObservationError('ordered_nat_dependencies_required')
        check(direction == 'forward' and re.fullmatch(_IFACE, selectors.get('interface', '')))
        if kind == 'policy.binding':
            bindings = []
            for line in lines:
                match = re.fullmatch(r'access-group (' + _NAME + ') (in|out) interface (' + _IFACE + ')', line)
                check(match)
                if match[2] == 'in' and match[3] == selectors['interface']:
                    bindings.append({'interface': match[3], 'acl': match[1]})
            check(len(bindings) == 1, 'binding_unresolved')
            return bindings[0]
        return _inbound(lines, selectors, flow, complete)
    except ObservationError:
        raise
    except (ValueError, TypeError, AttributeError, IndexError, KeyError, asa.AsaParseError):
        raise ObservationError('invalid_observation') from None
