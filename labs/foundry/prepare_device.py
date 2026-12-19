#!/usr/bin/env python3
"""Spec 251 lab: prepare one reviewed pyATS device for contract v3 analyses on a lab member.

Writes, under LAB (0700): the minimal single-device testbed (credential references only), the pinned
known_hosts from a scan of the endpoint, a 0600 `pyats-credential` file, and `pyats-config.json` (no
secrets) for the runtime's `pyats` field, with the v1 and v3 adapter pins. Credentials are read as JSON
from stdin ({"username": ..., "password": ...}; the enable value is the password) and never printed.
Maintainer lab tool, not an installer.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'scripts/lib'))
import protected_pyats as adapter  # noqa: E402

PREFIX = '-F /dev/null -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes -o UserKnownHostsFile='


def private(path, raw):
    path.write_bytes(raw)
    path.chmod(0o600)
    return hashlib.sha256(raw).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('lab', type=Path)
    p.add_argument('--device', required=True)
    p.add_argument('--host', required=True)
    p.add_argument('--port', type=int, default=22)
    p.add_argument('--runtime', type=Path, required=True, help='isolated pyATS venv with upstream/')
    a = p.parse_args()
    os.umask(0o077)
    lab = a.lab.resolve()
    lab.mkdir(mode=0o700, exist_ok=True)
    secret = json.loads(sys.stdin.read())
    username, password = secret['username'], secret['password']
    for value in (username, password):
        assert isinstance(value, str) and value and value.isascii() and not any(ord(ch) < 32 for ch in value), 'credential_shape'
    scan = subprocess.run(['ssh-keyscan', '-T', '8', '-p', str(a.port), '-t', 'rsa,ecdsa,ed25519', a.host],
                          capture_output=True, text=True, timeout=60)
    lines = [line for line in scan.stdout.splitlines() if line and not line.startswith('#')]
    assert lines, 'host_key_scan_empty'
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
    private(credential, ('PYATS_R02_USERNAME=%s\nPYATS_R02_PASSWORD=%s\nPYATS_R02_ENABLE_PASSWORD=%s\n'
                         % (username, password, password)).encode())
    del secret, username, password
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
    print(json.dumps({'device': a.device, 'endpoint': endpoint, 'testbed_sha256': testbed_sha,
                      'known_hosts_lines': len(lines), 'config': str(lab / 'pyats-config.json')}, indent=1))


if __name__ == '__main__':
    main()
