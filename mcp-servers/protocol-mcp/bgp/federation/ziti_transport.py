"""Spec 291: optional in-process OpenZiti transport for iN2N, eN2N and the mesh port.

The daemon, a member and a peer Border embed the OpenZiti SDK and bind or dial an OpenZiti service by name. No
tunneler, no intercept address, no TCP listener. Three ways in:

- classic iN2N: ``N2N_IN2N_ZITI_SERVICE`` on the Border, ``N2N_BORDER_ENDPOINT=ziti://<service>`` on the member;
- registry (schema 2): ``transport: ziti`` entries name the service in ``address_ref`` and carry no routing or bind
  address;
- classic eN2N: ``N2N_MESH_ZITI_SERVICE`` binds the mesh listener (BGP, NCFED, NCTUN); peers dial
  ``ziti://<service>``.

NetClaw TLS names, CAs, pinned application trust, exporter binding, enrollment tokens and consent run unchanged on
top of the OpenZiti connection: OpenZiti only decides who can reach the service. The caller identity name of an
accepted connection comes from the dialing SDK, and the hosting SDK does not verify it: it selects a configured
peer, it does not authenticate one. Every identity with Dial on a service is equally trusted at this layer.

The process loads one OpenZiti identity from ``N2N_ZITI_IDENTITY`` (an enrolled identity JSON, see
``netclaw peering ziti enroll``). The ``openziti`` package (pinned in ``requirements-ziti.txt``) is imported only
when a ziti endpoint is used, so nothing changes for installs that never set one. The SDK calls block (identity
load, bind, connect), so they run in a worker thread, never on the event loop.
"""

import asyncio
import os
import re
import socket
import threading
import time

SCHEME = 'ziti://'
SERVICE = r'[A-Za-z0-9_-]{1,128}'  # the registry's address_ref rule
# Prefix of the peer name an accepted OpenZiti connection reports: the caller's OpenZiti identity name.
CALLER = 'ziti-identity:'
# A caller identity name the daemon accepts, in logs and session keys; the NETCLAW_BGP_PEERS ziti_identity rule.
CALLER_NAME = r'[A-Za-z0-9._@-]{1,128}'
BIND_HINT = '; the identity needs a Bind policy for the service and an edge router'
SERVICE_WAIT = 10.0  # a freshly loaded identity may not list its services yet; seconds to keep trying

_context = None
_loaded_at = 0.0
_lock = threading.Lock()


class ZitiUnavailable(ConnectionError):
    """OpenZiti is not usable here (no identity, no package, identity did not load, no access).

    A ConnectionError, not a ValueError, so a member reports ``connection_unavailable``
    instead of a TLS trust refusal.
    """


def service_name(endpoint):
    """The service of a ``ziti://<service>`` endpoint; None for anything else. A bad name raises ValueError."""
    if not isinstance(endpoint, str) or not endpoint.startswith(SCHEME):
        return None
    name = endpoint[len(SCHEME):]
    if not re.fullmatch(SERVICE, name):
        raise ValueError('ziti://<service> needs an OpenZiti service name (letters, digits, _ and -)')
    return name


def identity_path():
    path = os.environ.get('N2N_ZITI_IDENTITY', '')
    if not path or not os.path.isabs(path) or not os.path.isfile(path):
        raise ZitiUnavailable('OpenZiti requires N2N_ZITI_IDENTITY: absolute path to an enrolled identity '
                              '(netclaw peering ziti enroll <jwt>)')
    info = os.stat(path)
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        # The identity holds the private key that grants Bind and Dial.
        raise ZitiUnavailable('N2N_ZITI_IDENTITY must be owned by this user and not readable by group or others '
                              '(chmod 600 %s)' % path)
    return path


def _sdk_error(action, service, error, hint=''):
    """ZitiUnavailable for an SDK failure: a bare Exception(code, message), or an OSError with a negative errno."""
    code = getattr(error, 'errno', None)
    if isinstance(code, int) and code < 0:
        try:
            error = '%s (%d)' % (sdk().strerror(code), code)
        except Exception:
            pass
    return ZitiUnavailable('OpenZiti %s of %s failed: %s%s' % (action, service, error, hint))


def sdk():
    try:
        import openziti
    except ImportError:
        raise ZitiUnavailable('OpenZiti requires the optional openziti package '
                              '(pip install -r mcp-servers/protocol-mcp/requirements-ziti.txt)') from None
    return openziti


