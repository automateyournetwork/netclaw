"""Scoped, offline validation of a targeted IOS XE IPv4 route observation.

No device handles, file paths or tool dispatch. Only a trusted collector can
associate an invocation with bytes. Never treat a model-supplied ID as proof.
"""
from __future__ import annotations

import ipaddress
import re
import time
from dataclasses import dataclass

from .platforms import LABEL

MAX_BYTES = 65536
MAX_LINES = 512
MAX_PATHS = 32
SCHEMA = 'netclaw.route-lookup.v1'
SCOPE = 'targeted_route_lookup'
RAW = 'raw_output_same_invocation'
GENIE = 'genie_parser'
USABLE = ('complete', 'recovered')
LIMITATIONS = ['Targeted lookup only. Routing table coverage is unknown.',
               'Forwarding, policy, return path and end-to-end communication are unverified.']

_COMMAND = re.compile(r'show ip route(?: vrf ([a-zA-Z0-9][a-zA-Z0-9_.:-]{0,63}))? ([0-9.]{7,15})')
_ENTRY = re.compile(r'Routing entry for ([0-9.]+/[0-9]{1,2})(?:, supernet)?')
_PROTOCOL = r'(?:static|bgp|ospf|eigrp|isis|rip)(?: [0-9.]{1,20})?'
_KNOWN = re.compile(r'Known via "(' + _PROTOCOL + r')", distance ([0-9]+), metric ([0-9]+)'
                    r'(?:, (?:candidate default path|type (?:internal|external|intra area|inter area)))?')
_INTERFACE = re.compile(r'[A-Za-z][A-Za-z-]{0,39}[0-9][A-Za-z0-9./:-]{0,55}')
_DESCRIPTOR = re.compile(r'(\* +)?([0-9.]+), (?:from ([0-9.]+), ([0-9wdhym:]+) ago, )?via (\S+)')
_VTI = re.compile(r'\* +directly connected, via (Tunnel[0-9]{1,10})')
_METRIC = re.compile(r'Route metric is ([0-9]+), traffic share count is ([0-9]+)')
_LAST = re.compile(r'Last update from [0-9.]+(?: on [A-Za-z0-9./:-]+)?, [0-9wdhym:]+ ago')
_VERSION = re.compile(r'[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}|unknown')


@dataclass(frozen=True)
class Invocation:
    invocation: str
    tenant: str | None
    device: str
    platform: str
    command: str
    observed_ms: int
    version: str


@dataclass(frozen=True)
class Capture:
    invocation: Invocation
    output: str
    truncated: bool = False


class _Gap(Exception):
    """All reasons are constant identifiers. Never interpolate device text."""

    def __init__(self, reason, quality='incomplete'):
        self.reason = reason
        self.quality = quality


def _require(ok, reason, quality='incomplete'):
    if not ok:
        raise _Gap(reason, quality)


def parse_command(command):
    """Return exact routing instance and queried host, or None before any I/O."""
    m = _COMMAND.fullmatch(command) if isinstance(command, str) else None
    if not m:
        return None
    try:
        return m[1] or 'default', str(ipaddress.IPv4Address(m[2]))
    except ValueError:
        return None


def context(call):
    """A projection of collector metadata. Never pass through free-form strings."""
    query = parse_command(call.command)
    if (not query or call.platform != 'iosxe' or not isinstance(call.device, str)
            or not LABEL.fullmatch(call.device) or type(call.observed_ms) is not int or call.observed_ms <= 0
            or not isinstance(call.invocation, str) or not re.fullmatch('[0-9a-f]{32}', call.invocation)
            or not isinstance(call.version, str) or not _VERSION.fullmatch(call.version)
            or (call.tenant is not None and (not isinstance(call.tenant, str) or not LABEL.fullmatch(call.tenant)))):
        return None
    return {'invocation': call.invocation, 'tenant': call.tenant, 'device': call.device, 'platform': call.platform,
            'command': call.command, 'vrf': query[0], 'destination': query[1], 'observed_ms': call.observed_ms,
            'parser': 'genie.iosxe.ShowIpRouteDistributor', 'version': call.version}


def _number(value):
    _require(type(value) in (str, int) and re.fullmatch(r'[0-9]{1,10}', str(value)), 'invalid_metric')
    _require(0 <= int(value) <= 4294967295, 'invalid_metric')
    return int(value)


