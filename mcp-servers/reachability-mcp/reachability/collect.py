# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only (paramiko optional).
"""Read-only evidence collection with reuse of fresh evidence.

IOS, NX-OS and ASA use separate read lists. Each REST collector owns its endpoint list.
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
import stat
import tempfile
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
from . import iosxe, nxos, platforms
from . import ise as _ise
from .model import Budget, BudgetExhausted, redact, redact_json


class CollectionRefused(Exception):
    pass


def _cache_path(cache, name):
    if not isinstance(name, str) or not name or '/' in name or '\\' in name or '\0' in name:
        raise CollectionRefused('invalid_cache_alias')
    root = Path(cache).absolute()
    if root.resolve() != root:
        raise CollectionRefused('unsafe_cache_path')
    return root / f'{name}.json'


def _cache_read(cache, name, max_age_ms, now_ms, tenant=None):
    if cache is None:
        return None
    p = _cache_path(cache, name)
    try:
        with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'r') as fh:
            st = os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077:
                return None
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or type(data.get('collected_ms')) is not int
            or not 0 <= now_ms - data['collected_ms'] <= max_age_ms):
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
    p = _cache_path(cache, name)
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, 'w') as fh:
            json.dump(data, fh)
        os.replace(tmp, p)
    finally:
        Path(tmp).unlink(missing_ok=True)


def ssh_runner(host, username, password, *, port=22, timeout=20, known_hosts=None, allow=None,
               lab_allow_unknown=False):
    """One SSH exec channel per command. Require a pinned key unless an operator selected the lab exception."""
    if not known_hosts and lab_allow_unknown is not True:
        raise CollectionRefused('ssh_known_hosts_required')
    if known_hosts and lab_allow_unknown:
        raise CollectionRefused('conflicting_ssh_policy')
    import paramiko

    def run(command):
        if not (allow or iosxe.allowed)(command):
            raise CollectionRefused(f'command not allowlisted: {command!r}')
        c = paramiko.SSHClient()
        try:
            if known_hosts:
                c.load_host_keys(known_hosts)
                c.set_missing_host_key_policy(paramiko.RejectPolicy())
            else:
                # No host-key file was loaded. Paramiko retains this key only on this ephemeral client.
                c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(host, port=port, username=username, password=password, timeout=timeout,
                      look_for_keys=False, allow_agent=False)
            ch = c.get_transport().open_session()
            ch.settimeout(timeout)
            ch.exec_command(command)
            # Read until the device closes the channel (spec 276): IOS pauses between ping probes, and a plain read
            # could return at the pause with the summary still to come. Bounded by a deadline.
            buf, deadline = bytearray(), time.monotonic() + max(timeout * 3, 30)
            while time.monotonic() < deadline:
                data = ch.recv(65536)
                if not data:
                    break
                if len(buf) + len(data) > 32 * 1024 * 1024:
                    raise CollectionRefused('incomplete_ssh_output')
                buf.extend(data)
            else:
                raise TimeoutError('incomplete_ssh_output')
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
    if cached is not None and cached.get('platform') in platforms.IOS and (not ipv6 or 'show ipv6 route' in cached.get('outputs', {})):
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


def collect_nxos(name, run, *, budget: Budget, cache=None, max_age_ms=15 * 60 * 1000, tenant=None,
                 now_ms=None, ipv6=False):
    """Fixed passive reads. Never persist raw interface configuration or reuse another family as proof."""
    now_ms = now_ms or int(time.time() * 1000)
    wanted = nxos.COMMANDS + (nxos.V6_COMMANDS if ipv6 else ())
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
    if (cached and cached.get('platform') == 'nxos' and isinstance(cached.get('outputs'), dict)
            and set(wanted) <= set(cached['outputs'])):
        return cached
    outputs = {}
    for index, command in enumerate(wanted):
        budget.charge(1, new_device=index == 0)
        text = run(command)
        if not isinstance(text, str) or len(text) > 32 * 1024 * 1024:
            raise CollectionRefused('invalid_nxos_output')
        if command == 'show version' and platforms.observed(text) != 'nxos':
            raise CollectionRefused('nxos_identity_unconfirmed')
        outputs[command] = nxos.scoped_config(text) if command == nxos.CONFIG else redact(text)
    data = {'platform': 'nxos', 'tenant': tenant, 'source': 'nxos-ssh', 'collected_ms': now_ms, 'outputs': outputs}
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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def check_authority(host):
    if (not isinstance(host, str) or not host or not re.fullmatch(
            r'(?:[A-Za-z0-9_.-]+|\[[A-Fa-f0-9:]+\])(?::[0-9]{1,5})?', host)):
        raise CollectionRefused('invalid_https_authority')
    try:
        authority = urllib.parse.urlsplit('https://' + host)
        if authority.port == 0:
            raise ValueError
    except ValueError:
        raise CollectionRefused('invalid_https_authority') from None
    return authority.hostname, authority.port or 443


def https_client(host, verify, ca_bundle):
    """One authority per collector. Login, API tokens and request headers never follow a redirect."""
    check_authority(host)
    if type(verify) is not bool or (not verify and ca_bundle is not None):
        raise CollectionRefused('conflicting_tls_policy')
    ctx = ssl.create_default_context(cafile=ca_bundle)
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ctx))


def nitro_getter(host, username, password, *, verify=True, ca_bundle=None, timeout=30):
    """NITRO REST GETs of allowlisted configuration resources (spec 274). Credentials travel in the NITRO headers of
    each request; nothing is configured and no session is created."""
    opener = https_client(host, verify, ca_bundle)

    def get(resource):
        if not _ns.allowed(resource):
            raise CollectionRefused(f'resource not allowlisted: {resource!r}')
        req = urllib.request.Request(f'https://{host}/nitro/v1/config/{resource}', method='GET',
                                     headers={'X-NITRO-USER': username, 'X-NITRO-PASS': password, 'Accept': 'application/json'})
        with opener.open(req, timeout=timeout) as r:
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

    def __init__(self, host, username, password, *, verify=True, ca_bundle=None, timeout=30):
        self.host, self.timeout = host, timeout
        self.opener = https_client(host, verify, ca_bundle)
        body = json.dumps({'aaaUser': {'attributes': {'name': username, 'pwd': password}}}).encode()
        req = urllib.request.Request(f'https://{host}/api/aaaLogin.json', data=body, method='POST')
        with self.opener.open(req, timeout=timeout) as r:   # noqa: S310 (fixed https path)
            a = json.loads(r.read())['imdata'][0]['aaaLogin']['attributes']
        self._token, self.version = a['token'], a.get('version')

    def get(self, path):
        if not _aci.allowed(path):
            raise CollectionRefused(f'path not allowlisted: {path!r}')
        req = urllib.request.Request(f'https://{self.host}/api/{path}', headers={'Cookie': f'APIC-cookie={self._token}'}, method='GET')
        with self.opener.open(req, timeout=self.timeout) as r:   # noqa: S310 (allowlisted https GET)
            return json.loads(r.read(64 * 1024 * 1024))


def collect_aci(name, api, *, budget: Budget, cache=None, tenant=None, max_age_ms=15 * 60 * 1000, now_ms=None):
    """The fabric's tenants, VRFs, bridge domains, EPGs, L3Out external EPGs, contracts, filters and learned endpoints,
    one class query each (spec 272, AC29). A class the APIC refuses is recorded as missing, never assumed empty."""
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
    if cached is not None:
        return cached
    first = not callable(api)
    if not first:
        budget.charge(1, new_device=True)
        api = api()
    classes = {}
    for cls in _aci.CLASSES:
        budget.charge(1, new_device=first)
        first = False
        try:
            classes[cls] = api.get(f'class/{cls}.json').get('imdata', [])
        except urllib.error.HTTPError as exc:
            classes[cls] = {'error': exc.code}
    data = {'name': name, 'source': 'apic-rest', 'collected_ms': now_ms, 'version': getattr(api, 'version', None), 'classes': classes}
    data['tenant'] = tenant
    _cache_write(cache, name, data)
    return data


class FmcApi:
    """FMC REST: one token (POST auth/generatetoken, the only non-GET request) and allowlisted GETs (spec 271)."""

    def __init__(self, host, username, password, *, verify=True, ca_bundle=None, timeout=20):
        self.host, self.timeout = host, timeout
        self.opener = https_client(host, verify, ca_bundle)
        req = urllib.request.Request(f'https://{host}/api/fmc_platform/v1/auth/generatetoken', method='POST', data=b'',
                                     headers={'Authorization': 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()})
        with self.opener.open(req, timeout=timeout) as r:   # noqa: S310 (fixed https path)
            self._token = r.headers.get('X-auth-access-token')
            self.domain = r.headers.get('DOMAIN_UUID')
        if not self._token or not self.domain:
            raise CollectionRefused('FMC did not return a token and domain')

    def get(self, path, query=None):
        if not _fmc.allowed(path, query):
            raise CollectionRefused(f'path not allowlisted: {path!r}')
        q = ('?' + urllib.parse.urlencode(query)) if query else ''
        req = urllib.request.Request(f'https://{self.host}/api/{path}{q}', headers={'X-auth-access-token': self._token}, method='GET')
        with self.opener.open(req, timeout=self.timeout) as r:   # noqa: S310 (allowlisted https GET)
            return json.loads(r.read(16 * 1024 * 1024))


def collect_fmc(name, api, *, budget: Budget, devices=None, cache=None, tenant=None, max_age_ms=15 * 60 * 1000, now_ms=None, max_pages=5, page=1000):
    """The configured access policies of the named FTD devices (all devices if none are named), the objects they use,
    their interfaces' security zones and the devices with changes not yet deployed (spec 271, AC28)."""
    now_ms = now_ms or int(time.time() * 1000)
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
    if cached is not None and (devices is None or set(devices) <= set(cached.get('devices') or {})):
        return cached
    first = [not callable(api)]
    if not first[0]:
        budget.charge(1, new_device=True)
        api = api()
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
    data['tenant'] = tenant
    _cache_write(cache, name, data)
    return data


