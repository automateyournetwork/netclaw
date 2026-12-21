"""Bounded, read-only inventory for enterprise-compat. No runtime/plugin imports or execution."""
from __future__ import annotations

import contextlib
import itertools
import json
import os
from pathlib import Path
import re
import stat

KINDS = {'mcp': 'mcp-server', 'skill': 'skill', 'agent': 'agent', 'workspace': 'workspace',
         'plugin': 'plugin', 'integration': 'integration', 'provider': 'model-provider',
         'auth': 'authentication', 'runtime': 'runtime', 'capability': 'capability'}
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')
MAX_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 16384
MAX_ROOTS = 256


@contextlib.contextmanager
def directory(path):
    """Walk from a trusted absolute anchor. Reject symlinks in every component."""
    path = Path(path).absolute()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            if part == '..':
                raise ValueError('unsafe directory')
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _bad_number(_):
    raise ValueError('invalid number')


def read_object(path):
    path = Path(path)
    with directory(path.parent) as parent:
        if not stat.S_ISREG(os.stat(path.name, dir_fd=parent, follow_symlinks=False).st_mode):
            raise ValueError('expected a regular file')
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(path.name, flags, dir_fd=parent), 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('expected a regular file')
            raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('inventory input too large')
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_bad_number)
    if not isinstance(data, dict):
        raise ValueError('expected a JSON object')
    return data


def _name(value):
    return isinstance(value, str) and bool(NAME.fullmatch(value))


def _object(value):
    return value if isinstance(value, dict) else {}


def _paths(value):
    if value is None:
        return []
    return [value] if isinstance(value, (str, Path)) else list(value)


def _disabled(entry):
    return entry is False or _object(entry).get('enabled') is False or _object(entry).get('disabled') is True