def _ip(value):
    _require(isinstance(value, str), 'invalid_address')
    ip = ipaddress.IPv4Address(value)
    _require(not ip.is_multicast and not ip.is_unspecified and int(ip) != 0xffffffff, 'invalid_next_hop')
    return str(ip)


def _interface(value):
    _require(isinstance(value, str) and _INTERFACE.fullmatch(value), 'invalid_interface')
    return value


def capture_problem(output):
    """Check the envelope before invoking even the installed parser."""
    if not isinstance(output, str) or not output:
        return 'incomplete', 'raw_unavailable'
    if len(output) > MAX_BYTES or len(output.encode('utf-8', 'replace')) > MAX_BYTES or output.count('\n') >= MAX_LINES:
        return 'truncated', 'evidence_budget'
    if not output.strip():
        return 'incomplete', 'raw_unavailable'
    if re.search(r'--\s*more\s*--|<-->|\b(?:paginated|truncated)\b|\x08', output, re.I):
        return 'truncated', 'truncated_output'
    if re.search(r'[^\x20-\x7e\r\n\t]|\r(?!\n)', output):
        return 'incomplete', 'unsafe_terminal_text'
    return None


def _read_block(raw, ctx):
    """Match the entire entry. Never skip an unrecognized descriptor or metric."""
    lines = [(i, line.strip()) for i, line in enumerate(raw.splitlines(), 1) if line.strip()]
    _require(lines and len(lines) <= MAX_LINES, 'line_limit')
    if lines and lines[0][1] == ctx['command']:
        lines.pop(0)
    if lines and lines[-1][1] == ctx['device'] + '#':
        lines.pop()
    _require(lines, 'unfinished_route')
    if lines[0][1].startswith('Routing Table:'):
        _require(lines.pop(0)[1] == 'Routing Table: ' + ctx['vrf'], 'vrf_conflict', 'conflicting')
    _require(len(lines) >= 5, 'unfinished_route')
    entry = _ENTRY.fullmatch(lines.pop(0)[1])
    _require(entry, 'unsupported_route_format', 'unsupported')
    net = ipaddress.IPv4Network(entry[1])
    _require(ipaddress.IPv4Address(ctx['destination']) in net, 'destination_conflict', 'conflicting')
    source = lines.pop(0)[1]
    connected = source.endswith(' (connected)')
    known = _KNOWN.fullmatch(source.removesuffix(' (connected)'))
    _require(known, 'unsupported_route_source', 'unsupported')
    if _LAST.fullmatch(lines[0][1]):
        lines.pop(0)
    _require(lines.pop(0)[1] == 'Routing Descriptor Blocks:', 'missing_descriptor_block')
    _require(lines and len(lines) % 2 == 0, 'unfinished_descriptor')
    _require(len(lines) <= 2 * MAX_PATHS, 'path_limit', 'truncated')
    paths = []
    for index in range(0, len(lines), 2):
        number, descriptor = lines[index]
        d = _DESCRIPTOR.fullmatch(descriptor)
        m = _METRIC.fullmatch(lines[index + 1][1])
        if connected:
            tunnel = _VTI.fullmatch(descriptor)
            _require(tunnel and m and len(lines) == 2 and known[1] == 'static', 'unsupported_connected_route')
            paths.append({'next_hop': None, 'outgoing_interface': tunnel[1], 'selected': True,
                          'metric': _number(m[1]), 'share_count': _number(m[2]),
                          'descriptor_line': number, 'from': None, 'age': None})
            continue
        _require(d and m, 'unrecognized_descriptor')
        paths.append({'next_hop': _ip(d[2]), 'outgoing_interface': _interface(d[5]),
                      'selected': bool(d[1]), 'metric': _number(m[1]), 'share_count': _number(m[2]),
                      'descriptor_line': number, 'from': _ip(d[3]) if d[3] else None, 'age': d[4]})
    _require(sum(p['selected'] for p in paths) == 1, 'ambiguous_selection')
    _require(len({(p['next_hop'], p['outgoing_interface']) for p in paths}) == len(paths), 'duplicate_descriptor')
    return net, known, paths