def rest_getter(host, username, password, *, verify=True, ca_bundle=None, timeout=20):
    opener = https_client(host, verify, ca_bundle)
    auth = 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()

    def get(path):
        if path not in _f5.PATHS:
            raise CollectionRefused(f'path not allowlisted: {path!r}')
        req = urllib.request.Request(f'https://{host}/mgmt/tm/{path}', headers={'Authorization': auth}, method='GET')
        with opener.open(req, timeout=timeout) as r:   # noqa: S310 (allowlisted https GET)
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


def ise_getter(host, username, password, *, verify=True, ca_bundle=None, timeout=20):
    """GET-only access to the ISE paths ise.allowed() accepts (spec 267). Returns (status, body text). Redirects are
    not followed: ISE answers a disabled API with a redirect to its login page."""
    opener = https_client(host, verify, ca_bundle)
    auth = 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()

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


def collect_ise(name, get, addresses, *, budget: Budget, cache=None, tenant=None, max_age_ms=15 * 60 * 1000, now_ms=None):
    """Sessions for the given addresses and the downloadable ACLs they received. Fresh cached sessions are reused
    when they cover every address asked for."""
    now_ms = now_ms or int(time.time() * 1000)
    addresses = [str(a) for a in addresses]
    cached = _cache_read(cache, name, max_age_ms, now_ms, tenant)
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
    data['tenant'] = tenant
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


__all__ = ['collect_iosxe', 'collect_nxos', 'collect_asa', 'collect_fmc', 'FmcApi', 'collect_aci', 'ApicApi', 'collect_netscaler', 'nitro_getter', 'collect_bigip', 'collect_ise', 'ise_getter', 'ssh_runner', 'rest_getter', 'snapshot', 'CollectionRefused', 'BudgetExhausted']
