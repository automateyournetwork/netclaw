"""Scoped facts and a per-investigation broker. Zero implicit network access."""
from __future__ import annotations

import re
import importlib.util
from pathlib import Path
import sys
import threading
from copy import deepcopy
from dataclasses import dataclass
from typing import Callable

from .policy import KINDS, ios_fact
from .schema import (Error, capture_id, encode, fact_value, fields, fingerprint, ident, integer,
                     require, resource_id, safe, sequence, text)

MAX_AGE = 900_000
_ROUTE_LOCK = threading.Lock()


def _routes():
    # Sibling package, including when only the protected Border is on sys.path.
    root = Path(__file__).resolve().parents[2]/'reachability-mcp'/'reachability'
    name = '_netclaw_route_source'
    with _ROUTE_LOCK:
        require((root/'route_evidence.py').is_file(), 'route_adapter_unavailable')
        if name not in sys.modules:
            spec = importlib.util.spec_from_file_location(name,root/'__init__.py')
            package = importlib.util.module_from_spec(spec)
            sys.modules[name] = package
            spec.loader.exec_module(package)
        require(Path(sys.modules[name].__file__).resolve()==root/'__init__.py', 'route_adapter_unavailable')
        from _netclaw_route_source import route_evidence
        require(Path(route_evidence.__file__).resolve()==root/'route_evidence.py', 'route_adapter_unavailable')
        return route_evidence


def resource(row):
    fields(row, 'tenant id platform role', 'attributes')
    resource_id(row['id'])
    for key in ('tenant', 'platform', 'role'):
        ident(row[key])
    attrs = row.get('attributes', {})
    require(isinstance(attrs, dict) and len(attrs) <= 64, 'invalid_inventory')
    for k, v in attrs.items():
        ident(k)
        fact_value(v)
    return deepcopy(safe(row))


def validate(row):
    fields(row, 'tenant resource id kind source observed_ms complete facts',
           'covered truncated paginated selector lookup')
    require(row['kind'] in KINDS and isinstance(row['facts'], dict) and len(row['facts']) <= 128, 'invalid_evidence')
    resource_id(row['resource'])
    capture_id(row['id'])
    for k in ('tenant', 'source'):
        text(ident(row[k]))
    integer(row['observed_ms'], 1)
    for k in ('complete', 'truncated', 'paginated'):
        require(type(row.get(k, False)) is bool, 'invalid_coverage')
    for k, v in row['facts'].items():
        text(ident(k))
        fact_value(v)
    for k in sequence(row.get('covered', [])):
        text(ident(k))
    result = deepcopy(row)
    if row.get('truncated') or row.get('paginated'):
        result['complete'] = False
    if row['kind'] == 'route_lookup':
        validate_lookup = _routes().validate_lookup
        selector = fields(row.get('selector'), 'vrf destination')
        item, _ = validate_lookup(row.get('lookup'), tenant=row['tenant'], device=row['resource'],
                                  vrf=selector['vrf'], destination=selector['destination'],
                                  now_ms=row['observed_ms'], max_age_ms=0)
        require(item and item['context']['invocation'] == row['id'] and row['facts'] == _route_facts(item)
                and not row.get('covered') and not row.get('truncated') and not row.get('paginated'),
                'invalid_route_evidence')
        result['complete'] = False
    else:
        require('selector' not in row and 'lookup' not in row, 'invalid_evidence')
    return result


def configuration(raw, metadata, *, complete=False):
    """Extract allowlisted IOS XE facts. Never retain unrecognized configuration."""
    require(isinstance(raw, str) and len(raw.encode('utf-8', 'replace')) <= 524288 and type(complete) is bool,
            'input_limit')
    facts = {}
    if re.search(r'--\s*more\s*--|paginated|truncated|\x08|\x1b', raw, re.I):
        complete = False
    # Only the allowlisted global IOS commands can establish presence or absence.
    # A banner, macro or diagnostic may contain command-looking text.
    supported = {'ssh.version','ntp.servers','logging.hosts','http.enabled'}
    metadata = dict(metadata, covered=[k for k in sequence(metadata.get('covered',[])) if k in supported])
    if re.search(r'^\s*(?:banner\b|macro\b|%|alias\b|menu\b|tclsh\b)',raw,re.I|re.M):
        complete = False
    for line in raw.splitlines():
        pair = ios_fact(line.rstrip())
        if not pair:
            if re.match(r'^(?:(?:no|default) +)?(?:ip +ssh +version|ntp +server|logging +host|ip +http +server)\b', line.strip(), re.I):
                complete = False
            continue
        k, v = pair
        if k in ('ntp.servers', 'logging.hosts'):
            values = facts.setdefault(k, [])
            if v not in values:
                require(len(values) < 64, 'fact_limit')
                values.append(v)
        elif k in facts and facts[k] != v:
            complete = False
        else:
            facts[k] = v
    return validate(dict(metadata, kind='configuration', facts=facts, complete=complete and bool(facts)))


