#!/usr/bin/env python3
"""Prepare one reviewed IOS XE endpoint for contract v3 analyses on a qualification member.

Writes, under LAB (0700): the minimal single-device testbed (credential references only), the pinned
known_hosts from an independently verified file, a 0600 `pyats-credential` file, and `pyats-config.json` (no
secrets) for the runtime's `pyats` field, with the v1 and v3 adapter pins. Credentials are read as JSON
from stdin ({"username": ..., "password": ...}; the enable value is the password) and never printed.
Use a new private directory on tmpfs. No network session is opened by this program.
"""
import argparse
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'scripts/lib'))
import protected_pyats as adapter  # noqa: E402

PREFIX = '-F /dev/null -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes -o UserKnownHostsFile='


def private(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)
    return hashlib.sha256(raw).hexdigest()


def host_keys(path, host, port):
    host = str(ipaddress.IPv4Address(host))
    expected = host if port == 22 else f'[{host}]:{port}'
    path = path.absolute()
    if (not 1 <= port <= 65535 or path.resolve() != path or not path.is_file()
            or path.stat().st_uid not in (0, os.getuid()) or path.stat().st_mode & 0o022
            or path.stat().st_size > 65536):
        raise ValueError('unsafe_known_hosts')
    keys = []
    for line in path.read_text(encoding='ascii').splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        parts = line.split()
        if len(parts) < 3 or parts[0] != expected or parts[1] not in (
                'ssh-ed25519', 'ecdsa-sha2-nistp256', 'ecdsa-sha2-nistp384', 'ecdsa-sha2-nistp521', 'ssh-rsa'):
            raise ValueError('unexpected_host_key')
        key = base64.b64decode(parts[2], validate=True)
        algorithm = parts[1].encode('ascii')
        if not key.startswith(len(algorithm).to_bytes(4, 'big') + algorithm) or len(key) < 48:
            raise ValueError('invalid_host_key')
        keys.append(' '.join(parts[:3]))
    if not keys:
        raise ValueError('trusted_host_key_required')
    return keys


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('lab', type=Path)
    p.add_argument('--device', required=True)
    p.add_argument('--host', required=True)
    p.add_argument('--port', type=int, default=22)
    p.add_argument('--known-hosts', type=Path, required=True, help='Trusted literal IPv4 host keys for this endpoint')
    p.add_argument('--runtime', type=Path, required=True, help='isolated pyATS venv with upstream/')
    a = p.parse_args()
    os.umask(0o077)
    lab = a.lab.absolute()
    if lab.resolve() != lab or not re.fullmatch(r'/[a-zA-Z0-9_./-]+', str(lab)):
        raise ValueError('private_directory_required')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}', a.device):
        raise ValueError('invalid_device')
    lines = host_keys(a.known_hosts, a.host, a.port)
    lab.mkdir(mode=0o700)
    secret = json.loads(sys.stdin.buffer.read(16385))
    username, password = secret['username'], secret['password']
    for value in (username, password):
        if not isinstance(value, str) or not re.fullmatch(r'[ -~]{1,4096}', value) or value.strip() != value:
            raise ValueError('credential_shape')
    known_hosts = lab / 'known_hosts'
    known_sha = private(known_hosts, ('\n'.join(lines) + '\n').encode())
    connections = {'defaults': {'class': 'unicon.Unicon'},
                   'ssh': {'protocol': 'ssh', 'ip': a.host, 'port': a.port, 'ssh_options': PREFIX + str(known_hosts)}}
    document = {'testbed': {'name': 'lab251-device', 'credentials': {
                    'default': {'username': '%ENV{PYATS_R02_USERNAME}', 'password': '%ENV{PYATS_R02_PASSWORD}'},
                    'enable': {'password': '%ENV{PYATS_R02_ENABLE_PASSWORD}'}}},
                'devices': {a.device: {'os': 'iosxe', 'platform': 'iol', 'type': 'router', 'connections': connections}}}
    adapter.validate_document(document, a.device)
    import yaml
    testbed_sha = private(lab / 'testbed.yaml', yaml.safe_dump(document, sort_keys=False).encode())
    endpoint = adapter.endpoint_identity(a.device, SimpleNamespace(os='iosxe', connections=connections))
    endpoint_sha = hashlib.sha256(json.dumps(endpoint, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    credential = lab / 'pyats-credential'
    upstream = a.runtime.resolve() / 'upstream'
    sources = {name: hashlib.sha256((upstream / name).read_bytes()).hexdigest()
               for name in ('pyats_mcp_server.py', 'pyats_testbed_builder.py', 'pyats_tasks.py')}
    digest = lambda name: hashlib.sha256((REPO / 'scripts' / name).read_bytes()).hexdigest()  # noqa: E731
    config = {'python': str(a.runtime.resolve() / 'bin/python'), 'upstream': str(upstream / 'pyats_mcp_server.py'),
              'upstream_sha256': sources['pyats_mcp_server.py'], 'source_sha256': sources,
              'adapter_sha256': {name: digest(name) for name in ('protected-tool-broker.py', 'lib/protected_pyats.py')},
              'analysis_adapter_sha256': {name: digest(name) for name in ('protected-analysis-tool-broker.py',
                                                                           'lib/protected_pyats_analysis.py')},
              'testbed': str(lab / 'testbed.yaml'), 'testbed_sha256': testbed_sha,
              'known_hosts': str(known_hosts), 'known_hosts_sha256': known_sha, 'endpoint_sha256': endpoint_sha,
              'credential_env': ['PYATS_R02_ENABLE_PASSWORD', 'PYATS_R02_PASSWORD', 'PYATS_R02_USERNAME'],
              'credential_file': str(credential)}
    private(lab / 'pyats-config.json', json.dumps(config, indent=1).encode())
    private(credential, ('PYATS_R02_USERNAME=%s\nPYATS_R02_PASSWORD=%s\nPYATS_R02_ENABLE_PASSWORD=%s\n'
                         % (username, password, password)).encode())
    print(json.dumps({'prepared': True, 'known_hosts_lines': len(lines)}))


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit('Device preparation refused. Check the private paths, host key, runtime and input format.')
