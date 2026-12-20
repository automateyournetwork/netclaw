"""Targeted collection over a large inventory (issue #481: AC05, AC42, AC43).

The inventory holds device identities and the addresses they are known to own (from a source of truth or an
earlier discovery). Nothing is collected up front. The first device is the one attached to the source; each
round analyzes what has been collected and queries only the devices that own a next hop where the analysis
left the collected evidence. It stops when no path leaves the evidence, when a round adds nothing, or when the
device or command budget runs out. In the last case the result is scoped to the evidence collected, and says
which device would have been queried next.
"""

from __future__ import annotations

import ipaddress

from . import platforms
from .engine import analyze
from .model import BudgetExhausted, Clarification

MAX_ROUNDS = 32


class Inventory:
    def __init__(self, entries):
        """entries: {name: {'platform': ..., 'addresses': ['ip/len', ...], 'tenant': ...}}"""
        self.entries = {k: dict(v, platform=platforms.canonical(v.get('platform'))) for k, v in entries.items()}
        self.owner = {}
        self.nets = []
        for name, e in entries.items():
            for a in e.get('addresses', []):
                iface = ipaddress.ip_interface(a)
                self.owner.setdefault(str(iface.ip), []).append(name)
                self.nets.append((iface.network, name))

    def owners(self, address):
        return self.owner.get(str(address), [])

    def attached(self, address, tenant=None):
        ip = ipaddress.ip_address(str(address).split('/')[0])
        owned = [n for n in self.owners(ip) if tenant is None or self.entries[n].get('tenant') in (None, tenant)]
        if owned:
            return owned
        best = {}
        for net, name in self.nets:
            if ip in net and (tenant is None or self.entries[name].get('tenant') in (None, tenant)):
                best.setdefault(net.prefixlen, set()).add(name)
        return sorted(best[max(best)]) if best else []


def _leaves(result):
    """Addresses where a path leaves the collected evidence: an unmanaged next hop, or a delivery to an attached
    host that is not in the evidence (it may be an inventory device, such as a load balancer)."""
    out = []
    for p in result.paths:
        last = p.hops[-1] if p.hops else None
        if last is None:
            continue
        if last.decision == 'unmanaged':
            out.append(last.device)
        elif last.decision == 'deliver' and 'not managed' in last.detail:
            out.append(((last.packet or {}).get('out') or {}).get('dst') or result.request.destination.address)
    return out


def analyze_targeted(request, inventory, fetch, *, budget, max_rounds=MAX_ROUNDS, **kw):
    """fetch(name, entry) returns that device's snapshot entry ({'platform': ..., 'outputs'|'rest': ...}) and charges
    `budget`. Returns (result, trace) where trace lists the devices queried in order."""
    snap = {'devices': {}, 'bigip': {}, 'platform_gaps': []}
    tenants = {e['tenant'] for e in inventory.entries.values() if e.get('tenant')}
    if request.tenant is None and len(tenants) > 1:
        raise Clarification('tenant', 'Which inventory tenant applies?', sorted(tenants))
    scope = request.tenant or next(iter(tenants), None)
    visible = {n: e for n, e in inventory.entries.items() if e.get('tenant') in (None, scope)}
    trace = {'inventory_size': len(visible), 'queried': [], 'failed': [], 'rounds': 0, 'stopped': None,
             'unsupported_count': sum(e['platform'] not in platforms.TARGETED for e in visible.values())}
    frontier = inventory.attached(request.source.address, request.tenant)
    if not frontier:
        trace['stopped'] = 'source not attached to any inventory device'
    result = None
    pending = None
    for _ in range(max_rounds):
        new = [n for n in frontier if n not in trace['queried'] and n not in [f['device'] for f in trace['failed']]]
        if not new:
            break
        trace['rounds'] += 1
        for name in new:
            entry = inventory.entries[name]
            kind = entry.get('platform')
            if kind not in platforms.TARGETED:
                gap = platforms.gap(name, kind, 'unsupported_target' if kind else 'missing_platform',
                                    'inventory', entry.get('tenant'))
                snap['platform_gaps'].append(gap)
                trace['failed'].append({'device': gap['device'], 'error': gap['reason']})
                continue
            try:
                data = fetch(name, entry)
            except platforms.UnsupportedTarget as exc:
                gap = platforms.gap(name, exc.platform, 'conflicting_platform', 'testbed', entry.get('tenant'))
                snap['platform_gaps'].append(gap)
                trace['failed'].append({'device': gap['device'], 'error': gap['reason']})
                continue
            except BudgetExhausted as exc:
                pending = (name, exc.which)
                break
            except Exception as exc:                      # unreachable or refused: recorded, never fatal
                trace['failed'].append({'device': name, 'error': type(exc).__name__})
                continue
            trace['queried'].append(name)
            section = 'bigip' if kind == 'bigip' else 'devices'
            returned, reason = platforms.resolve(section, data)
            if reason or (kind != returned and not {kind, returned} <= platforms.IOS):
                snap['platform_gaps'].append(platforms.gap(name, returned, reason or 'conflicting_platform',
                                                          'inventory', entry.get('tenant')))
                continue
            snap[section][name] = data
        try:
            result = analyze(request, snap, budget=budget, **kw)
        except BudgetExhausted as exc:
            if result is None:
                raise
            pending = (name, exc.which)
            break
        if pending:
            break
        frontier = []
        for hop in _leaves(result):
            frontier += [o for o in inventory.owners(hop) if o not in trace['queried'] and o in visible]
        if not frontier:
            break
    if result is None:
        result = analyze(request, snap, budget=budget, **kw)
    if pending:
        name, which = pending
        trace['stopped'] = f'{which} reached'
        result.limitations.append(f'{which.replace("_", " ")} reached after {len(trace["queried"])} device(s); the result is scoped to the '
                                  f'evidence collected, and {name} would have been queried next')
        result.hypotheses.append({'statement': 'the outcome beyond the collected devices is not known', 'needs': f'evidence from {name}'})
    elif trace['stopped'] is None:
        trace['stopped'] = 'no path leaves the collected evidence toward an inventory device'
    for f in trace['failed']:
        result.limitations.append(f"{f['device']} could not be collected ({f['error']}); paths through it end at the last verified hop")
    result.targeting = trace
    return result, trace