def _load(timeout_ms):
    """Load the process identity once. One identity per process: ziti-sdk-py 1.7.1 aborts when one process binds
    with one identity and dials with another. The context is never released, deliberately: SDK teardown is
    fragile, and the process exit releases it."""
    global _context, _loaded_at
    with _lock:
        if _context is None:
            openziti = sdk()
            ztx, err = openziti.load(identity_path(), timeout_ms)
            if err != 0:
                raise ZitiUnavailable('OpenZiti identity did not load: ' + str(openziti.strerror(err)))
            _context, _loaded_at = ztx, time.monotonic()
        return _context


def _dial(service, timeout, sleep=time.sleep):
    ztx = _load(10000)
    # Retry only while the identity is fresh. Later, an SDK error (no Dial policy, no such service) is permanent.
    deadline = min(time.monotonic() + timeout, _loaded_at + SERVICE_WAIT)
    while True:
        try:
            sock = ztx.connect(service, timeout=timeout)
            break
        except OSError as error:
            if isinstance(error.errno, int) and error.errno < 0:
                raise _sdk_error('dial', service, error) from error
            raise
        except Exception as error:  # zitilib raises a bare Exception(code, message), e.g. no Dial policy
            if time.monotonic() >= deadline:
                raise _sdk_error('dial', service, error) from error
            sleep(0.5)
    try:
        sock.setblocking(False)
    except BaseException:
        sock.close()
        raise
    return sock


async def connect_socket(service, timeout=30.0):
    """A non-blocking socket to an OpenZiti service, dialed by name (no DNS, no local port).

    The SDK returns before the far end is reached: a router that is down or a service nobody binds shows up on the
    first read, not here. Callers bound that read (TLS handshake, NCFED and NCTUN replies, the BGP hold timer).
    """
    dial = asyncio.get_running_loop().run_in_executor(None, _dial, service, timeout)
    try:
        return await asyncio.shield(dial)
    except BaseException:
        # A thread cannot be cancelled: when the caller gives up first, close the socket the dial still returns.
        dial.add_done_callback(_close_unclaimed)
        raise


def _close_unclaimed(dial):
    if not dial.cancelled() and dial.exception() is None:
        dial.result().close()


async def open_connection(service, timeout=30.0, **kwargs):
    """asyncio.open_connection over OpenZiti; ``kwargs`` (ssl, server_hostname) pass through."""
    sock = await connect_socket(service, timeout)
    try:
        return await asyncio.wait_for(asyncio.open_connection(sock=sock, **kwargs), timeout)
    except BaseException:
        sock.close()
        raise


def _caller_socket():
    """A ZitiSocket whose accept() names the peer ``ziti-identity:<caller identity name>``.

    The dialer chooses that name. A name outside CALLER_NAME (a newline that forges a log line, say) closes the
    connection; asyncio's server skips a ConnectionAbortedError and keeps accepting.
    """
    from openziti.zitisock import ZitiSocket

    class CallerSocket(ZitiSocket):
        def accept(self):
            conn, peer = super().accept()
            name = peer[0] if isinstance(peer, tuple) and peer else None
            if not isinstance(name, str) or not re.fullmatch(CALLER_NAME, name):
                conn.close()
                raise ConnectionAbortedError('OpenZiti caller identity name refused')
            return conn, (CALLER + name, 0)

    return CallerSocket(type=socket.SOCK_STREAM)


def _bind(service, backlog):
    ztx = _load(10000)
    try:
        sock = ztx.bind(service, sock=_caller_socket())
    except ZitiUnavailable:
        raise
    except OSError as error:  # no Bind policy, no such service: OSError(-18)
        if isinstance(error.errno, int) and error.errno < 0:
            raise _sdk_error('bind', service, error, BIND_HINT) from error
        raise
    except Exception as error:  # zitilib's bare Exception(code, message)
        raise _sdk_error('bind', service, error, BIND_HINT) from error
    try:
        sock.listen(backlog)
        sock.setblocking(False)
    except BaseException:
        sock.close()
        raise
    return sock


async def bind_socket(service, backlog=16):
    """A listening, non-blocking socket bound to an OpenZiti service: no TCP port is opened.

    Each accepted connection's ``peername`` is ``('ziti-identity:<caller identity name>', 0)``.
    """
    return await asyncio.to_thread(_bind, service, backlog)


async def start_server(callback, service, backlog=16, **kwargs):
    """asyncio.start_server on an OpenZiti service; ``kwargs`` (ssl) pass through."""
    sock = await bind_socket(service, backlog)
    try:
        return await asyncio.start_server(callback, sock=sock, **kwargs)
    except BaseException:
        sock.close()
        raise
