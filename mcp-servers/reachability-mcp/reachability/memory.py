"""Reuse through the existing memory capability (spec 263, issue #481 AC11 and AC77).

NetClaw's memory MCP stores facts as (entity, key, value) with a validity time. This module turns a result
into such facts, and reads facts an agent retrieved back into an analysis. It never talks to the memory
server itself: the agent records with `memory_record_fact` and retrieves with `memory_get_facts`, so memory
keeps its own permissions, audit and lifecycle.

Rules:
- Current evidence always wins. A remembered reference flow is used only if it still works on the current
  evidence. Remembered VPN topology adds context and hypotheses; it never confirms a root cause.
- Every remembered item carries its age. One older than the freshness limit is reported as stale and is not
  used to prefer a reference.
"""

from __future__ import annotations

import ipaddress
import json

KEY_PREFIX = 'reachability.'
VPN_KEY = KEY_PREFIX + 'vpn.'
REFERENCE_KEY = KEY_PREFIX + 'reference'
VERDICT_KEY = KEY_PREFIX + 'verdict'
MAX_REMEMBERED = 64
MAX_VALUE = 4096


def flow_entity(request):
    """The memory entity for a flow: its source and destination, qualified by tenant and VRF when the request has them
    (spec 277, AC48), so overlapping addresses in two tenants or VRFs never share memory."""
    d = request.as_dict() if hasattr(request, 'as_dict') else request
    src = d['source']['original'] if isinstance(d.get('source'), dict) else d['source']
    dst = d['destination']['original'] if isinstance(d.get('destination'), dict) else d['destination']
    scope = '/'.join(x for x in (d.get('tenant'), d.get('vrf')) if x)
    return f'flow:{scope + ":" if scope else ""}{src}->{dst}'


def _vpn_key(v):
    if v.get('kind') == 'policy-based':
        return f"{VPN_KEY}{v.get('map')}.{v.get('seq')}"
    return f"{VPN_KEY}{v.get('interface')}"


def facts(result):
    """Memory-ready facts from a result: [{entity, key, value (JSON text), metadata}]."""
    observed = result.created_ms
    out = []
    for v in result.vpn or []:
        value = {'tenant': result.request.tenant, 'kind': v.get('kind'), 'interface': v.get('interface'), 'peers': v.get('peers', []),
                 'remote_prefixes': v.get('remote_prefixes', []), 'vrf': v.get('vrf'), 'state': v.get('state'),
                 'observed_ms': observed}
        out.append({'entity': v['device'], 'key': _vpn_key(v), 'value': json.dumps(value, sort_keys=True),
                    'metadata': {'source': 'reachability', 'analysis_id': result.id}})
    d = result.as_dict()
    for ref in result.references or []:
        if ref.get('usable'):
            r = ref['request']
            value = {'protocol': r.get('protocol'), 'destination_ports': r.get('destination_ports'),
                     'source': r['source']['original'], 'destination': r['destination']['original'],
                     'verdict': ref.get('verdict'), 'observed_ms': observed}
            out.append({'entity': flow_entity(d['request']), 'key': REFERENCE_KEY, 'value': json.dumps(value, sort_keys=True),
                        'metadata': {'source': 'reachability', 'analysis_id': result.id}})
    value = {'verdict': d['verdict'], 'scope': d['verdict_scope'], 'protocol': d['request'].get('protocol'),
             'destination_ports': d['request'].get('destination_ports'),
             'root_causes': [c.get('statement') for c in d['root_causes']][:3], 'observed_ms': observed}
    out.append({'entity': flow_entity(d['request']), 'key': VERDICT_KEY, 'value': json.dumps(value, sort_keys=True),
                'metadata': {'source': 'reachability', 'analysis_id': result.id}})
    return out


def _flatten(items):
    """Accept what the agent actually has: single facts, or whole `memory_get_facts` responses
    ({success, data: {entity, facts}} or {entity, facts}), whose facts carry the entity only at the top."""
    flat = []
    for item in items:
        body = item.get('data') if isinstance(item, dict) and isinstance(item.get('data'), dict) else item
        if isinstance(body, dict) and isinstance(body.get('facts'), list) and isinstance(body.get('entity'), str):
            flat += [dict(f, entity=body['entity']) if isinstance(f, dict) else f for f in body['facts']]
        else:
            flat.append(item)
    return flat