class Inventory:
    def __init__(self):
        self.components = {}
        self.warnings = []
        self.roots = {}
        self.count = 0
        self.entries_scanned = 0

    def warn(self, code, source):
        if len(self.warnings) >= MAX_ENTRIES:
            raise ValueError('too many warnings')
        self.warnings.append({'code': code, 'source': source})

    def observe(self, kind, name, source, **details):
        self.count += 1
        if self.count > MAX_ENTRIES:
            raise ValueError('too many observations')
        if not _name(name):
            self.warn('identifier_omitted', source)
            return
        key = f'{kind}:{name}'
        entry = self.components.setdefault(key, {'sources': []})
        entry['sources'].append({'source': source, **details})

    def declarations(self, data):
        """Assertions apply to a component, never as an automatic grant on its instances."""
        fields = {'id', 'used', 'authorized', 'operations'}
        if set(data) != {'components'} or not isinstance(data['components'], list) or len(data['components']) > MAX_ENTRIES:
            raise ValueError('invalid inventory')
        seen = set()
        for record in data['components']:
            if not isinstance(record, dict) or not isinstance(record.get('id'), str) or set(record) - fields:
                raise ValueError('invalid inventory row')
            key = record['id']
            kind, _, name = key.partition(':')
            ops = record.get('operations', [])
            if (kind not in KINDS or not _name(name) or key in seen
                    or any(type(record[k]) is not bool for k in ('used', 'authorized') if k in record)
                    or not isinstance(ops, list) or len(ops) > 64 or not all(map(_name, ops))):
                raise ValueError('invalid inventory declaration')
            seen.add(key)
            item = self.components.setdefault(key, {'sources': []})
            item.update({k: v for k, v in record.items() if k != 'id'})

    def servers(self, config, source, disabled=False):
        maps = [('mcpServers', config.get('mcpServers', {})), ('mcp_servers', config.get('mcp_servers', {})),
                ('mcp.servers', _object(config.get('mcp')).get('servers', {}))]
        if any(k in config for k in ('$include', 'include', 'imports')):
            self.warn('external_configuration_not_loaded', source)
        if 'mcp' in config and not isinstance(config['mcp'], dict):
            self.warn('invalid_mcp', source)
        for field, servers in maps:
            origin = f'{source}.{field}'
            if not isinstance(servers, dict):
                self.warn('invalid_server_map', origin)
                continue
            for index, (name, value) in enumerate(sorted(servers.items())):
                location = f'{origin}[{index}]'
                entry = _object(value)
                if not isinstance(value, dict):
                    self.warn('invalid_server', location)
                transport = entry.get('transport', entry.get('type'))
                remote = any(k in entry for k in ('url', 'serverUrl', 'baseUrl', 'endpoint')) or transport in (
                    'http', 'https', 'sse', 'streamable-http', 'streamableHttp', 'streamable_http')
                local = 'command' in entry or transport == 'stdio'
                if remote and local:
                    self.warn('ambiguous_transport', location)
                mode = 'unknown' if remote == local else ('remote' if remote else 'local')
                off = disabled or _disabled(entry) or (field == 'mcp.servers' and _disabled(config.get('mcp')))
                self.observe('mcp', name, location, transport=mode, disabled=off)
                capability = {'memory-mcp': 'memory', 'discovery-mcp': 'discovery',
                              'baseline-mcp': 'configuration-baseline',
                              'reachability-mcp': 'reachability'}.get(name)
                if capability:
                    self.observe('capability', capability, location, disabled=off)

    def named(self, entries, kind, source, disabled=False):
        if not isinstance(entries, (dict, list)):
            self.warn('invalid_component_map', source)
            return
        items = sorted(entries.items()) if isinstance(entries, dict) else (
            (_object(v).get('id', v if isinstance(v, str) else None), v) for v in entries)
        for i, (name, value) in enumerate(items):
            label = f'{source}[{i}]'
            off = disabled or _disabled(value)
            if kind == 'auth' and (name == 'entra' or _object(value).get('kind') == 'entra'):
                name = 'entra-sso'
            self.observe(kind, name, label, disabled=off)
            if kind in ('plugin', 'integration'):
                self.servers(_object(value), label, off)
                self.servers(_object(_object(value).get('config')), label + '.config', off)
            if kind == 'skill':
                self.observe('capability', 'skills', label, disabled=off)

    def model(self, value, source):
        model = _object(value)
        values = [value if isinstance(value, str) else model.get('primary')]
        fallbacks = model.get('fallbacks', [])
        if isinstance(fallbacks, list):
            values.extend(fallbacks)
        else:
            self.warn('invalid_fallbacks', source)
        for item in values:
            if isinstance(item, str) and '/' in item:
                self.observe('provider', item.split('/', 1)[0], source)
            elif item:
                self.warn('unresolved_model_provider', source)

    def add_root(self, path, label, *, optional=False):
        path = Path(path).absolute()
        if path not in self.roots:
            if len(self.roots) >= MAX_ROOTS:
                raise ValueError('too many roots')
            self.roots[path] = (label, optional)

    def workspace(self, raw, label, home, *, skills_only=False):
        if not isinstance(raw, str) or not raw or '\0' in raw:
            self.warn('invalid_workspace', label)
            return
        if raw.startswith('~/.openclaw/'):
            raw = raw[len('~/.openclaw/'):]
        path = home / raw
        skills = path if skills_only else path / 'skills'
        if not skills_only:
            self.observe('workspace', label, label)
        if skills in self.roots:
            return
        if '..' in path.parts or not path.is_relative_to(home) or raw.startswith('~') or '$' in raw:
            self.warn('workspace_requires_explicit_root', label)
            return
        self.add_root(skills, label)

    def agent(self, agent, label, home):
        if not isinstance(agent, dict):
            self.warn('invalid_agent', label)
            return
        off = _disabled(agent)
        self.servers(agent, label, off)
        if 'model' in agent:
            self.model(agent['model'], label + '.model')
        if 'workspace' in agent:
            self.workspace(agent['workspace'], label, home)
        if 'skills' in agent:
            self.named(agent['skills'], 'skill', label + '.skills', off)
        if 'integrations' in agent:
            self.named(agent['integrations'], 'integration', label + '.integrations', off)
        for field, name in (('subagents', 'sub-agent-delegation'), ('memorySearch', 'memory'),
                            ('background', 'background-tasks'), ('codeMode', 'code-mode')):
            if field in agent:
                self.observe('capability', name, label, disabled=off or _disabled(agent[field]))

    def config(self, data, home):
        self.servers(data, 'config')
        for field in ('agents', 'models', 'skills', 'plugins', 'auth'):
            if field in data and not isinstance(data[field], dict):
                self.warn('invalid_section', field)
        agents = _object(data.get('agents'))
        self.agent(agents.get('defaults', {}), 'defaults', home)
        listed = agents.get('list', [])
        if not isinstance(listed, list):
            self.warn('invalid_agent_list', 'agents')
            listed = []
        for i, agent in enumerate(listed):
            label = f'agent-{i}'
            self.observe('agent', _object(agent).get('id'), label, disabled=_disabled(agent))
            self.agent(agent, label, home)
        workspaces = data.get('workspaces', {})
        if isinstance(workspaces, (dict, list)):
            for i, value in enumerate(workspaces.values() if isinstance(workspaces, dict) else workspaces):
                self.workspace(_object(value).get('path', value), f'workspace-{i}', home)
        else:
            self.warn('invalid_workspaces', 'config')
        plugins = _object(data.get('plugins'))
        self.named(plugins.get('entries', {}), 'plugin', 'plugins.entries', _disabled(plugins))
        self.named(data.get('integrations', {}), 'integration', 'integrations')
        self.named(_object(data.get('models')).get('providers', {}), 'provider', 'models.providers')
        self.named(data.get('providers', {}), 'provider', 'providers')
        self.named(_object(data.get('auth')).get('providers', {}), 'auth', 'auth.providers')
        self.named(_object(data.get('sso')).get('providers', {}), 'auth', 'sso.providers')
        for i, profile in enumerate(_object(_object(data.get('auth')).get('profiles')).values()):
            # Profile keys can contain account addresses, retain only the provider alias.
            self.observe('provider', _object(profile).get('provider'), f'auth.profiles[{i}]')
        self.named(data.get('capabilities', {}), 'capability', 'capabilities')
        skills = _object(data.get('skills'))
        self.named(skills.get('entries', {}), 'skill', 'skills.entries')
        extra = _object(skills.get('load')).get('extraDirs', [])
        if isinstance(extra, list):
            for i, raw in enumerate(extra):
                self.workspace(raw, f'extra-{i}', home, skills_only=True)
        else:
            self.warn('invalid_extra_dirs', 'skills.load')
        if 'runtime' in data or 'model_profile' in data:
            self.profile(data, 'config')

    def profile(self, data, source):
        runtime = _object(data.get('runtime', data))
        profile = _object(runtime.get('model_profile', runtime))
        version = profile.get('runtime_version', profile.get('version'))
        kind = profile.get('runtime_kind', profile.get('kind'))
        if _name(kind) and _name(version):
            self.observe('runtime', f'{kind}-{version}', source)
        else:
            self.warn('runtime_version_unresolved', source)
        provider = profile.get('provider')
        if provider is not None:
            if provider == 'microsoft-foundry':
                provider = 'microsoft-foundry-responses'
            self.observe('provider', provider, source)
        if 'pyats' in runtime:
            self.observe('mcp', 'pyats-mcp', source + '.pyats', transport='local', disabled=_disabled(runtime['pyats']))
        if 'mcp' in runtime:
            mcp = _object(runtime['mcp'])
            if 'servers' in mcp:
                if source != 'config' or runtime is not data:
                    self.servers(runtime, source)
            else:
                bound = {'subnet': 'subnet-calc-mcp', 'subnet_summary': 'subnet-calc-mcp', 'netbox': 'netbox-mcp'}
                name = bound.get(str(mcp.get('kind')), mcp.get('server_id', mcp.get('server')))
                self.observe('mcp', name, source + '.mcp', transport='local' if name in bound.values() else 'unknown',
                             disabled=_disabled(mcp))
        if runtime is not data or source != 'config':
            self.named(runtime.get('capabilities', {}), 'capability', source + '.capabilities')

    def scan(self):
        for path, (label, optional) in self.roots.items():
            try:
                with directory(path) as fd:
                    self.scan_skills(fd, label)
            except FileNotFoundError:
                if not optional:
                    self.warn('missing_skills_root', label)
            except (OSError, ValueError):
                self.warn('unreadable_skills_root', label)

    def scan_skills(self, fd, label):
        with os.scandir(fd) as iterator:
            entries = list(itertools.islice(iterator, MAX_ENTRIES - self.entries_scanned + 1))
        self.entries_scanned += len(entries)
        if self.entries_scanned > MAX_ENTRIES:
            raise ValueError('skill scan limit')
        for item in sorted(entries, key=lambda x: x.name):
            if item.is_symlink():
                self.warn('skill_symlink_omitted', label)
                continue
            if not item.is_dir(follow_symlinks=False):
                continue
            manifest = False
            child = os.open(item.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            try:
                try:
                    manifest = stat.S_ISREG(os.stat('SKILL.md', dir_fd=child, follow_symlinks=False).st_mode)
                except FileNotFoundError:
                    pass
            finally:
                os.close(child)
            if not manifest:
                self.warn('skill_manifest_unverified', label)
            self.observe('skill', item.name, label, manifest=manifest)
            if manifest:
                self.observe('capability', 'skills', label)


def discover(path, skills=None, *, workspaces=None, inventory=None, profiles=None, shipped_root=None):
    path = Path(path).absolute()
    result = Inventory()
    home = Path(shipped_root).absolute() if shipped_root else path.parent
    for i, root in enumerate(_paths(skills)):
        result.add_root(root, f'skills-{i}')
    for i, root in enumerate(_paths(workspaces)):
        label = f'explicit-{i}'
        result.observe('workspace', label, label)
        result.add_root(Path(root) / 'skills', label)
    result.config(read_object(path), home)
    result.add_root(home / 'workspace/skills', 'default-workspace', optional=True)
    for i, profile in enumerate(_paths(profiles)):
        result.profile(read_object(profile), f'profile-{i}')
    if inventory:
        result.declarations(read_object(inventory))
    result.scan()
    return result
