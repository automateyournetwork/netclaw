"""Issue #481 milestone 8 (spec 260): bounded targeted analysis over a synthetic inventory of 300 device
identities (AC43). Only the devices on the path are queried (AC05); when the budget runs out the result is
scoped to what was collected and names the next device (AC42)."""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import collect  # noqa: E402
from reachability.model import Budget, normalize  # noqa: E402
from reachability.targeted import Inventory, analyze_targeted  # noqa: E402
from test_reachability_core import NOW, brief  # noqa: E402

CHAIN = 6          # D000 .. D005 carry the flow
SIZE = 300


def _outputs(i):
    """Synthetic but well-formed IOS-XE evidence for device i."""
    routes, rows = [], []
    if i < CHAIN:
        if i == 0:
            routes += ['C        10.1.0.0/24 is directly connected, Gi0', 'L        10.1.0.1/32 is directly connected, Gi0']
            rows.append(('Gi0', '10.1.0.1', 'up', 'up'))
        if i == CHAIN - 1:
            routes += ['C        10.2.0.0/24 is directly connected, Gi0', 'L        10.2.0.1/32 is directly connected, Gi0']
            rows.append(('Gi0', '10.2.0.1', 'up', 'up'))
        if i > 0:
            routes += [f'C        10.200.{i - 1}.0/30 is directly connected, Gi1', f'L        10.200.{i - 1}.2/32 is directly connected, Gi1',
                       f'S        10.1.0.0/16 [1/0] via 10.200.{i - 1}.1']
            rows.append(('Gi1', f'10.200.{i - 1}.2', 'up', 'up'))
        if i < CHAIN - 1:
            routes += [f'C        10.200.{i}.0/30 is directly connected, Gi2', f'L        10.200.{i}.1/32 is directly connected, Gi2',
                       f'S        10.2.0.0/16 [1/0] via 10.200.{i}.2']
            rows.append(('Gi2', f'10.200.{i}.1', 'up', 'up'))
    else:
        a, b = divmod(i, 250)
        routes += [f'C        172.{16 + a}.{b}.0/24 is directly connected, Gi0', f'L        172.{16 + a}.{b}.1/32 is directly connected, Gi0']
        rows.append(('Gi0', f'172.{16 + a}.{b}.1', 'up', 'up'))
    return {'show version': f'Cisco IOS XE Software, Version 17.9.4\nD{i:03d} uptime is 1 day',
            'show ip interface brief': brief(*rows), 'show ip route vrf *': '\n'.join(routes) + '\n'}


def inventory():
    entries = {}
    for i in range(SIZE):
        out = _outputs(i)
        addrs = []
        for line in out['show ip route vrf *'].splitlines():
            if line.startswith('L '):
                ip = line.split()[1].split('/')[0]
                net = next(l.split()[1] for l in out['show ip route vrf *'].splitlines() if l.startswith('C ') and l.split()[-1] == line.split()[-1])
                addrs.append(f"{ip}/{net.split('/')[1]}")
        entries[f'D{i:03d}'] = {'platform': 'iosxe', 'addresses': addrs}
    return Inventory(entries)


def fetcher(calls):
    def fetch(name, entry):
        out = _outputs(int(name[1:]))

        def run(command):
            calls.append((name, command))
            return out.get(command, '')
        return collect.collect_iosxe(name, run, budget=budget_ref[0], commands=('show version', 'show ip interface brief', 'show ip route vrf *'),
                                     now_ms=NOW)
    return fetch


budget_ref = [None]


def test_only_the_devices_on_the_path_are_queried_out_of_300():
    inv = inventory()
    assert len(inv.entries) == SIZE
    calls = []
    budget_ref[0] = Budget(max_device_queries=20, max_commands=200)
    start = time.monotonic()
    r, trace = analyze_targeted(normalize({'source': '10.1.0.10', 'destination': '10.2.0.20', 'protocol': 'tcp', 'port': 443}),
                                inv, fetcher(calls), budget=budget_ref[0], now_ms=NOW)
    elapsed = time.monotonic() - start
    assert r.verdict.value == 'ALLOWED'
    assert trace['queried'] == [f'D{i:03d}' for i in range(CHAIN)] and trace['inventory_size'] == SIZE
    assert budget_ref[0].device_queries == CHAIN and budget_ref[0].commands == 3 * CHAIN == len(calls)
    assert [h.device for h in r.paths[0].hops] == [f'D{i:03d}' for i in range(CHAIN)]
    assert r.as_dict()['targeting']['stopped'].startswith('no path leaves')
    assert elapsed < 5


def test_an_exhausted_budget_returns_a_scoped_result_naming_the_next_device():
    calls = []
    budget_ref[0] = Budget(max_device_queries=3, max_commands=200)
    r, trace = analyze_targeted(normalize({'source': '10.1.0.10', 'destination': '10.2.0.20', 'protocol': 'tcp', 'port': 443}),
                                inventory(), fetcher(calls), budget=budget_ref[0], now_ms=NOW)
    assert trace['queried'] == ['D000', 'D001', 'D002'] and trace['stopped'] == 'device_query_budget reached'
    assert r.verdict.value == 'INDETERMINATE'
    assert any('scoped to the evidence collected, and D003 would have been queried next' in l for l in r.limitations)
    assert r.paths[0].hops[-2].device == 'D002'                        # last verified hop


def test_an_unknown_source_queries_nothing():
    calls = []
    budget_ref[0] = Budget()
    r, trace = analyze_targeted(normalize({'source': '192.0.2.10', 'destination': '10.2.0.20', 'protocol': 'tcp', 'port': 443}),
                                inventory(), fetcher(calls), budget=budget_ref[0], now_ms=NOW)
    assert calls == [] and trace['stopped'] == 'source not attached to any inventory device'
