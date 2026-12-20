# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only (paramiko optional).
"""Read-only evidence collection with reuse of fresh evidence.

Only the commands iosxe.allowed() accepts (iosxe.COMMANDS, plus per-VRF IPv6 tables for configured VRFs), the commands asa.allowed() accepts (spec 270), the GET paths in f5.PATHS and the ISE paths ise.allowed() accepts can be run.
Fresh cached evidence is reused before any live query (AC11); each live query is
charged to the analysis budget. Credentials are passed in, used for the session
and never written: the cache holds device output only, with credential lines removed.
"""

from __future__ import annotations

import base64
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import aci as _aci
from . import netscaler as _ns
from . import asa as _asa
from . import f5 as _f5
from . import fmc as _fmc
from . import iosxe
from . import ise as _ise
from .model import Budget, BudgetExhausted, redact, redact_json


class CollectionRefused(Exception):
    pass


def _cache_read(cache, name, max_age_ms, now_ms, tenant=None):
    if cache is None:
        return None
    p = Path(cache) / f'{name}.json'
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError):
        return None
    if now_ms - data.get('collected_ms', 0) > max_age_ms:
        return None
    if data.get('tenant') != tenant:
        return None                                        # spec 277 (AC48): never another tenant's evidence
    data['reused'] = True
    return data


def _cache_write(cache, name, data):
    # Spec 277 (AC49): REST/JSON payloads lose every credential-named field before they are cached or analyzed.
    data.update(redact_json(data))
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


def ssh_runner(host, username, password, *, port=22, timeout=20, known_hosts=None, allow=None):
    """One SSH exec channel per command (IOS closes the session after each exec). With `known_hosts` (spec 262)
    only a pinned host key is accepted; without it any key is accepted (lab CLI behaviour)."""
    import paramiko

    def run(command):
        if not (allow or iosxe.allowed)(command):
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
            ch = c.get_transport().open_session()
            ch.settimeout(timeout)
            ch.exec_command(command)
            # Read until the device closes the channel (spec 276): IOS pauses between ping probes, and a plain read
            # could return at the pause with the summary still to come. Bounded by a deadline.
            buf, deadline = b'', time.monotonic() + max(timeout * 3, 30)
            while time.monotonic() < deadline:
                data = ch.recv(65536)
                if not data:
                    break
                buf += data
            return buf.decode(errors='replace')
        finally:
            c.close()
    return run


def collect_iosxe(name, run, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, tenant=None,
                  commands=None, now_ms=None, ipv6=False):
    """With `ipv6` (spec 265) the IPv6 routing table and interfaces are read too, and per-VRF IPv6 tables for each
    VRF the configuration declares; an IPv4-only question never pays for them."""
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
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
    cfg_text = outputs.get(iosxe.COMMANDS[5]) or ''
    for word, c in (('standby', 'show standby brief'), ('vrrp', 'show vrrp brief')):
        # Spec 268: the first-hop redundancy state is read only from devices whose configuration uses it.
        if re.search(rf'^\s+{word}\b', cfg_text, re.M) and c not in outputs:
            budget.charge(1, new_device=False)
            outputs[c] = redact(run(c))
    if re.search(r'^\s+ipv6 traffic-filter\b', cfg_text, re.M) and iosxe.ACL6_COMMANDS[0] not in outputs:
        # Spec 273: IPv6 access lists are read only from devices that apply one.
        budget.charge(1, new_device=False)
        outputs[iosxe.ACL6_COMMANDS[0]] = redact(run(iosxe.ACL6_COMMANDS[0]))
    if re.search(r'^\s+zone-member security\b', cfg_text, re.M) and iosxe.ZONE_COMMANDS[0] not in outputs:
        budget.charge(1, new_device=False)
        outputs[iosxe.ZONE_COMMANDS[0]] = redact(run(iosxe.ZONE_COMMANDS[0]))
    data = {'platform': 'iosxe', 'tenant': tenant, 'source': 'iosxe-ssh', 'collected_ms': now_ms, 'outputs': outputs}
    _cache_write(cache, name, data)
    return data


