"""Explicit device identity verification for multivendor SSH transports."""
import os
import sys
from pathlib import Path

_WARNED = False

# SHA-1 RSA ("ssh-rsa") signatures, for both the server host key and client
# public-key auth. rsa-sha2-256/512 with the same RSA keys stay available, so
# only peers that can do nothing but SHA-1 are refused (spec 211 F-051).
SHA1_RSA_DISABLED = {'keys': ['ssh-rsa'], 'pubkeys': ['ssh-rsa']}


def _env_true(name, default='false'):
    return os.environ.get(name, default).strip().lower() in ('true', '1', 'yes', 'on')


def strict():
    enabled = os.environ.get('MULTIVENDOR_SSH_STRICT', 'true').strip().lower() not in ('false', '0', 'no', 'off')
    global _WARNED
    if not enabled and not _WARNED:
        # The opt-out is explicit and documented for disposable labs
        # (docs/MULTIVENDOR-SSH-MIGRATION.md); it must never be silent.
        print('[multivendor-cli-mcp] WARNING: MULTIVENDOR_SSH_STRICT disables SSH host-key '
              'verification; credentials and commands are exposed to interception. '
              'Use only for disposable labs.', file=sys.stderr, flush=True)
        _WARNED = True
    return enabled


def allow_sha1_rsa():
    """Explicit opt-in for legacy devices that only sign with SHA-1 RSA."""
    return _env_true('MULTIVENDOR_SSH_ALLOW_SHA1_RSA')


def options(device=None, credential=None):
    result = {'ssh_strict': strict(), 'system_host_keys': True}
    if not allow_sha1_rsa():
        result['disabled_algorithms'] = {k: list(v) for k, v in SHA1_RSA_DISABLED.items()}
    known_hosts = os.environ.get('MULTIVENDOR_KNOWN_HOSTS')
    if known_hosts:
        path = Path(known_hosts).expanduser()
        if not path.is_file():
            raise ValueError('MULTIVENDOR_KNOWN_HOSTS must name a trusted host-key file')
        result.update(alt_host_keys=True, alt_key_file=str(path))
    if credential and credential.key_file:
        result.update(use_keys=True, key_file=credential.key_file)
    if device:
        port = os.environ.get('MULTIVENDOR_' + device.replace('-', '_').upper() + '_PORT')
        if port:
            port = int(port)
            if not 1 <= port <= 65535:
                raise ValueError('Invalid SSH port')
            result['port'] = port
    return result


def secure_napalm_connection(connection, driver):
    if driver == 'junos':
        # NAPALM does not forward hostkey_verify to PyEZ. Guard this narrow SDK
        # adapter: if its verified field changes, fail before opening a socket.
        device = getattr(connection, 'device', None)
        if not hasattr(device, '_hostkey_verify'):
            raise ValueError('Installed Junos adapter cannot enforce SSH host-key verification')
        device._hostkey_verify = strict()