class Evidence:
    """Select the latest exact coverage. Silence about a field cannot prove absence."""

    def __init__(self, target, rows, now_ms, max_age_ms=MAX_AGE):
        self.target = resource(target)
        self.now = integer(now_ms)
        self.age = integer(max_age_ms, 0, 86400000)
        self.rows = []
        self.bad = set()
        self.index = {}
        seen = {}
        for item in sequence(rows, 512):
            if not isinstance(item, dict) or item.get('tenant') != target['tenant'] or item.get('resource') != target['id']:
                continue
            try:
                row = validate(item)
            except Error:
                self.bad.add(item['kind'] if item.get('kind') in KINDS else 'invalid')
                continue
            key = row['source'], row['id']
            if key in seen and encode(seen[key]) != encode(row):
                self.bad.update((row['kind'], seen[key]['kind']))
            seen[key] = row
            self.rows.append(row)
            for k in set(row['facts']).union(row.get('covered', [])):
                self.index.setdefault((row['kind'], k), []).append(row)

    def read(self, kind, fact, selector=None):
        rows = self.index.get((kind, fact), [])
        targeted = kind == 'route_lookup'
        if targeted:
            allowed = self.target.get('attributes',{}).get('vrf')
            if not isinstance(selector,dict) or self.target['platform']!='iosxe' or (allowed is not None
                    and selector.get('vrf') not in (allowed if isinstance(allowed,list) else [allowed])):
                return {'state':'unknown','reason':'missing_or_invalid_evidence'}
            rows = [row for row in rows if row['selector']==selector]
        if not rows or kind in self.bad or 'invalid' in self.bad:
            return {'state': 'unknown', 'reason': 'missing_or_invalid_evidence'}
        stamp = max(row['observed_ms'] for row in rows)
        selected = [r for r in rows if r['observed_ms'] == stamp]
        citations = [{'id': r['id'], 'source': r['source'], 'observed_ms': stamp, 'kind': kind,
                      'complete': r['complete']} for r in sorted(selected, key=lambda r: (r['source'], r['id']))]
        if targeted:
            # A validated lookup covers only the positive paths for this exact selector.
            # Keep completeness false for every citation. No absence or whole-table claim.
            for citation, row in zip(citations, sorted(selected,key=lambda r:(r['source'],r['id']))):
                citation.update(selector=deepcopy(selector), quality=row['lookup']['quality'],
                                prefix=row['lookup']['prefix'], scope='targeted_lookup')
            if len({encode([r['lookup']['prefix'],r['lookup']['protocol'],r['facts']]) for r in selected}) != 1:
                return {'state':'conflict','reason':'conflicting_sources','evidence':citations}
        if not 0 <= self.now - stamp <= self.age or not targeted and not all(r['complete'] for r in selected):
            return {'state': 'unknown', 'reason': 'stale_or_partial', 'evidence': citations}
        if len({encode(r['facts'].get(fact)) for r in selected}) > 1:
            return {'state': 'conflict', 'reason': 'conflicting_sources', 'evidence': citations}
        if fact not in selected[0]['facts']:
            if targeted:
                return {'state': 'unknown', 'reason': 'unobserved_path_field', 'evidence': citations}
            return {'state': 'absent', 'evidence': citations}
        return {'state': 'known', 'value': deepcopy(selected[0]['facts'][fact]), 'evidence': citations}


def ownership(matches):
    owners = {resource_id(name) for name in sequence(matches)}
    if len(owners) == 1:
        return {'state': 'resolved', 'resource': next(iter(owners))}
    return {'state': 'ambiguous' if owners else 'unknown', 'needs': 'next_hop_owner'}


class Budget:
    """An exhausted reservation is never refunded on timeout, refusal or ambiguity."""

    def __init__(self, *, calls=8, devices=8, units=16, deadline_ms=2**53-1):
        self.limits = {k: integer(v, 0, 10000) for k, v in [('calls',calls), ('devices',devices), ('units',units)]}
        self.deadline = integer(deadline_ms)
        self.targets = set()
        self.used = dict(calls=0, devices=0, units=0, cache_hits=0, model_calls=0)

    def reserve(self, key, cost, now):
        change = {'calls': 1, 'devices': int(key not in self.targets), 'units': integer(cost, 1, 1000)}
        require(now < self.deadline and all(self.used[k] + v <= self.limits[k] for k, v in change.items()),
                'budget_exhausted')
        self.targets.add(key)
        for k, v in change.items():
            self.used[k] += v


@dataclass(frozen=True)
class Adapter:
    """Registered by trusted code. Constructors and normalizers cannot be supplied in a request."""
    server: str
    tool: str
    kind: str
    build: Callable
    normalize: Callable
    cost: int = 1


@dataclass(frozen=True)
class LocalArchive:
    """Trusted local index only. Return one exact provider response or None for a miss.

    The host supplies the actor-bound lookup. No transport is available through
    this interface. Network-backed retrieval belongs behind a charged Adapter.
    """
    source: str
    tool: str
    lookup: Callable


