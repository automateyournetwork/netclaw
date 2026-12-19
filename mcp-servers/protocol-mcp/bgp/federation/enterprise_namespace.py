"""Per-user memory and discovery namespaces for shared agents (spec 241, issue #472 7.7, AC17-19).

Since spec 252 the Border's contract v3 grant store uses NamespacedMemory for the `memory_get` and
`memory_put` analysis tools (one namespace per named account). Standard library only.
- Memory: one private directory per principal key. A caller can only name a key inside its own
  namespace; the namespace comes from the authenticated session's grantee, never from an argument.
  Directories are 0700, files 0600, symlinks are refused, and values are size-capped JSON.
- Discovery: a catalog is filtered to what the session's grant allows. Hidden entries are omitted
  without any count or hint. A revoked, expired or closed session discovers nothing.
- Offboarding: `purge` erases one principal's namespace and nothing else.
"""
import json
import os
from pathlib import Path
import re
import stat
import uuid

_PKEY = re.compile(r'^[0-9a-f]{32}$')
_KEY = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')


class NamespaceError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _private_dir(path, create=False):
    path = Path(path)
    if create:
        path.mkdir(parents=True, mode=0o700, exist_ok=True)
    try:
        info = path.lstat()
    except OSError:
        raise NamespaceError('namespace_unavailable') from None
    if not (stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077):
        raise NamespaceError('unsafe_namespace')
    return path


class NamespacedMemory:
    def __init__(self, root, *, max_value_bytes=64 * 1024, max_keys=1000):
        self._root = _private_dir(root, True)
        self._max_value, self._max_keys = max_value_bytes, max_keys

    def _dir(self, principal, create=False):
        if not isinstance(principal, str) or not _PKEY.match(principal):
            raise NamespaceError('invalid_principal')
        return _private_dir(self._root / principal, create)

    @staticmethod
    def _file(directory, key):
        if not isinstance(key, str) or not _KEY.match(key):
            raise NamespaceError('invalid_key')
        return directory / (key + '.json')

    def put(self, principal, key, value):
        directory = self._dir(principal, True)
        path = self._file(directory, key)
        try:
            raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        except (TypeError, ValueError):
            raise NamespaceError('invalid_value') from None
        if len(raw) > self._max_value:
            raise NamespaceError('value_too_large')
        if not path.exists() and len(list(directory.glob('*.json'))) >= self._max_keys:
            raise NamespaceError('namespace_full')
        tmp = directory / ('.%s.tmp' % uuid.uuid4())
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()

    def get(self, principal, key):
        try:
            directory = self._dir(principal)
        except NamespaceError as exc:
            raise NamespaceError('not_found' if exc.code == 'namespace_unavailable' else exc.code) from None
        path = self._file(directory, key)
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            raise NamespaceError('not_found') from None      # missing, a symlink and a foreign path look alike
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077):
                raise NamespaceError('unsafe_namespace')
            return json.loads(stream.read(self._max_value + 1))

    def keys(self, principal):
        try:
            directory = self._dir(principal)
        except NamespaceError as exc:
            if exc.code == 'namespace_unavailable':
                return []
            raise
        return sorted(p.stem for p in directory.glob('*.json') if not p.is_symlink())

    def purge(self, principal):
        """Erase one principal's namespace. Returns the number of entries removed."""
        try:
            directory = self._dir(principal)
        except NamespaceError as exc:
            if exc.code == 'namespace_unavailable':
                return 0
            raise
        count = 0
        for p in directory.iterdir():
            if p.is_file() or p.is_symlink():
                p.unlink()
                count += 1
        directory.rmdir()
        return count


class SessionMemory:
    """Memory bound to one session. The namespace is the grantee; there is no argument to change it."""

    def __init__(self, memory, session):
        self._m, self._s = memory, session

    def _ns(self):
        if not self._s.is_live():
            raise NamespaceError('session_not_live')
        return self._s.grant.grantee

    def put(self, key, value):
        self._m.put(self._ns(), key, value)

    def get(self, key):
        return self._m.get(self._ns(), key)

    def keys(self):
        return self._m.keys(self._ns())


def discover(session, catalog):
    """The catalog entries this session may see. Hidden entries leave no trace in the result."""
    if not session.is_live():
        return []
    out = []
    for entry in catalog:
        if not isinstance(entry, dict):
            continue
        if 'tool' in entry and entry['tool'] in session.tools:
            out.append(dict(entry))
        elif 'device' in entry and entry['device'] in session.devices:
            out.append(dict(entry))
    return out