def collect_asa(name, run, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, tenant=None, now_ms=None,
                traces=(), contexts=None):
    """Cisco ASA (spec 270). `run` runs one command on the unit (the system context of a multi-context unit);
    `contexts` maps a security context to a runner for that context. `traces` are packet-tracer commands, validated
    by asa.allowed(), run on the unit (or, for a multi-context unit, given per context as {context: [command]}).
    Only asa.allowed() commands are ever sent."""
    now_ms = now_ms or int(time.time() * 1000)
    wanted_traces = traces if isinstance(traces, dict) else {None: list(traces or ())}
    for c in [c for v in wanted_traces.values() for c in v]:
        if not _asa.allowed(c) or not c.startswith('packet-tracer '):
            raise CollectionRefused(f'command not allowlisted: {c!r}')
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
    if cached is not None and all(c in ((cached.get('contexts') or {}).get(k, {}).get('outputs', {}) if k else cached.get('outputs', {}))
                                  for k, v in wanted_traces.items() for c in v):
        return cached
    first = [True]

    def take(runner, commands):
        out = {}
        for c in commands:
            if not _asa.allowed(c):
                raise CollectionRefused(f'command not allowlisted: {c!r}')
            budget.charge(1, new_device=first[0])
            first[0] = False
            out[c] = redact(runner(c))
        return out
    if contexts:
        outputs = take(run, ('show version', 'show context', 'show failover'))
        ctx_out = {k: {'outputs': take(r, [c for c in _asa.COMMANDS if c not in ('show version', 'show failover')] + list(wanted_traces.get(k, [])))}
                   for k, r in sorted(contexts.items())}
        data = {'platform': 'asa', 'tenant': tenant, 'source': 'asa-ssh', 'collected_ms': now_ms, 'outputs': outputs, 'contexts': ctx_out}
    else:
        outputs = take(run, list(_asa.COMMANDS) + list(wanted_traces.get(None, [])))
        data = {'platform': 'asa', 'tenant': tenant, 'source': 'asa-ssh', 'collected_ms': now_ms, 'outputs': outputs}
    _cache_write(cache, name, data)
    return data


