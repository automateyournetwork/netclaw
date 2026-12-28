#!/usr/bin/env python3
"""Read-only observation of OpenClaw and Hermes installations on this host (spec 315).

NetClaw must never change an installation it did not create. This module finds
them, including the macOS OpenClaw app whose CLI is not on PATH, and reports the
homes and ports they reserve. It opens only named, non-secret configuration
files, never follows a final symlink, and never executes an installation's own
CLI. Unknown or unparsable layouts fail closed: the installation is reported and
its default ports stay reserved.

Standalone on purpose: Python 3.8+ standard library only, so the legacy
install.sh/setup.sh guards can call it before a Python 3.10 engine exists.
"""
import argparse
import glob
import json
import os
from pathlib import Path
import platform as _platform
import plistlib
import re
import stat
import subprocess
import sys

DEFAULT_GATEWAY_PORT = 18789
# OpenClaw derives browser control (G+2) and a browser CDP range (G+9..G+108)
# from the gateway port G; 18799 is its fixed default relay port.
DERIVED_SPAN = 108
RELAY_PORT = 18799
APP_BUNDLE_ID = 'ai.openclaw.mac'
CONFIG_LIMIT = 1024 * 1024
PLIST_LIMIT = 1024 * 1024
RUN_LIMIT = 16 * 1024 * 1024
OPENCLAW_KINDS = ('openclaw-app', 'openclaw-cli', 'netclaw-legacy', 'netclaw-engine', 'unknown-openclaw')
# Names that may hold credentials or live channels. They are never opened.
NEVER_OPEN = re.compile(r'(token|secret|\.env$|auth|\.sock$|\.key$|credential|password)', re.I)

# Audit hook for tests: every path this module opens is appended here.
OPENED = []


def _read(path, limit):
    """Bounded read of a regular file without following a final symlink."""
    path = Path(path)
    if NEVER_OPEN.search(path.name):
        raise PermissionError('refused_secret_path')
    fd = os.open(str(path), os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError('unsafe_or_oversized')
        OPENED.append(str(path))
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise ValueError('oversized')
            chunks.append(chunk)
        return b''.join(chunks)
    finally:
        os.close(fd)


def _exists(path):
    try:
        os.lstat(str(path))
        return True
    except OSError:
        return False


def _is_dir(path):
    try:
        return stat.S_ISDIR(os.lstat(str(path)).st_mode)
    except OSError:
        return False


def _nonempty_dir(path):
    try:
        if not _is_dir(path):
            return False
        with os.scandir(str(path)) as entries:
            return any(True for _ in entries)
    except OSError:
        return False


def _norm(path):
    return os.path.normpath(os.path.abspath(str(path)))


def overlaps(first, second):
    a, b = _norm(first), _norm(second)
    return a == b or a.startswith(b.rstrip('/') + '/') or b.startswith(a.rstrip('/') + '/')


def _bundle(app):
    """Identity of one OpenClaw.app bundle, or a fail-closed placeholder."""
    record = {'path': str(app), 'bundleId': None, 'version': None}
    try:
        data = plistlib.loads(_read(Path(app) / 'Contents/Info.plist', PLIST_LIMIT))
        record['bundleId'] = data.get('CFBundleIdentifier') if isinstance(data.get('CFBundleIdentifier'), str) else None
        record['version'] = data.get('CFBundleShortVersionString') if isinstance(data.get('CFBundleShortVersionString'), str) else None
    except Exception:
        pass
    return record


def _gateway(config_path):
    """Only gateway.mode, gateway.port and the remote host are read."""
    result = {'mode': 'unknown', 'port': None, 'remoteHost': None}
    try:
        data = json.loads(_read(config_path, CONFIG_LIMIT))
    except FileNotFoundError:
        # A home with no config yet (app never opened) uses the defaults.
        result['mode'] = 'local'
        return result
    except Exception:
        return result
    gateway = data.get('gateway') if isinstance(data, dict) else None
    if not isinstance(gateway, dict):
        result['mode'] = 'local'
        return result
    mode = gateway.get('mode')
    result['mode'] = mode if mode in ('local', 'remote') else ('local' if mode is None else 'unknown')
    port = gateway.get('port')
    if isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536:
        result['port'] = port
    remote = gateway.get('remote')
    if isinstance(remote, dict) and isinstance(remote.get('url'), str):
        match = re.match(r'^[a-z][a-z0-9+.-]*://([^/:?#@]+)', remote['url'], re.I)
        result['remoteHost'] = match.group(1) if match else None
    return result


def _bands(kind, gateway, endpoints=()):
    if kind not in OPENCLAW_KINDS:
        return []
    start = gateway.get('port') or DEFAULT_GATEWAY_PORT
    bands = [{'start': start, 'end': min(start + DERIVED_SPAN, 65535), 'reason': 'gateway-and-derived'}]
    if kind != 'netclaw-engine':
        bands.append({'start': RELAY_PORT, 'end': RELAY_PORT, 'reason': 'default-relay'})
    for port in endpoints:
        if isinstance(port, int) and not any(b['start'] <= port <= b['end'] for b in bands):
            bands.append({'start': port, 'end': port, 'reason': 'endpoint'})
    return bands


def _services(runner, platform_name, home):
    """Service names only, as evidence. Failures are ignored."""
    labels = []
    agents = Path(home) / 'Library/LaunchAgents'
    if platform_name == 'macos':
        try:
            with os.scandir(str(agents)) as entries:
                for entry in entries:
                    if entry.name.startswith('ai.openclaw.') and entry.name.endswith('.plist'):
                        labels.append(entry.name[:-len('.plist')])
        except OSError:
            pass
        out = runner(['/bin/launchctl', 'list'])
        for line in out.splitlines():
            parts = line.split()
            if parts and ('ai.openclaw.' in parts[-1]):
                labels.append(parts[-1])
    elif platform_name == 'linux':
        out = runner(['systemctl', '--user', 'list-units', '--all', '--plain', '--no-legend', 'openclaw-gateway*'])
        for line in out.splitlines():
            if line.split() and line.split()[0].startswith('openclaw-gateway'):
                labels.append(line.split()[0])
    return sorted(set(labels))


def _default_runner(argv):
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=5, env={'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LC_ALL': 'C'})
        return result.stdout[:1024 * 1024].decode('utf-8', 'replace') if result.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def _engine_homes(state_root):
    """Homes and endpoints of earlier engine runs, from the engine's own private run records."""
    found = {}
    for name in sorted(glob.glob(str(Path(state_root) / 'runs' / 'run-*.json')))[:512]:
        try:
            run = json.loads(_read(name, RUN_LIMIT))
            for claw in run.get('plan', {}).get('claws', []):
                home = claw.get('runtimeHome')
                if isinstance(home, str) and home.startswith('/'):
                    found[_norm(home)] = {'harness': claw.get('harness'),
                                          'endpoints': [p for p in (claw.get('endpoints') or {}).values() if isinstance(p, int)]}
        except Exception:
            continue
    return found