def _associate(parsed, net, known, observed, ctx):
    """Use explicit parser positions. Index 0 is Genie's orphan metric bucket."""
    _require(isinstance(parsed, dict), 'parser_unavailable')
    for field in ('routing_table', 'vrf'):
        _require(parsed.get(field, ctx['vrf']) == ctx['vrf'], 'vrf_conflict', 'conflicting')
    entries = parsed.get('entry')
    _require(isinstance(entries, dict) and len(entries) == 1, 'ambiguous_entries')
    _require(str(net) in entries, 'prefix_conflict', 'conflicting')
    row = entries[str(net)]
    _require(isinstance(row, dict), 'invalid_entry')
    _require(row.get('ip') == str(net.network_address) and row.get('mask') == str(net.prefixlen),
             'prefix_conflict', 'conflicting')
    _require(row.get('known_via') == known[1] and _number(row.get('distance')) == _number(known[2])
             and _number(row.get('metric')) == _number(known[3]), 'route_source_conflict', 'conflicting')
    rows = row.get('paths')
    _require(isinstance(rows, dict) and 0 < len(rows) <= MAX_PATHS, 'missing_paths')
    by_index = {}
    for key, item in rows.items():
        _require(type(key) in (int, str) and re.fullmatch('0|[1-9][0-9]?', str(key))
                 and int(key) not in by_index and isinstance(item, dict), 'invalid_path_index')
        by_index[int(key)] = item
    if any(p['next_hop'] is None for p in observed):
        _require(set(by_index) == {1} and 'interface' in by_index[1]
                 and {'metric', 'share_count'} <= by_index[1].keys(), 'uncorroborated_static_tunnel')
    if set(by_index) == {0}:
        # A short descriptor never advances Genie 25.2's index. All its metric
        # lines overwrite bucket 0. Associate ONLY the terminal pair with it.
        _require(all(p['from'] is None for p in observed) and set(by_index[0]) == {'metric', 'share_count'},
                 'ambiguous_collapsed_paths')
        return [{} for _ in observed[:-1]] + [by_index[0]]
    _require(set(by_index) == set(range(1, len(observed) + 1)), 'ambiguous_path_indices')
    return [by_index[i] for i in range(1, len(observed) + 1)]


def _merge(observed, rows):
    paths = []
    recovered = False
    for raw, row in zip(observed, rows):
        path = {'descriptor_line': raw['descriptor_line'], 'sources': {}}
        for key, field, validate in (('nexthop', 'next_hop', _ip), ('interface', 'outgoing_interface', _interface),
                                     ('metric', 'metric', _number), ('share_count', 'share_count', _number)):
            present = row.keys() & {key, field}
            if present:
                for name in sorted(present):
                    _require(validate(row[name]) == raw[field], field + '_conflict', 'conflicting')
                source = GENIE
            else:
                recovered = True
                source = RAW
            path[field] = raw[field]
            path['sources'][field] = source
        for key in ('from', 'age', 'selected'):
            if key in row:
                _require(type(row[key]) is type(raw[key]) and row[key] == raw[key], key + '_conflict', 'conflicting')
        path['selected'] = raw['selected']
        path['sources']['selected'] = GENIE if 'selected' in row else RAW
        paths.append(path)
    return paths, 'recovered' if recovered else 'complete'


def reconcile(call, parsed, capture=None, *, now_ms=None, max_age_ms=900000, task='route_lookup'):
    """Validate only this task's fields. Add new task adapters explicitly in code."""
    result = {'schema': SCHEMA, 'scope': SCOPE, 'validation': 'deterministic',
              'paths': [], 'reasons': [], 'limitations': list(LIMITATIONS)}
    try:
        _require(task == 'route_lookup' and call.platform == 'iosxe' and parse_command(call.command),
                 'unsupported_method', 'unsupported')
        ctx = context(call)
        _require(ctx, 'invalid_context', 'rejected')
        result['context'] = ctx
        now = int(time.time() * 1000) if now_ms is None else now_ms
        _require(type(max_age_ms) is int and 0 <= now - call.observed_ms <= max_age_ms, 'observation_expired', 'stale')
        _require(isinstance(capture, Capture), 'raw_unavailable')
        _require(capture.invocation == call, 'invocation_mismatch', 'rejected')
        _require(capture.truncated is False, 'truncated_output', 'truncated')
        problem = capture_problem(capture.output)
        if problem:
            raise _Gap(problem[1], problem[0])
        net, known, observed = _read_block(capture.output, ctx)
        rows = _associate(parsed, net, known, observed, ctx)
        paths, quality = _merge(observed, rows)
        result.update(prefix=str(net), protocol=known[1], paths=paths, quality=quality)
    except _Gap as gap:
        result.update(quality=gap.quality, reasons=[gap.reason])
    except (TypeError, ValueError, AttributeError, OverflowError):
        result.update(quality='incomplete', reasons=['malformed_route'])
    return result