def nitro_getter(host, username, password, *, verify=True, timeout=30):
    """NITRO REST GETs of allowlisted configuration resources (spec 274). Credentials travel in the NITRO headers of
    each request; nothing is configured and no session is created."""
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

    def get(resource):
        if not _ns.allowed(resource):
            raise CollectionRefused(f'resource not allowlisted: {resource!r}')
        req = urllib.request.Request(f'https://{host}/nitro/v1/config/{resource}', method='GET',
                                     headers={'X-NITRO-USER': username, 'X-NITRO-PASS': password, 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:   # noqa: S310 (allowlisted https GET)
            return json.loads(r.read(16 * 1024 * 1024))
    return get


def collect_netscaler(name, get, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, tenant=None, now_ms=None):
    """One GET per NITRO resource the analysis reads. A resource the appliance refuses (an unlicensed feature, a
    missing permission) is recorded with its HTTP status and reported, never taken as empty."""
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
    if cached is not None:
        return cached
    nitro, first = {}, True
    for res in _ns.RESOURCES:
        budget.charge(1, new_device=first)
        first = False
        try:
            nitro[res] = get(res)
        except urllib.error.HTTPError as exc:
            nitro[res] = {'error': exc.code}
    data = {'tenant': tenant, 'source': 'netscaler-nitro', 'collected_ms': now_ms, 'version': _ns.version(nitro), 'nitro': nitro}
    _cache_write(cache, name, data)
    return data


class ApicApi:
    """APIC REST: one login (POST aaaLogin, the only non-GET request) and allowlisted class queries (spec 272)."""

    def __init__(self, host, username, password, *, verify=True, timeout=30):
        self.host, self.timeout = host, timeout
        self.ctx = ssl.create_default_context()
        if not verify:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        body = json.dumps({'aaaUser': {'attributes': {'name': username, 'pwd': password}}}).encode()
        req = urllib.request.Request(f'https://{host}/api/aaaLogin.json', data=body, method='POST')
        with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as r:   # noqa: S310 (fixed https path)
            a = json.loads(r.read())['imdata'][0]['aaaLogin']['attributes']
        self._token, self.version = a['token'], a.get('version')

    def get(self, path):
        if not _aci.allowed(path):
            raise CollectionRefused(f'path not allowlisted: {path!r}')
        req = urllib.request.Request(f'https://{self.host}/api/{path}', headers={'Cookie': f'APIC-cookie={self._token}'}, method='GET')
        with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as r:   # noqa: S310 (allowlisted https GET)
            return json.loads(r.read(64 * 1024 * 1024))


def collect_aci(name, api, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, now_ms=None):
    """The fabric's tenants, VRFs, bridge domains, EPGs, L3Out external EPGs, contracts, filters and learned endpoints,
    one class query each (spec 272, AC29). A class the APIC refuses is recorded as missing, never assumed empty."""
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms)
    if cached is not None:
        return cached
    classes, first = {}, True
    for cls in _aci.CLASSES:
        budget.charge(1, new_device=first)
        first = False
        try:
            classes[cls] = api.get(f'class/{cls}.json').get('imdata', [])
        except urllib.error.HTTPError as exc:
            classes[cls] = {'error': exc.code}
    data = {'name': name, 'source': 'apic-rest', 'collected_ms': now_ms, 'version': getattr(api, 'version', None), 'classes': classes}
    _cache_write(cache, name, data)
    return data


class FmcApi:
    """FMC REST: one token (POST auth/generatetoken, the only non-GET request) and allowlisted GETs (spec 271)."""

    def __init__(self, host, username, password, *, verify=True, timeout=20):
        self.host, self.timeout = host, timeout
        self.ctx = ssl.create_default_context()
        if not verify:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(f'https://{host}/api/fmc_platform/v1/auth/generatetoken', method='POST', data=b'',
                                     headers={'Authorization': 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()})
        with urllib.request.urlopen(req, timeout=timeout, context=self.ctx) as r:   # noqa: S310 (fixed https path)
            self._token = r.headers.get('X-auth-access-token')
            self.domain = r.headers.get('DOMAIN_UUID')
        if not self._token or not self.domain:
            raise CollectionRefused('FMC did not return a token and domain')

    def get(self, path, query=None):
        if not _fmc.allowed(path, query):
            raise CollectionRefused(f'path not allowlisted: {path!r}')
        q = ('?' + urllib.parse.urlencode(query)) if query else ''
        req = urllib.request.Request(f'https://{self.host}/api/{path}{q}', headers={'X-auth-access-token': self._token}, method='GET')
        with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as r:   # noqa: S310 (allowlisted https GET)
            return json.loads(r.read(16 * 1024 * 1024))


def collect_fmc(name, api, *, budget: Budget, devices=None, cache=None, max_age_ms=15 * 60 * 1000, now_ms=None, max_pages=5, page=1000):
    """The configured access policies of the named FTD devices (all devices if none are named), the objects they use,
    their interfaces' security zones and the devices with changes not yet deployed (spec 271, AC28)."""
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms)
    if cached is not None and (devices is None or set(devices) <= set(cached.get('devices') or {})):
        return cached
    first = [True]
    truncated = []

    def get(path, query=None):
        budget.charge(1, new_device=first[0])
        first[0] = False
        return api.get(path, query)

    def pages(path, what):
        out = []
        for n in range(max_pages):
            a = get(path, {'expanded': 'true', 'offset': n * page, 'limit': page})
            out += _fmc.items(a)
            if not ((a or {}).get('paging') or {}).get('next'):
                return {'items': out}
        truncated.append(what)
        return {'items': out}
    base = f'fmc_config/v1/domain/{api.domain}'
    ver = get('fmc_platform/v1/info/serverversion')
    recs = _fmc.device_records(pages(f'{base}/devices/devicerecords', 'device records'))
    wanted = {k: v for k, v in recs.items() if devices is None or k in devices}
    policies = {}
    for dname, rec in wanted.items():
        rec['zones'] = _fmc.interface_zones([pages(f'{base}/devices/devicerecords/{rec["id"]}/{k}', f'{dname} {k}') for k in _fmc.INTERFACE_KINDS])
        ap = rec.get('access_policy')
        if ap and ap['id'] not in policies:
            policies[ap['id']] = _fmc.access_policy(get(f'{base}/policy/accesspolicies/{ap["id"]}'),
                                                    pages(f'{base}/policy/accesspolicies/{ap["id"]}/accessrules', f'access policy {ap["name"]} rules'))
    objs = _fmc.objects([pages(f'{base}/object/{k}', f'{k} objects') for k in _fmc.OBJECT_KINDS])
    pending = _fmc.pending_devices(pages(f'{base}/deployment/deployabledevices', 'deployable devices'))
    data = {'name': name, 'source': 'fmc-rest', 'collected_ms': now_ms, 'version': (_fmc.items(ver)[:1] or [{}])[0].get('serverVersion'),
            'devices': wanted, 'policies': policies, 'objects': objs, 'pending': pending, 'truncated': truncated}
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
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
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


_TRANSIENT = (TimeoutError, ConnectionResetError, ConnectionRefusedError, ConnectionAbortedError, BrokenPipeError)


def transient(exc):
    """A failure worth retrying (AC40): timeouts and dropped or refused connections. Authentication, host-key,
    HTTP status and allowlist refusals are never retried."""
    if isinstance(exc, (CollectionRefused, BudgetExhausted, urllib.error.HTTPError)):
        return False
    if isinstance(exc, _TRANSIENT):
        return True
    if isinstance(exc, urllib.error.URLError):
        return isinstance(exc.reason, _TRANSIENT) or 'timed out' in str(exc.reason)
    name = type(exc).__name__
    if 'Authentication' in name or 'BadHostKey' in name or 'HostKey' in name:
        return False
    return name in ('SSHException', 'NoValidConnectionsError', 'ProxyCommandFailure') and 'auth' not in str(exc).lower()