def _platform_name():
    system = _platform.system()
    return 'macos' if system == 'Darwin' else 'linux' if system == 'Linux' else 'other'


def observe(home=None, env=None, platform_name=None, app_roots=None, state_root=None, runner=None):
    """Return ExistingInstallation records (data-model.md). Never writes."""
    env = os.environ if env is None else env
    home = Path(home if home is not None else env.get('HOME') or Path.home())
    platform_name = platform_name or _platform_name()
    runner = runner or _default_runner
    if app_roots is None:
        override = env.get('NETCLAW_SETUP_APP_ROOTS')
        # Test isolation only: a host's /Applications would otherwise leak into fixtures.
        app_roots = [p for p in override.split(os.pathsep) if p] if override is not None else (
            ['/Applications', str(home / 'Applications')] if platform_name == 'macos' else [])
    if state_root is None:
        state_root = home / '.local/state/netclaw/setup'

    apps = []
    for root in app_roots:
        app = Path(root) / 'OpenClaw.app'
        if _is_dir(app):
            apps.append(_bundle(app))
    app_present = bool(apps)
    app_known = any(a['bundleId'] == APP_BUNDLE_ID for a in apps)

    homes = {}

    def add(path, origin):
        if path:
            homes.setdefault(_norm(path), set()).add(origin)

    add(home / '.openclaw', 'default-home')
    for path in sorted(glob.glob(str(home / '.openclaw-*')))[:64]:
        if _is_dir(path):
            add(path, 'profile-home')
    add(home / '.hermes', 'hermes-home')
    for key in ('OPENCLAW_STATE_DIR', 'OPENCLAW_HOME'):
        if env.get(key, '').startswith('/'):
            add(env[key], 'env:' + key)
    if env.get('HERMES_HOME', '').startswith('/'):
        add(env['HERMES_HOME'], 'env:HERMES_HOME')
    descriptor = Path(env.get('XDG_CONFIG_HOME') or home / '.config') / 'netclaw/runtime.json'
    try:
        value = json.loads(_read(descriptor, 65536))
        if isinstance(value.get('home'), str) and value['home'].startswith('/'):
            add(value['home'], 'netclaw-runtime-descriptor')
    except Exception:
        pass
    engine = _engine_homes(state_root)
    for path in engine:
        add(path, 'engine-run')

    labels = _services(runner, platform_name, home)
    default_home = _norm(home / '.openclaw')
    records = []
    for path, origins in sorted(homes.items()):
        is_default = path == default_home
        hermes = 'hermes-home' in origins or 'env:HERMES_HOME' in origins
        marker = _exists(Path(path) / '.netclaw-setup-owner.json')
        if not _nonempty_dir(path) and not (is_default and app_present):
            continue
        evidence = sorted(origins)
        if marker:
            kind = 'netclaw-engine'
        elif is_default and app_present:
            kind = 'openclaw-app' if app_known else 'unknown-openclaw'
        elif _exists(Path(path) / 'netclaw-components.conf'):
            kind = 'netclaw-legacy'
        elif hermes or _exists(Path(path) / 'config.yaml') and not _exists(Path(path) / 'openclaw.json'):
            kind = 'hermes'
        else:
            kind = 'openclaw-cli'
        if _exists(Path(path) / 'netclaw-components.conf'):
            evidence.append('legacy-manifest')
        profile = None
        if kind in OPENCLAW_KINDS:
            name = os.path.basename(path)
            profile = 'default' if is_default else name[len('.openclaw-'):] if name.startswith('.openclaw-') else None
        gateway = {'mode': 'unknown', 'port': None, 'remoteHost': None}
        if kind in OPENCLAW_KINDS:
            config = Path(path) / 'openclaw.json'
            if 'env:OPENCLAW_STATE_DIR' in origins and env.get('OPENCLAW_CONFIG_PATH', '').startswith('/'):
                config = Path(env['OPENCLAW_CONFIG_PATH'])
            gateway = _gateway(config)
        cli = Path(path) / 'bin/openclaw'
        own_labels = []
        if profile:
            wanted = {'ai.openclaw.gateway', 'ai.openclaw.node'} if profile == 'default' else {'ai.openclaw.' + profile}
            own_labels = [l for l in labels if l in wanted or (profile == 'default' and l.startswith('application.' + APP_BUNDLE_ID))
                          or l in ('openclaw-gateway' + ('' if profile == 'default' else '-' + profile),
                                   'openclaw-gateway' + ('' if profile == 'default' else '-' + profile) + '.service')]
        records.append({
            'kind': kind,
            'home': path,
            'cli': str(cli) if _exists(cli) else None,
            'appBundle': apps[0] if kind in ('openclaw-app', 'unknown-openclaw') else None,
            'profile': profile,
            'serviceLabels': own_labels,
            'gateway': gateway,
            'reservedPorts': _bands(kind, gateway, engine.get(path, {}).get('endpoints', ())),
            'evidence': evidence,
            'managedBy': 'netclaw-engine' if marker else 'none',
        })
    return records


