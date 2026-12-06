"""Daemon HTTP API authentication (spec 209 FR-001, audit A-03).

The daemon API on 127.0.0.1:${BGP_API_PORT} used to accept any local request,
including a browser's cross-site POST. Every request now passes this gate first,
in the order of contracts/daemon-api-auth.md; a refusal never reaches a route
handler. The key lives in an owner-private file under the runtime's
``netclaw-federation`` directory and never travels in argv, ``.env`` or
``openclaw.json``.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import stat
from pathlib import Path

HEADER = 'x-netclaw-daemon-key'
KEY_NAME = 'NETCLAW_DAEMON_API_KEY'
FILE_ENV = 'NETCLAW_DAEMON_API_KEY_FILE'
FILE_NAME = 'daemon-api.env'
MAX_BODY = 4 * 1024 * 1024
MAX_HEADER_BYTES = 64 * 1024
_MAX_KEY = 128
_LINE = re.compile(rb'NETCLAW_DAEMON_API_KEY=([A-Za-z0-9_-]{43,128})\n?')
_SINGLE = ('host', 'origin', 'content-type', 'content-length', HEADER)
_BROWSER = frozenset({'origin', 'cookie', 'sec-fetch-site', 'sec-fetch-dest', 'sec-fetch-user'})
_JSON = re.compile(r'application/json(\s*;\s*charset=utf-8)?', re.IGNORECASE)


class DaemonKeyError(ValueError):
    """The key file is missing or unsafe; the daemon must not start."""


class Refusal(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def default_path(runtime=None, env=None):
    env = os.environ if env is None else env
    explicit = env.get(FILE_ENV)
    if explicit:
        return Path(explicit)
    if runtime is not None:
        return Path(runtime.home) / 'netclaw-federation' / FILE_NAME
    home = env.get('HERMES_HOME') or env.get('OPENCLAW_STATE_DIR') or str(Path.home() / '.openclaw')
    return Path(home) / 'netclaw-federation' / FILE_NAME


def _read(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        raise
    except OSError as error:
        raise DaemonKeyError('daemon_key_unsafe: not a regular file') from error
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 256):
            raise DaemonKeyError('daemon_key_unsafe: owner-private regular file required')
        data = os.read(fd, 257)
    finally:
        os.close(fd)
    match = _LINE.fullmatch(data)
    if not match:
        raise DaemonKeyError('daemon_key_unsafe: one NETCLAW_DAEMON_API_KEY line required')
    return match.group(1).decode('ascii'), (info.st_ino, info.st_mtime_ns)


def _write_new(path):
    from .runtime import private_dir
    private_dir(path.parent)
    value = secrets.token_urlsafe(32)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(f'{KEY_NAME}={value}\n'.encode('ascii'))
        stream.flush()
        os.fsync(stream.fileno())


def ensure(path):
    """Create the key file if absent, then validate it (startup)."""
    path = Path(path)
    try:
        return _read(path)[0]
    except FileNotFoundError:
        try:
            _write_new(path)
        except FileExistsError:
            pass
        return _read(path)[0]


def rotate(path):
    """Replace the key atomically; a running daemon picks it up by inode/mtime."""
    path = Path(path)
    _read(path)
    temporary = path.with_name(f'.{path.name}.{secrets.token_hex(8)}.tmp')
    _write_new(temporary)
    os.replace(temporary, path)
    return _read(path)[0]


class DaemonKey:
    """The daemon's view of its key; re-reads the file when it is rotated."""

    def __init__(self, path, *, create=True):
        self.path = Path(path)
        value = ensure(self.path) if create else _read(self.path)[0]
        self._value = value
        self._stamp = _read(self.path)[1]

    def current(self):
        try:
            info = os.lstat(self.path)
            if (info.st_ino, info.st_mtime_ns) != self._stamp:
                self._value, self._stamp = _read(self.path)
        except (OSError, DaemonKeyError):
            # A file made unsafe after startup refuses every request (fail closed).
            return None
        return self._value


def parse_headers(lines):
    headers = []
    for line in lines:
        name, sep, value = line.partition(':')
        if not sep or not name or name != name.strip():
            raise Refusal(400, 'bad_request')
        headers.append((name.lower(), value.strip()))
    return headers


def check_headers(method, headers, *, port, key):
    """Header checks 1-4 and 7 of the contract; returns the declared body length."""
    names = [name for name, _ in headers]
    if 'transfer-encoding' in names or any(names.count(n) > 1 for n in _SINGLE):
        raise Refusal(400, 'bad_request')
    values = dict(headers)
    if values.get('host') not in {f'127.0.0.1:{port}', f'localhost:{port}'}:
        raise Refusal(421, 'host_refused')
    # Browsers always send Sec-Fetch-Site/Dest (and Origin on writes); Node's fetch
    # sends only Sec-Fetch-Mode, so that one header is not a browser signal.
    if any(n in _BROWSER for n in names):
        raise Refusal(403, 'browser_refused')
    supplied = values.get(HEADER, '')
    expected = key.current() if key is not None else None
    if (expected is None or not supplied or len(supplied) > _MAX_KEY or not supplied.isascii()
            or not secrets.compare_digest(supplied.encode('ascii'), expected.encode('ascii'))):
        raise Refusal(401, 'daemon_unauthorized')
    raw_length = values.get('content-length', '0')
    if not raw_length.isdigit():
        raise Refusal(400, 'bad_request')
    length = int(raw_length)
    if length and not _JSON.fullmatch(values.get('content-type', '')):
        raise Refusal(415, 'unsupported_media_type')
    if length > MAX_BODY:
        raise Refusal(413, 'payload_too_large')
    if method == 'OPTIONS':
        raise Refusal(405, 'method_not_allowed')
    return length


def parse_body(raw):
    if not raw:
        return {}
    try:
        value = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise Refusal(400, 'invalid_json')
    if not isinstance(value, dict):
        raise Refusal(400, 'invalid_json')
    return value


# ---- caller helpers -------------------------------------------------------

def key_for(runtime=None, env=None):
    """Read the key for a client. Raises DaemonKeyError/FileNotFoundError."""
    return _read(default_path(runtime, env))[0]


def headers(runtime=None, env=None, *, json_body=False):
    value = {'X-NetClaw-Daemon-Key': key_for(runtime, env)}
    if json_body:
        value['Content-Type'] = 'application/json'
    return value