def with_retries(fn, budget, *, backoff=0.5, sleep=time.sleep):
    """Wrap a collector call (an SSH runner or a REST/ISE getter) with bounded retries: each retry is charged to
    `budget` (max_retries, and never past its time limit), with exponential backoff."""
    def call(*a, **kw):
        attempt = 0
        while True:
            try:
                return fn(*a, **kw)
            except Exception as exc:
                if not transient(exc) or not budget.charge_retry():
                    raise
                sleep(backoff * (2 ** attempt))
                attempt += 1
    return call


def collect_all(jobs, budget):
    """Run collection jobs [(name, callable)] with at most budget.max_concurrency at once (AC40). Returns
    [(name, data)] in job order; the first failure is raised after the running jobs finish."""
    from concurrent.futures import ThreadPoolExecutor
    conc = getattr(budget, 'max_concurrency', 1) or 1
    if len(jobs) <= 1 or conc <= 1:
        return [(n, j()) for n, j in jobs]
    with ThreadPoolExecutor(max_workers=conc) as pool:
        futures = [(n, pool.submit(j)) for n, j in jobs]
        return [(n, f.result()) for n, f in futures]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def ise_getter(host, username, password, *, verify=True, timeout=20):
    """GET-only access to the ISE paths ise.allowed() accepts (spec 267). Returns (status, body text). Redirects are
    not followed: ISE answers a disabled API with a redirect to its login page."""
    ctx = ssl.create_default_context()
    if not verify:  # explicit opt-in for lab ISE nodes with self-signed certificates
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    auth = 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ctx))

    def get(path, accept='application/xml'):
        if not _ise.allowed(path):
            raise CollectionRefused(f'path not allowlisted: {path!r}')
        req = urllib.request.Request(f'https://{host}{path}', headers={'Authorization': auth, 'Accept': accept}, method='GET')
        try:
            with opener.open(req, timeout=timeout) as r:   # noqa: S310 (allowlisted https GET)
                return r.status, r.read(2 * 1024 * 1024).decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            return e.code, e.read(64 * 1024).decode('utf-8', 'replace')
    return get


def collect_ise(name, get, addresses, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, now_ms=None):
    """Sessions for the given addresses and the downloadable ACLs they received. Fresh cached sessions are reused
    when they cover every address asked for."""
    now_ms = now_ms or int(time.time() * 1000)
    addresses = [str(a) for a in addresses]
    cached = _cache_read(cache, name, max_age_ms, now_ms)
    if cached is not None and all(a in cached.get('sessions_raw', {}) for a in addresses):
        return cached
    budget.charge(1, new_device=True)
    status, version = get(_ise.MNT_VERSION)
    data = {'source': 'ise-mnt', 'collected_ms': now_ms, 'version_raw': version if status == 200 else None,
            'version_status': status, 'sessions_raw': {}, 'dacls_raw': {}}
    for a in addresses:
        budget.charge(1)
        status, body = get(_ise.MNT_SESSION + a)
        data['sessions_raw'][a] = {'status': status, 'body': body}
        try:
            s = _ise.parse_session(body) if status in (200, 500) else None
        except _ise.IseError:
            s = None
        name_ = (s or {}).get('dacl')
        if name_ and name_ not in data['dacls_raw']:
            budget.charge(1)
            st, found = get(_ise.ERS_DACL + '?filter=name.EQ.' + urllib.parse.quote(name_), 'application/json')
            entry = {'status': st}
            if st == 200:
                try:
                    res = (json.loads(found).get('SearchResult') or {}).get('resources') or []
                    if len(res) == 1:
                        budget.charge(1)
                        st2, body2 = get(_ise.ERS_DACL + '/' + res[0]['id'], 'application/json')
                        entry = {'status': st2, 'body': json.loads(body2) if st2 == 200 else None}
                    else:
                        entry['reason'] = f'{len(res)} downloadable ACLs named {name_}'
                except (ValueError, KeyError, TypeError):
                    entry['reason'] = 'unrecognized ERS answer'
            data['dacls_raw'][name_] = entry
    _cache_write(cache, name, data)
    return data


def snapshot(iosxe_devices=(), bigip_devices=(), ise=None, asa_devices=(), fmc=None):
    """Assemble collected evidence into the analysis snapshot shape."""
    snap = {'collected_ms': int(time.time() * 1000),
            'devices': {n: d for n, d in iosxe_devices}, 'bigip': {n: d for n, d in bigip_devices}}
    if asa_devices:
        snap['asa'] = {n: d for n, d in asa_devices}
    if fmc:
        snap['fmc'] = dict(fmc)
    if ise:
        snap['ise'] = dict(ise)
    return snap


__all__ = ['collect_iosxe', 'collect_asa', 'collect_fmc', 'FmcApi', 'collect_aci', 'ApicApi', 'collect_netscaler', 'nitro_getter', 'collect_bigip', 'collect_ise', 'ise_getter', 'ssh_runner', 'rest_getter', 'snapshot', 'CollectionRefused', 'BudgetExhausted']