def conflicts(plan, records):
    """Plan errors ({pointer, code}) against existing installations. Copies no values."""
    errors = []
    for index, claw in enumerate(plan.get('claws', [])):
        pointer = '/claws/%d' % index
        home = claw.get('runtimeHome') or ''
        own = [r for r in records if home and _norm(r['home']) == _norm(home) and r['managedBy'] == 'netclaw-engine']
        if home and any(r['managedBy'] == 'none' and overlaps(home, r['home']) for r in records):
            errors.append({'pointer': pointer + '/runtimeHome', 'code': 'home_belongs_to_existing_installation'})
        for port in (claw.get('endpoints') or {}).values():
            for record in records:
                if record in own:
                    continue
                if any(b['start'] <= port <= b['end'] for b in record['reservedPorts']):
                    errors.append({'pointer': pointer + '/endpoints', 'code': 'endpoint_reserved_by_existing_installation'})
                    break
            else:
                continue
            break
    return errors


def reserved_bands(records):
    return sorted({(b['start'], b['end']) for r in records for b in r['reservedPorts']})


def guard_home(target, records):
    """Legacy-installer guard (FR-024): the app's home is never a legacy target."""
    for record in records:
        if record['kind'] in ('openclaw-app', 'unknown-openclaw') and overlaps(target, record['home']):
            return record
    return None


def summary(records):
    if not records:
        return 'No existing OpenClaw or Hermes installation found.'
    lines = []
    for r in records:
        label = {'openclaw-app': 'OpenClaw app', 'openclaw-cli': 'OpenClaw', 'netclaw-legacy': 'NetClaw (install.sh)',
                 'netclaw-engine': 'NetClaw (netclaw setup)', 'hermes': 'Hermes', 'unknown-openclaw': 'OpenClaw app (unrecognized)'}[r['kind']]
        version = (r['appBundle'] or {}).get('version')
        gateway = r['gateway']
        detail = []
        if version:
            detail.append('version ' + version)
        if r['kind'] in OPENCLAW_KINDS:
            detail.append('gateway ' + gateway['mode'] + (' port %d' % gateway['port'] if gateway['port'] else ' default port') )
            detail.append('reserved ports ' + ', '.join('%d-%d' % (b['start'], b['end']) if b['start'] != b['end'] else str(b['start'])
                                                       for b in r['reservedPorts']))
        lines.append('%s at %s (%s). Left unchanged.' % (label, r['home'], '; '.join(detail) if detail else 'no gateway'))
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--json', action='store_true')
    group.add_argument('--summary', action='store_true')
    group.add_argument('--has-existing', action='store_true', help='exit 0 if any installation exists, else 1')
    group.add_argument('--guard-home', metavar='PATH', help='exit 3 if PATH belongs to the OpenClaw app')
    args = parser.parse_args(argv)
    records = observe()
    if args.json:
        print(json.dumps(records, indent=2, sort_keys=True))
        return 0
    if args.summary:
        print(summary(records))
        return 0
    if args.has_existing:
        return 0 if records else 1
    found = guard_home(args.guard_home, records)
    if found:
        sys.stderr.write('Refused: %s belongs to the OpenClaw app (%s). The legacy installer would overwrite its '
                         'configuration and service.\nInstall NetClaw beside it instead: scripts/netclaw setup\n'
                         % (args.guard_home, found['home']))
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