def validate_lookup(item, *, tenant, device, vrf, destination, now_ms, max_age_ms):
    """Re-check a normalized operator snapshot. Matching an ID does not authorize access.

    Returns (validated projection, limitation). Out-of-scope observations are
    indistinguishable from absent ones, including counts, names and errors.
    """
    import copy

    ctx = item.get('context') if isinstance(item, dict) else None
    if (not isinstance(ctx, dict) or 'tenant' not in ctx or ctx['tenant'] != tenant
            or ctx.get('vrf') != vrf or ctx.get('destination') != destination
            or (device is not None and ctx.get('device') != device)):
        return None, None
    try:
        call = Invocation(*(ctx[k] for k in Invocation.__annotations__))
        if context(call) != ctx or item.get('schema') != SCHEMA or item.get('scope') != SCOPE:
            return None, 'invalid'
        if not 0 <= now_ms - call.observed_ms <= max_age_ms:
            return None, 'stale'
        quality = item.get('quality')
        if quality not in USABLE:
            return None, quality if quality in ('conflicting', 'incomplete', 'unsupported',
                                                  'truncated', 'stale', 'rejected') else 'invalid'
        expected = {'schema', 'scope', 'validation', 'context', 'prefix', 'protocol', 'quality',
                    'paths', 'reasons', 'limitations'}
        if (set(item) != expected or item['limitations'] != LIMITATIONS or item['reasons'] != []
                or item['validation'] != 'deterministic' or not re.fullmatch(_PROTOCOL, item['protocol'])
                or not isinstance(item['prefix'], str)):
            return None, 'invalid'
        net = ipaddress.IPv4Network(item['prefix'])
        if str(net) != item['prefix'] or ipaddress.IPv4Address(destination) not in net:
            return None, 'invalid'
        paths = item['paths']
        if not isinstance(paths, list) or not 1 <= len(paths) <= MAX_PATHS:
            return None, 'invalid'
        fields = {'next_hop', 'outgoing_interface', 'metric', 'share_count', 'selected'}
        last, recovered, unique = 0, False, set()
        for path in paths:
            if (not isinstance(path, dict) or set(path) != fields | {'sources', 'descriptor_line'}
                    or not isinstance(path['sources'], dict) or set(path['sources']) != fields
                    or any(v not in (RAW, GENIE) for v in path['sources'].values())
                    or type(path['selected']) is not bool or type(path['descriptor_line']) is not int
                    or not last < path['descriptor_line'] <= MAX_LINES):
                return None, 'invalid'
            last = path['descriptor_line']
            recovered |= any(path['sources'][f] == RAW for f in fields - {'selected'})
            interface = _interface(path['outgoing_interface'])
            if path['next_hop'] is None:
                if (item['protocol'] != 'static' or len(paths) != 1 or not re.fullmatch(r'Tunnel[0-9]{1,10}', interface)
                        or path['sources']['next_hop'] != RAW or any(path['sources'][k] != GENIE
                            for k in ('outgoing_interface', 'metric', 'share_count'))):
                    return None, 'invalid'
                unique.add((None, interface))
            else:
                unique.add((_ip(path['next_hop']), interface))
            for k in ('metric', 'share_count'):
                if type(path[k]) is not int or _number(path[k]) != path[k]:
                    return None, 'invalid'
        if (len(unique) != len(paths) or sum(p['selected'] for p in paths) != 1
                or recovered != (quality == 'recovered')):
            return None, 'invalid'
        return copy.deepcopy(item), None
    except (KeyError, TypeError, ValueError, _Gap):
        return None, 'invalid'
