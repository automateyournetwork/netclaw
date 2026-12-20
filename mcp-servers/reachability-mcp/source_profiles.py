"""Operator-owned reachability sources. Tool arguments never select credentials, trust roots or endpoints."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from reachability.collect import check_authority, CollectionRefused


class SourceRefused(CollectionRefused):
    """A fixed diagnostic safe for CLI and tool responses."""


ENV_KEYS = {
    # CLI username/password, MCP setting prefix
    'bigip': ('F5_USER', 'F5_PASS', 'F5'),
    'netscaler': ('NS_USER', 'NS_PASS', 'NS'),
    'apic': ('APIC_USER', 'APIC_PASS', 'APIC'),
    'fmc': ('FMC_USER', 'FMC_PASS', 'FMC'),
    'ise': ('ISE_USERNAME', 'ISE_PASSWORD', 'ISE'),
}
SINGLE = {'apic', 'fmc', 'ise'}
LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')


def require(ok, code='invalid_source_profile'):
    if not ok:
        raise SourceRefused(code)


def _unique(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj)
        obj[k] = v
    return obj


def _file(path, *, ca=False):
    require(isinstance(path, (str, Path)) and path and '\x00' not in str(path))
    path = Path(path)
    require(path.is_absolute() and path.resolve(strict=True) == path, 'unsafe_source_path')
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode), 'unsafe_source_path')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        st = os.fstat(stream.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_uid in ({0, os.geteuid()} if ca else {os.geteuid()}),
                'unsafe_source_owner')
        mode = stat.S_IMODE(st.st_mode)
        require(not mode & 0o022 if ca else mode in (0o600, 0o400), 'unsafe_source_permissions')
        stamp = (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)
        if ca:
            require(0 < st.st_size <= 4 * 1024 * 1024)
            return str(path), stamp
        raw = stream.read(65537)
        require(0 < len(raw) <= 65536)
        obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
        require(isinstance(obj, dict))
        return obj, stamp


def cache_root(cache, *identity):
    """Only nonsecret binding metadata participates in cache names."""
    if not cache:
        return None
    key = hashlib.sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest()
    return Path(cache) / ('source-' + key)


@dataclass(frozen=True, repr=False)
class Source:
    kind: str
    name: str
    host: str
    username: str = field(repr=False)
    password: str = field(repr=False)
    tenant: str | None = None
    ca_bundle: str | None = None
    verify: bool = True
    revision: tuple = ()

    def __post_init__(self):
        require(isinstance(self.name, str) and LABEL.fullmatch(self.name), 'invalid_source_alias')
        check_authority(self.host)
        for v in (self.username, self.password):
            require(isinstance(v, str) and 0 < len(v) <= 4096 and not re.search(r'[\x00-\x1f\x7f]', v),
                    'source_credentials_required')
        require(':' not in self.username, 'invalid_source_username')

    def client(self, factory):
        return factory(self.host, self.username, self.password, verify=self.verify, ca_bundle=self.ca_bundle)

    def cache(self, base):
        return cache_root(base, self.tenant, self.kind, self.name, self.host, self.verify, self.revision)


def _profiles(path):
    obj, revision = _file(path)
    require(set(obj) == {'schema_version', 'tenant', 'sources'} and type(obj['schema_version']) is int
            and obj['schema_version'] == 1 and isinstance(obj['tenant'], str) and LABEL.fullmatch(obj['tenant']))
    require(isinstance(obj['sources'], list) and 1 <= len(obj['sources']) <= 128)
    sources = []
    for entry in obj['sources']:
        require(isinstance(entry, dict) and set(entry) - {'ca_bundle'} == {'kind', 'name', 'host', 'credential_file'})
        kind = entry['kind']
        require(isinstance(kind, str) and kind in ENV_KEYS)
        credentials, stamp = _file(entry['credential_file'])
        require(set(credentials) == {'username', 'password'}, 'invalid_source_credentials')
        bundle, ca_stamp = _file(entry['ca_bundle'], ca=True) if 'ca_bundle' in entry else (None, None)
        source = Source(kind, entry['name'], entry['host'], credentials['username'], credentials['password'],
                        tenant=obj['tenant'], ca_bundle=bundle, revision=(revision, stamp, ca_stamp))
        require(all(s.name != source.name and (kind not in SINGLE or s.kind != kind) for s in sources),
                'duplicate_source')
        sources.append(source)
    return tuple(sources)


def read_profiles(path):
    try:
        return _profiles(path)
    except SourceRefused:
        raise
    except (OSError, ValueError, RecursionError, RuntimeError, CollectionRefused):
        raise SourceRefused('invalid_source_profile') from None


def legacy(args, kind, name, host):
    user, password, prefix = ENV_KEYS[kind]
    if getattr(args, 'mcp', False):
        user, password = f'REACHABILITY_{prefix}_USER', f'REACHABILITY_{prefix}_PASSWORD'
    return Source(kind, name, host, os.environ.get(user), os.environ.get(password),
                  tenant=args.tenant, verify=not args.insecure)


def bind(args, raw):
    """Resolve every direct endpoint before the first request. A profile has exactly one trusted tenant."""
    path = getattr(args, 'source_profiles', None)
    if path:
        require(not args.insecure and not getattr(args, 'lab_allow_unknown_ssh', False), 'profile_requires_verification')
        require(not any(getattr(args, k, None) for k in ENV_KEYS), 'mixed_source_configuration')
        sources = read_profiles(path)
        tenant = sources[0].tenant
        require(args.tenant in (None, tenant) and raw.get('tenant') in (None, tenant), 'source_tenant_mismatch')
        raw['tenant'] = args.tenant = tenant
        if getattr(args, 'reference', None):
            reference = args.reference if isinstance(args.reference, dict) else json.loads(args.reference)
            require(isinstance(reference, dict) and reference.get('tenant') in (None, tenant), 'source_tenant_mismatch')
            args.reference = dict(reference, tenant=tenant)
        return sources
    sources = []
    for kind in ENV_KEYS:
        targets = getattr(args, kind, None)
        if not targets:
            continue
        if kind in SINGLE:
            sources.append(legacy(args, kind, kind.upper(), targets))
            continue
        require(len(targets) == 1, 'multiple_hosts_require_source_profiles')
        target = targets[0]
        alias, _, host = target.rpartition('=')
        if not alias:
            prefix = 'NS' if kind == 'netscaler' else 'BIGIP'
            alias = f'{prefix}_{check_authority(host)[0].replace(":", "_")}'
        sources.append(legacy(args, kind, alias, host))
    require(len({s.name for s in sources}) == len(sources), 'duplicate_source')
    return tuple(sources)


def targeted_bigip(args, name, entry):
    host = entry['host']
    if ':' in host and not host.startswith('['):
        host = f'[{host}]'
    host = f"{host}:{entry.get('port', 443)}"
    if not getattr(args, 'source_profiles', None) and not getattr(args, 'bigip', None):
        return legacy(args, 'bigip', name, host)
    for source in args.rest_sources:
        if (source.kind == 'bigip' and source.name == name and check_authority(host) == check_authority(source.host)
                and entry.get('tenant') in (None, source.tenant)):
            return source
    raise SourceRefused('inventory_source_mismatch')