class Broker:
    """One actor and investigation. Serialize reservations and coalesce identical requests.

    Both callbacks belong to the host's existing authorized integration. The
    authorization callback must check live grants and the *exact* argument map.
    No default transport, raw command, credential, device selection or retry.
    """

    def __init__(self, actor, adapters, authorize, invoke, budget, clock, max_age_ms=MAX_AGE, *, archive=None):
        self.actor, self.adapters = actor, dict(adapters)
        self.authorize, self.invoke, self.budget, self.clock = authorize, invoke, budget, clock
        self.age = integer(max_age_ms, 0, 86400000)
        self.lock = threading.Lock()
        self.cache = {}
        self.spent = set()
        require(archive is None or isinstance(archive,LocalArchive),'invalid_archive')
        self.archive, self.historical = archive, set()

    def request(self, target, task, params, *, collect=True):
        require(type(collect) is bool, 'invalid_collection_mode')
        target = resource(target)
        provider = self.adapters.get(ident(task))
        require(provider is not None, 'unsupported_evidence')
        args = provider.build(deepcopy(target), deepcopy(params))
        require(isinstance(args, dict) and len(encode(args)) <= 4096, 'invalid_arguments')
        tenant, device = target['tenant'], target['id']
        key = fingerprint([self.actor, target, task, provider.server, provider.tool, args, params])
        lookup = {'provider':provider.server,'tool':provider.tool,'arguments':args,'task':task}

        def permitted(historical=False):
            require(self.authorize(self.actor, tenant, device, provider.server, provider.tool, deepcopy(args)) is True,
                    'evidence_denied')
            if historical:
                require(self.authorize(self.actor,tenant,device,self.archive.source,self.archive.tool,
                                       deepcopy(lookup)) is True,'archive_denied')
            require(self.clock() < self.budget.deadline, 'budget_exhausted')

        def normalized(raw):
            item = validate(provider.normalize(raw, deepcopy(target), deepcopy(params), self.clock(), self.age))
            require(item['tenant'] == tenant and item['resource'] == device and item['kind'] == provider.kind
                    and 0 <= self.clock() - item['observed_ms'] <= self.age, 'evidence_mismatch')
            return item

        with self.lock:
            permitted(key in self.historical)
            if key in self.cache:
                item = self.cache[key]
                require(0 <= self.clock() - item['observed_ms'] <= self.age, 'stale_evidence')
                self.budget.used['cache_hits'] += 1
                return deepcopy(item)
            require(key not in self.spent, 'prior_outcome_unknown')
            try:
                if self.archive:
                    permitted(True)
                    raw = self.archive.lookup(self.actor,tenant,device,deepcopy(lookup))
                    permitted(True)
                    if raw is not None:
                        row = normalized(raw)
                        permitted(True)
                        self.cache[key] = row
                        self.historical.add(key)
                        self.budget.used['cache_hits'] += 1
                        return deepcopy(row)
                require(collect, 'evidence_unavailable')
                permitted()
                self.budget.reserve((tenant, device), provider.cost, self.clock())
                self.spent.add(key)
                raw = self.invoke(provider.server, provider.tool, deepcopy(args))
                permitted()
                row = normalized(raw)
                permitted()
            except Error:
                raise
            except Exception:
                raise Error('evidence_unavailable') from None
            self.cache[key] = row
            return deepcopy(row)


def _route_facts(item):
    paths = item['paths']
    facts = {'interfaces': [p['outgoing_interface'] for p in paths]}
    if paths and all(p['next_hop'] is not None for p in paths):
        facts['next_hops'] = [p['next_hop'] for p in paths]
    return facts


def route_adapter():
    routes = _routes()

    def build(target, params):
        fields(params, 'vrf destination')
        require(target['platform'] == 'iosxe', 'unsupported_platform')
        vrf, destination = ident(params['vrf']), ident(params['destination'])
        prefix = '' if vrf == 'default' else ' vrf ' + vrf
        command = 'show ip route' + prefix + ' ' + destination
        require(routes.parse_command(command) == (vrf, destination), 'invalid_arguments')
        allowed = target.get('attributes',{}).get('vrf')
        if allowed is not None:
            require(vrf in (allowed if isinstance(allowed,list) else [allowed]),'evidence_denied')
        return {'device_name': target['id'], 'output_mode': 'route_evidence', 'command': command,
                'timeout': 30, 'retries': 1}

    def normalize(raw, target, params, now, age):
        require(isinstance(raw, dict) and raw.get('status') == 'completed' and type(raw.get('attempts_made')) is int
                and raw['attempts_made'] == 1,
                'incomplete_lookup')
        item, gap = routes.validate_lookup(raw.get('evidence'), tenant=target['tenant'], device=target['id'],
                                    **params, now_ms=now, max_age_ms=age)
        require(item and not gap, 'incomplete_lookup')
        ctx = item['context']
        return {'id': ctx['invocation'], 'resource': target['id'], 'tenant': target['tenant'],
                'source': 'pyats-mcp', 'observed_ms': ctx['observed_ms'], 'kind': 'route_lookup',
                'complete': False, 'selector': dict(params), 'lookup': item, 'facts': _route_facts(item)}
    return Adapter('pyats-mcp', 'pyats_run_show_command', 'route_lookup', build, normalize)
