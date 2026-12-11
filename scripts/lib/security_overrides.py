"""Security-floor overrides for upstream-pinned Python runtimes (spec 211, F-001).

Upstream Hermes exact-pins some packages at versions with published advisories.
A constraint cannot raise an exact pin, so the installer passes
``config/security-overrides.txt`` to ``uv pip install --override`` and drops the
same names from the runtime's constraint file. Policy: docs/DEPENDENCY-POLICY.md.

Operator knobs, read from the environment unless the caller passes them:

* ``NETCLAW_DEP_OVERRIDES=/path/file``: add or replace entries by package name.
  A line ``!name`` removes that entry, so the upstream pin applies again.
* ``NETCLAW_SECURITY_OVERRIDES=off``: skip the tracked file. Upstream pins win.
  This prints a loud warning, because it reinstates known-vulnerable versions.

Stdlib only.
"""
import atexit
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

TRACKED = 'config/security-overrides.txt'
ENV_FILE = 'NETCLAW_DEP_OVERRIDES'
ENV_SWITCH = 'NETCLAW_SECURITY_OVERRIDES'
OFF_VALUES = frozenset(('off', '0', 'false', 'no', 'disabled'))
_NAME = re.compile(r'^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)')


def canonical(name):
    """PEP 503 normalized project name."""
    return re.sub(r'[-_.]+', '-', name).lower()


def _lines(path):
    for raw in Path(path).read_text(encoding='utf-8').splitlines():
        line = raw.split(' #', 1)[0].split('\t#', 1)[0].strip()
        if line and not line.startswith('#'):
            yield line


def parse(path):
    """Return ({name: requirement}, {removed names}) for an override file."""
    entries, removed = {}, set()
    for line in _lines(path):
        if line.startswith('!'):
            removed.add(canonical(line[1:].strip()))
            continue
        match = _NAME.match(line)
        if not match or line.startswith('-'):
            raise ValueError(f'{path}: unsupported override line {line!r} (use "name==version" or "!name")')
        entries[canonical(match.group(1))] = line
    return entries, removed


def disabled_by_env(value=None):
    value = os.environ.get(ENV_SWITCH, '') if value is None else value
    return value.strip().lower() in OFF_VALUES


def _warn(stream, text):
    bar = '!' * 78
    print(f'{bar}\nWARNING: {text}\n{bar}', file=stream, flush=True)


def effective(root, *, user_file=None, disabled=None, stream=None):
    """Return (overrides {name: requirement}, names to drop from the constraints)."""
    stream = stream or sys.stderr
    root = Path(root)
    tracked, _ = parse(root / TRACKED)
    drop = set(tracked)
    if disabled is None:
        disabled = disabled_by_env()
    overrides = {} if disabled else dict(tracked)
    if disabled:
        _warn(stream, f'{ENV_SWITCH}=off: NetClaw security-floor overrides are DISABLED. '
              f'Upstream pins with known advisories will be installed: {", ".join(sorted(tracked))}. '
              'See docs/DEPENDENCY-POLICY.md.')
    user_file = (os.environ.get(ENV_FILE) or None) if user_file is None else user_file
    if user_file:
        path = Path(user_file).expanduser()
        if not path.is_file():
            raise ValueError(f'{ENV_FILE} points to {path}, which is not a readable file')
        added, removed = parse(path)
        for name in removed:
            overrides.pop(name, None)
        overrides.update(added)
        drop |= set(added) | removed
        if removed & set(tracked):
            _warn(stream, f'{path} removes security floors for: {", ".join(sorted(removed & set(tracked)))}.')
        print(f'NetClaw dependency overrides: operator file {path} applied.', file=stream, flush=True)
    return overrides, drop


def uv_args(root, constraints, *, user_file=None, disabled=None, stream=None):
    """Arguments for ``uv pip install``: ``-c <constraints>`` and ``--override <file>``.

    Both files are written to a private temporary directory that is removed at exit.
    """
    stream = stream or sys.stderr
    overrides, drop = effective(root, user_file=user_file, disabled=disabled, stream=stream)
    workdir = Path(tempfile.mkdtemp(prefix='netclaw-overrides-'))
    os.chmod(workdir, 0o700)
    atexit.register(shutil.rmtree, workdir, True)
    kept = []
    for raw in Path(constraints).read_text(encoding='utf-8').splitlines():
        match = _NAME.match(raw.strip())
        if match and not raw.lstrip().startswith(('#', '-')) and canonical(match.group(1)) in drop:
            continue
        kept.append(raw)
    effective_constraints = workdir / 'constraints.txt'
    effective_constraints.write_text('\n'.join(kept) + '\n', encoding='utf-8')
    args = ['-c', str(effective_constraints)]
    if overrides:
        override_file = workdir / 'overrides.txt'
        override_file.write_text(''.join(line + '\n' for _, line in sorted(overrides.items())), encoding='utf-8')
        args += ['--override', str(override_file)]
        print('NetClaw security overrides: ' + ', '.join(line for _, line in sorted(overrides.items())),
              file=stream, flush=True)
    return args
