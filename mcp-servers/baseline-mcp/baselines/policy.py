"""Reviewable requirements and deterministic, additive policy resolution."""
from __future__ import annotations

import ipaddress
import re
from copy import deepcopy

from .schema import (Error, digest, encode, fact_value, fields, fingerprint, ident,
                     integer, literal, require, resource_id, safe, sequence, text, typed)

SCOPE = ('platform', 'role', 'service', 'resource')
KINDS = ('configuration', 'inventory', 'operational', 'route_lookup', 'workflow')
OPERATORS = ('equals', 'contains', 'one_of', 'set_equals', 'prefix_set', 'min', 'max',
             'present', 'absent', 'name')


def _scope(scope):
    fields(scope, '', ' '.join(SCOPE))
    for key, value in scope.items():
        resource_id(value) if key == 'resource' else ident(value)


def definition(data):
    """Only literal, finite rules. An unsupported method is explicitly unassessed."""
    fields(safe(data), 'id scope rules', 'names services')
    ident(data['id'])
    _scope(data['scope'])
    names = data.get('names', {})
    require(isinstance(names, dict) and len(names) <= 16, 'invalid_names')
    if names or 'services' in data:
        from .service import check_services
        check_services(names, data.get('services', []))
    seen = set()
    for rule in sequence(data['rules'], 96):
        fields(rule, 'id fact op severity mode evidence', 'value scope')
        rid = ident(rule['id'])
        require(rid not in seen, 'duplicate_rule')
        seen.add(rid)
        ident(rule['fact'])
        op = ident(rule['op'])
        require(rule['severity'] in ('critical', 'high', 'medium', 'low', 'info')
                and rule['mode'] in ('mandatory', 'advisory') and rule['evidence'] in KINDS, 'invalid_rule')
        _scope(rule.get('scope', {}))
        require(all(data['scope'].get(k, v) == v for k, v in rule.get('scope', {}).items()), 'contradictory_scope')
        val = rule.get('value')
        if op in ('present', 'absent'):
            require('value' not in rule)
        elif op in ('min', 'max'):
            integer(val)
        elif op in ('set_equals', 'one_of', 'prefix_set'):
            sequence(val, 64, 1)
            fact_value(val)
            if op == 'prefix_set':
                typed(val, {'type': 'prefixes'})
        elif op == 'name':
            require(ident(val) in names, 'unknown_name')
        elif op == 'contains':
            literal(val)
        else:
            fact_value(val)
    require(seen or data.get('services'), 'empty_definition')
    return deepcopy(data)


def revision(data, tenant):
    checked = definition(data)
    if tenant == 'organization':
        # Publication across tenants only includes generic policy. No resource
        # references, source records, concrete addresses or workflow bindings.
        require('resource' not in checked['scope'] and not checked.get('services')
                and not any('resource' in rule.get('scope', {}) for rule in checked['rules'])
                and not re.search(rb'(?:[0-9]{1,3}\.){3}[0-9]{1,3}|[a-f0-9]*:[a-f0-9]*:', encode(checked), re.I),
                'private_scope')
    return {'tenant': ident(tenant), 'version': fingerprint([tenant, checked]), 'definition': checked}


def _matches(scope, resource, service):
    actual = {'resource': resource['id'], 'platform': resource['platform'],
              'role': resource['role'], 'service': service}
    return all(actual[k] == v for k, v in scope.items())


def _incompatible(a, b):
    if a['fact'] != b['fact'] or a['evidence'] != b['evidence']:
        return False
    x, y = a['op'], b['op']
    av, bv = a.get('value'), b.get('value')
    if x == 'absent' or y == 'absent':
        return x != y
    if x == y == 'equals':
        return encode(av) != encode(bv)
    if x == y and x in ('one_of', 'set_equals', 'prefix_set'):
        left, right = set(map(encode, av)), set(map(encode, bv))
        return left.isdisjoint(right) if x == 'one_of' else left != right
    for p, q in ((a, b), (b, a)):
        if p['op'] == 'min' and q['op'] == 'max':
            return p['value'] > q['value']
        if p['op'] == 'equals' and q['op'] == 'one_of':
            return encode(p['value']) not in map(encode, q['value'])
        if p['op'] == 'equals' and q['op'] in ('min', 'max'):
            return type(p['value']) is not int or (p['value'] < q['value'] if q['op'] == 'min'
                                                   else p['value'] > q['value'])
        if p['op'] == 'contains' and q['op'] in ('equals', 'set_equals'):
            return not isinstance(q['value'], list) or encode(p['value']) not in map(encode, q['value'])
    return False


