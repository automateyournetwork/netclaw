from copy import deepcopy

NOW = 1_800_000_000_000
EDGE = {'id': 'edge', 'tenant': 'blue', 'platform': 'iosxe', 'role': 'branch',
        'attributes': {'customer': 'ACME', 'site': 'YOW', 'vrf': 'BLUE'}}
RULE = {'id': 'ssh', 'fact': 'ssh.version', 'op': 'equals', 'value': 2,
        'mode': 'mandatory', 'severity': 'high', 'evidence': 'configuration'}
BASE = {'id': 'management', 'scope': {}, 'rules': [RULE]}


def baseline(rule=None, **changes):
    return deepcopy(dict(BASE, rules=[RULE if rule is None else rule], **changes))


def observation(facts=None, **changes):
    data = {'id': 'sample-1', 'resource': 'edge', 'tenant': 'blue', 'source': 'pyats',
            'kind': 'configuration', 'observed_ms': NOW-10, 'complete': True,
            'facts': {'ssh.version': 2} if facts is None else facts}
    return deepcopy(dict(data, **changes))
