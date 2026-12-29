"""Spec 315 T025: find the tools a setup run will use, including off-PATH Node.

Many Macs and WSL hosts have Node only in Homebrew, nvm, fnm, volta or mise,
which a non-interactive shell's PATH may not include. The terminal review lists
each chosen path. Off-PATH directories reach EffectRunner only after that review
lists them. Nothing here installs or writes anything.

Never accepted:
  - Node outside config/installer-runtime.json `node_ranges` for the harness
  - anything inside an existing installation's home (e.g. the OpenClaw app's
    bundled Bun under ~/.openclaw/runtime)
  - a python3 other than the interpreter running the wizard (selected 3.10+)
"""
import glob
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

TOOLS = ('node', 'npm', 'uv', 'git')
VERSION = re.compile(r'^v?(\d+)\.(\d+)\.(\d+)')


def node_ranges(repository, harness='openclaw'):
    data = json.loads((Path(repository) / 'config/installer-runtime.json').read_text())
    return data['node_ranges'][harness]


def in_ranges(version, ranges):
    for r in ranges:
        if tuple(version) >= tuple(r['min']) and ('max_exclusive' not in r or tuple(version) < tuple(r['max_exclusive'])):
            return True
    return False


def _version_sort(paths):
    def key(p):
        m = re.search(r'(\d+)\.(\d+)\.(\d+)', p)
        return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)
    return sorted(paths, key=key, reverse=True)


def candidate_dirs(home, platform_name):
    """Known install locations, newest version first within each manager."""
    home = str(home)
    dirs = []
    if platform_name == 'macos':
        dirs += ['/opt/homebrew/bin']
    dirs += ['/usr/local/bin']
    dirs += _version_sort(glob.glob(home + '/.nvm/versions/node/v*/bin'))
    for base in (home + '/.local/share/fnm/node-versions', home + '/Library/Application Support/fnm/node-versions',
                 home + '/.fnm/node-versions'):
        dirs += _version_sort(glob.glob(base + '/v*/installation/bin'))
    dirs += [home + '/.volta/bin']
    dirs += _version_sort(glob.glob(home + '/.local/share/mise/installs/node/*/bin'))
    dirs += [home + '/.local/bin', home + '/.cargo/bin']
    return dirs


def _inside(path, roots):
    real = os.path.realpath(path)
    return any(real == r or real.startswith(r.rstrip('/') + '/') for r in roots)


def _probe_node(path, runner):
    try:
        out = runner([path, '--version'])
    except (OSError, subprocess.SubprocessError):
        return None
    m = VERSION.match(out.strip())
    return tuple(int(x) for x in m.groups()) if m else None


def _default_runner(argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=10, env={'PATH': '/usr/bin:/bin'}).stdout


def find_tools(repository, *, harness='openclaw', env=None, home=None, platform_name=None,
               existing_homes=(), runner=None, python=None, search_dirs=None):
    """Return {tool: {'path', 'onPath', 'version'?}} and the list of refusals seen.

    `existing_homes`: homes of installations the wizard does not own; never searched.
    `search_dirs`: replaces the known off-PATH locations (tests).
    """
    env = os.environ if env is None else env
    home = Path(home or env.get('HOME') or Path.home())
    if platform_name is None:
        platform_name = 'macos' if sys.platform == 'darwin' else 'wsl2'
    runner = runner or _default_runner
    forbidden = [os.path.realpath(h) for h in existing_homes]
    path_dirs = [d for d in env.get('PATH', '').split(os.pathsep) if d]
    ranges = node_ranges(repository, harness)
    found, refused = {}, []

    def search(tool, accept=None):
        known = candidate_dirs(home, platform_name) if search_dirs is None else list(search_dirs)
        for on_path, dirs in ((True, path_dirs), (False, known)):
            for d in dirs:
                p = os.path.join(d, tool)
                if not (os.path.isfile(p) and os.access(p, os.X_OK)):
                    continue
                if _inside(p, forbidden):
                    refused.append({'tool': tool, 'path': p, 'code': 'inside_existing_installation'})
                    continue
                extra = accept(p) if accept else {}
                if extra is None:
                    continue
                return {'path': p, 'onPath': on_path, **extra}
        return None

    def accept_node(p):
        version = _probe_node(p, runner)
        if version is None or not in_ranges(version, ranges):
            refused.append({'tool': 'node', 'path': p, 'code': 'node_unsupported',
                            'version': '.'.join(map(str, version)) if version else None})
            return None
        return {'version': '.'.join(map(str, version))}

    node = search('node', accept_node)
    if node:
        found['node'] = node
        # npm must come from the same Node installation.
        npm = os.path.join(os.path.dirname(node['path']), 'npm')
        if os.path.isfile(npm) and os.access(npm, os.X_OK):
            found['npm'] = {'path': npm, 'onPath': node['onPath']}
    for tool in ('uv', 'git'):
        item = search(tool)
        if item:
            found[tool] = item
    python = python or sys.executable
    found['python3'] = {'path': python, 'onPath': os.path.dirname(python) in path_dirs,
                        'version': '%d.%d.%d' % sys.version_info[:3]}
    return found, refused


def directories(found):
    """EffectRunner tool directories: chosen tools first, deduplicated, stable order."""
    seen = []
    for tool in ('node', 'npm', 'python3', 'uv', 'git'):
        if tool in found:
            d = os.path.dirname(found[tool]['path'])
            if d not in seen:
                seen.append(d)
    return seen


def describe(found, refused=()):
    """Review text: each chosen interpreter and where it came from."""
    lines = ['Tools this run will use:']
    for tool in ('node', 'npm', 'python3', 'uv', 'git'):
        item = found.get(tool)
        if not item:
            lines.append('  %-8s not found' % tool)
            continue
        version = (' ' + item['version']) if item.get('version') else ''
        lines.append('  %-8s %s%s%s' % (tool, item['path'], version, '' if item['onPath'] else '  (not on PATH)'))
    for r in refused:
        lines.append('  skipped  %s (%s%s)' % (r['path'], r['code'], ', ' + r['version'] if r.get('version') else ''))
    return '\n'.join(lines)