def resolve(versions, resource, service=None):
    """Select exact scopes. Retain every mandatory obligation, never last-writer-wins."""
    applicable, conflicts, rules, services, seen = [], [], [], {}, set()
    for item in sequence(versions, 64):
        fields(item, 'tenant version definition')
        if item['tenant'] not in (resource['tenant'], 'organization'):
            continue
        checked = revision(item['definition'], item['tenant'])
        require(checked['version'] == digest(item['version']), 'revision_mismatch')
        data = checked['definition']
        if not _matches(data['scope'], resource, service):
            continue
        key = (item['tenant'], data['id'])
        require(key not in seen, 'ambiguous_active_version')
        seen.add(key)
        rank = (item['tenant'] != 'organization', len(data['scope']), data['id'])
        applicable.append((rank, checked))
    for _, item in sorted(applicable):
        data = item['definition']
        source = {'baseline': data['id'], 'version': item['version'], 'tenant': item['tenant']}
        for rule in data['rules']:
            if not _matches(rule.get('scope', {}), resource, service):
                continue
            current = dict(rule, **source)
            if rule['op'] == 'name':
                current['convention'] = data['names'][rule['value']]
            for prior in rules:
                if 'mandatory' not in (prior['mode'], current['mode']):
                    continue
                same = prior['id'] == current['id']
                weaker = same and (prior['fact'] != current['fact'] or prior['evidence'] != current['evidence']
                                    or (prior['mode'] == 'mandatory' and current['mode'] == 'advisory'))
                if weaker or _incompatible(prior, current):
                    require(len(conflicts) < 64, 'conflict_limit')
                    conflicts.append({'reason': 'weakening' if weaker else 'incompatible_rules',
                                      'rules': [r['version'] + '/' + r['id'] for r in (prior, current)]})
            rules.append(current)
            require(len(rules) <= 256, 'rule_limit')
        for spec in data.get('services', []):
            if service and spec['id'] != service:
                continue
            if spec['id'] in services:
                conflicts.append({'reason': 'ambiguous_service', 'service': spec['id']})
            else:
                services[spec['id']] = dict(spec, names=data.get('names', {}), **source)
    return {'rules': rules, 'conflicts': conflicts, 'services': services}


def ios_fact(line):
    """Supported management facts only. Unmatched lines make no assertion."""
    m = re.fullmatch(r'ip ssh version ([12])', line, re.I)
    if m:
        return 'ssh.version', int(m[1])
    m = re.fullmatch(r'(ntp server|logging host) ([0-9.]+)', line, re.I)
    if m:
        try:
            return ('ntp.servers' if m[1].lower() == 'ntp server' else 'logging.hosts'), str(ipaddress.IPv4Address(m[2]))
        except ValueError:
            return None
    if line.lower() in ('no ip http server', 'ip http server'):
        return 'http.enabled', not line.lower().startswith('no ')
    return None


def _requirement(line, kind):
    if kind == 'reference':
        return ios_fact(line)
    line = line.rstrip('.')
    m = re.fullmatch(r'(?:require |use )?ssh (?:must use |requires? )?version ([12])', line, re.I)
    if m:
        return 'ssh.version', int(m[1])
    m = re.fullmatch(r'(?:require )?(ntp server|logging host) ([0-9.]+)', line, re.I)
    if m:
        return ios_fact(' '.join(m.groups()))
    if line.lower() in ('disable http', 'http must be disabled'):
        return 'http.enabled', False
    m = re.fullmatch(r'require ([a-zA-Z0-9_.-]+) *= *([a-zA-Z0-9_.-]+)', line, re.I)
    if m:
        return ident(m[1]), integer(int(m[2])) if m[2].isdigit() else text(m[2])
    return None


def candidate(name, kind, reference, content):
    """Convert a bounded supported subset. Never persist original text or guessed answers."""
    ident(name)
    text(ident(reference))
    require(kind in ('request', 'markdown', 'reference') and isinstance(content, str)
            and len(content) <= 32768 and content.count('\n') <= 511, 'invalid_source')
    questions, sources, rules = [], {}, []
    for number, raw in enumerate(content.splitlines(), 1):
        line = raw.strip()
        if not line or line == '!' or (kind == 'markdown' and line.startswith('#')):
            continue
        try:
            pair = _requirement(text(line.lstrip('-* ')), kind)
        except (Error, ValueError):
            pair = None
        if not pair:
            questions.append({'line': number, 'reason': 'clarify_or_exclude_unsupported_text'})
            continue
        fact, value = pair
        rid = f'rule-{number}'
        rule = {'id': rid, 'fact': fact, 'value': value, 'evidence': 'configuration',
                'mode': 'mandatory' if kind != 'reference' else 'advisory', 'severity': 'medium',
                'op': 'contains' if fact in ('ntp.servers', 'logging.hosts') else 'equals'}
        if any(_incompatible(prior, rule) for prior in rules):
            questions.append({'line': number, 'reason': 'contradictory_requirement'})
        require(len(rules) < 96, 'rule_limit')
        rules.append(rule)
        sources[rid] = {'kind': kind, 'reference': reference, 'line': number}
    if not rules:
        questions.append({'reason': 'supply_supported_requirement'})
    return {'state': 'draft', 'definition': {'id': name, 'rules': rules, 'scope': {}},
            'questions': questions, 'sources': sources}