def parse(items, now_ms, max_age_ms):
    """Facts an agent retrieved, as {'references': [...], 'vpns': [...], 'verdicts': [...], 'rejected': n}. Accepts
    single facts (entity, key, value) or whole `memory_get_facts` responses; anything else is rejected."""
    out = {'references': [], 'vpns': [], 'verdicts': [], 'rejected': 0}
    if not isinstance(items, list):
        return out
    items = _flatten(items)
    for item in items[:MAX_REMEMBERED]:
        try:
            entity, key, raw = item['entity'], item['key'], item['value']
            if not (isinstance(entity, str) and isinstance(key, str) and key.startswith(KEY_PREFIX)):
                raise ValueError
            if not isinstance(raw, str) or len(raw) > MAX_VALUE:
                raise ValueError
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError
            observed = value.get('observed_ms')
            if type(observed) is not int:
                raise ValueError
            age = max(0, now_ms - observed)
            entry = dict(value, entity=entity, key=key, age_ms=age, stale=age > max_age_ms)
            if key == REFERENCE_KEY:
                ipaddress.ip_address(value['source']); ipaddress.ip_address(value['destination'])
                out['references'].append(entry)
            elif key.startswith(VPN_KEY):
                for prefix in value.get('remote_prefixes') or []:
                    ipaddress.ip_network(prefix, strict=False)
                out['vpns'].append(entry)
            elif key == VERDICT_KEY:
                out['verdicts'].append(entry)
            else:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            out['rejected'] += 1
    if len(items) > MAX_REMEMBERED:
        out['rejected'] += len(items) - MAX_REMEMBERED
    return out


def reference_requests(remembered, request):
    """Fresh remembered references for this flow, as reference dicts for `compare`, newest first."""
    entity = flow_entity(request)
    refs = sorted((r for r in remembered['references'] if r['entity'] == entity and not r['stale']),
                  key=lambda r: r['age_ms'])
    out = []
    for r in refs:
        ref = {'source': r['source'], 'destination': r['destination'], 'protocol': r.get('protocol') or 'tcp'}
        ports = r.get('destination_ports')
        if ports and ref['protocol'] != 'icmp':
            ref['port'] = int(str(ports).split(',')[0].split('-')[0])
        out.append(ref)
    return out


def apply(result, remembered):
    """Add what memory says to a finished result, without letting it override current evidence."""
    if remembered is None:
        return result
    d = result.request.as_dict()
    try:
        dst = ipaddress.ip_address(str(d['destination'].get('address') or d['destination'].get('original')).split('/')[0])
    except ValueError:
        dst = None
    current = {(v['device'], _vpn_key(v)): v for v in result.vpn or []}
    used = []
    other_tenant = [m for m in remembered['vpns'] if m.get('tenant') != d.get('tenant')]
    if other_tenant:
        result.limitations.append(f'{len(other_tenant)} remembered VPN fact(s) belong to another tenant (or none) and were ignored')
    for m in [m for m in remembered['vpns'] if m.get('tenant') == d.get('tenant')]:
        age_min = m['age_ms'] // 60000
        cur = current.get((m['entity'], m['key']))
        if cur is not None:
            changed = [f for f in ('peers', 'remote_prefixes', 'state') if (cur.get(f) or []) != (m.get(f) or [])]
            if changed:
                result.contributing.append({
                    'statement': f"VPN {m['key'][len(VPN_KEY):]} on {m['entity']} changed since it was remembered "
                                 f"{age_min} min ago ({', '.join(changed)})",
                    'classification': 'remembered vs operational', 'remembered': {f: m.get(f) for f in changed},
                    'current': {f: cur.get(f) for f in changed}})
            used.append(m['key'])
            continue
        if dst is not None and any(dst in ipaddress.ip_network(p, strict=False) for p in m.get('remote_prefixes') or []) \
                and result.verdict.value in ('INDETERMINATE', 'BLOCKED', 'CONDITIONAL'):
            result.hypotheses.append({
                'statement': f"memory: {dst} was behind VPN {m['key'][len(VPN_KEY):]} on {m['entity']} "
                             f"(peers {', '.join(m.get('peers') or []) or 'unknown'}, {age_min} min ago"
                             f"{', stale' if m['stale'] else ''}); collect {m['entity']} to confirm",
                'classification': 'remembered', 'confirms_root_cause': False})
            used.append(m['key'])
    for v in remembered['verdicts']:
        if v['entity'] == flow_entity(d) and v.get('verdict') != result.verdict.value:
            result.contributing.append({
                'statement': f"this flow was {v.get('verdict')} {v['age_ms'] // 60000} min ago and is {result.verdict.value} now",
                'classification': 'remembered vs current', 'remembered_root_causes': v.get('root_causes', [])})
    if remembered['rejected']:
        result.limitations.append(f"{remembered['rejected']} remembered item(s) were not reachability facts or were malformed and were ignored")
    stale = sum(1 for k in ('references', 'vpns') for m in remembered[k] if m['stale'])
    if stale:
        result.limitations.append(f'{stale} remembered item(s) are older than the freshness limit; they inform hypotheses only')
    result.memory = {'remembered_used': used, 'remembered_references': len(remembered['references']),
                     'remembered_vpns': len(remembered['vpns'])}
    return result
