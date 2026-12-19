# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only (paramiko optional).
"""Read-only evidence collection with reuse of fresh evidence.

Only the commands iosxe.allowed() accepts (iosxe.COMMANDS, plus per-VRF IPv6 tables for configured VRFs) and the GET paths in f5.PATHS can be run.
Fresh cached evidence is reused before any live query (AC11); each live query is
charged to the analysis budget. Credentials are passed in, used for the session
and never written: the cache holds device output only, with credential lines removed.
"""

from __future__ import annotations

import base64
import json
import os
import ssl
import time
import urllib.request
from pathlib import Path

from . import f5 as _f5
from . import iosxe
from .model import Budget, BudgetExhausted, redact


class CollectionRefused(Exception):
    pass


def _cache_read(cache, name, max_age_ms, now_ms):
    if cache is None:
        return None
    p = Path(cache) / f'{name}.json'
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError):
        return None
    if now_ms - data.get('collected_ms', 0) > max_age_ms:
        return None
    data['reused'] = True
    return data


def _cache_write(cache, name, data):
    if cache is None:
        return
    d = Path(cache)
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    p = d / f'{name}.json'
    tmp = p.with_suffix('.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as fh:
        json.dump(data, fh)
    os.replace(tmp, p)


def ssh_runner(host, username, password, *, port=22, timeout=20, known_hosts=None):
    """One SSH exec channel per command (IOS closes the session after each exec). With `known_hosts` (spec 262)
    only a pinned host key is accepted; without it any key is accepted (lab CLI behaviour)."""
    import paramiko

    def run(command):
        if not iosxe.allowed(command):
            raise CollectionRefused(f'command not allowlisted: {command!r}')
        c = paramiko.SSHClient()
        if known_hosts:
            c.load_host_keys(known_hosts)
            c.set_missing_host_key_policy(paramiko.RejectPolicy())
        else:
            c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(host, port=port, username=username, password=password, timeout=timeout,
                      look_for_keys=False, allow_agent=False)
            _, out, _ = c.exec_command(command, timeout=timeout)
            return out.read().decode(errors='replace')
        finally:
            c.close()
    return run


def collect_iosxe(name, run, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, tenant=None,
                  commands=None, now_ms=None, ipv6=False):
    """With `ipv6` (spec 265) the IPv6 routing table and interfaces are read too, and per-VRF IPv6 tables for each
    VRF the configuration declares; an IPv4-only question never pays for them."""
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms)
    if cached is not None and (not ipv6 or 'show ipv6 route' in cached.get('outputs', {})):
        return cached
    wanted = list(commands or ('show version', 'show ip interface brief', 'show ip route vrf *', iosxe.COMMANDS[5],
                               'show ip nat statistics', 'show ip access-lists',
                               'show crypto session brief'))
    if ipv6:
        wanted += [c for c in iosxe.V6_COMMANDS if c not in wanted]
    for c in wanted:
        if not iosxe.allowed(c):
            raise CollectionRefused(f'command not allowlisted: {c!r}')
    outputs = {}
    first = True
    for c in wanted:
        budget.charge(1, new_device=first)
        first = False
        outputs[c] = redact(run(c))
    if ipv6 and iosxe.COMMANDS[5] in outputs:
        try:
            vrfs = sorted(iosxe.parse_config(outputs[iosxe.COMMANDS[5]])['vrfs'])
        except iosxe.ParseError:
            vrfs = []
        for v in vrfs:
            c = f'show ipv6 route vrf {v}'
            if not iosxe.allowed(c):
                continue                      # a VRF name outside the allowlist pattern is never sent
            budget.charge(1, new_device=False)
            outputs[c] = redact(run(c))
    data = {'platform': 'iosxe', 'tenant': tenant, 'source': 'iosxe-ssh', 'collected_ms': now_ms, 'outputs': outputs}
    _cache_write(cache, name, data)
    return data


def rest_getter(host, username, password, *, verify=True, timeout=20):
    ctx = ssl.create_default_context()
    if not verify:  # explicit opt-in for lab devices with self-signed certificates
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    auth = 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()

    def get(path):
        if path not in _f5.PATHS:
            raise CollectionRefused(f'path not allowlisted: {path!r}')
        req = urllib.request.Request(f'https://{host}/mgmt/tm/{path}', headers={'Authorization': auth}, method='GET')
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:   # noqa: S310 (allowlisted https GET)
            return json.loads(r.read(4 * 1024 * 1024))
    return get


def collect_bigip(name, get, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, tenant=None, now_ms=None):
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms)
    if cached is not None:
        return cached
    rest = {}
    first = True
    for path in _f5.PATHS:
        budget.charge(1, new_device=first)
        first = False
        rest[path] = get(path)
    version = None
    try:
        e = next(iter(rest['sys/version']['entries'].values()))['nestedStats']['entries']
        version = e['Version']['description']
    except (KeyError, StopIteration, TypeError):
        pass
    data = {'tenant': tenant, 'source': 'f5-icontrol', 'collected_ms': now_ms, 'version': version, 'rest': rest}
    _cache_write(cache, name, data)
    return data


def snapshot(iosxe_devices=(), bigip_devices=()):
    """Assemble collected evidence into the analysis snapshot shape."""
    return {'collected_ms': int(time.time() * 1000),
            'devices': {n: d for n, d in iosxe_devices}, 'bigip': {n: d for n, d in bigip_devices}}


__all__ = ['collect_iosxe', 'collect_bigip', 'ssh_runner', 'rest_getter', 'snapshot', 'CollectionRefused', 'BudgetExhausted']
