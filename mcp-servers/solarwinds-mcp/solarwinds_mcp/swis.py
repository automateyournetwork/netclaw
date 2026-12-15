"""Read-only client for the SolarWinds Information Service (SWIS) JSON API.

Read-only by construction: the only method that touches the network is query(), which POSTs a
SWQL SELECT to <host>:<port>/SolarWinds/InformationService/v3/Json/Query, and only after
guard.check() has passed the statement. (SWIS takes queries by POST; Query cannot change data.)
The URL is fixed when the client is built: there is no code path to the Invoke, Create, Update,
Delete, BulkUpdate or BulkDelete endpoints, and no method that takes a path. Redirects are never
followed. Every answer is passed through guard.redact().

TLS: the certificate SWIS ships with is self-signed, names no host (CN=SolarWinds-Orion, no subject
alternative name) and often has a key that current OpenSSL refuses to validate, so ordinary
verification against it cannot succeed. When verification with SOLARWINDS_CA_BUNDLE fails and the
certificate the server presents is, byte for byte, one of the certificates in that bundle, the
client pins it: every later connection must present the same certificate (SHA-256 fingerprint).
Any other certificate still fails, and the password is never sent on a connection that failed.

One Swis for the SolarWinds of this installation (see settings.py).

    rows = get_client().query("SELECT TOP 5 Caption FROM Orion.Nodes WHERE Vendor = @v", v="Cisco")
"""
import hashlib
import re
import ssl
import threading

import requests
import urllib3
from requests.adapters import HTTPAdapter

from ._compat import UpstreamError

from . import guard
from .settings import TARGETS, get_settings, swis_url, verify

CONNECT_TIMEOUT = 10


class SwisError(UpstreamError):
    """A SWIS request failed; the message says what to check."""


_PEM_CERT = re.compile(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", re.S)


def bundle_fingerprints(path):
    """The SHA-256 fingerprints (hex) of the certificates in a PEM file; empty when it can't be read."""
    try:
        with open(path, encoding="ascii", errors="ignore") as f:
            text = f.read()
    except (OSError, TypeError):
        return set()
    out = set()
    for pem in _PEM_CERT.findall(text):
        try:
            out.add(hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest())
        except ValueError:
            continue
    return out


def peer_fingerprint(host, port, timeout=CONNECT_TIMEOUT):
    """The SHA-256 fingerprint (hex) of the certificate the server presents, or None. The handshake is
    unverified and sends nothing but the TLS hello: it only reads the certificate to compare."""
    try:
        pem = ssl.get_server_certificate((host, port), timeout=timeout)
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
    except (OSError, ValueError):
        return None


class PinnedAdapter(HTTPAdapter):
    """HTTPS to a server whose certificate must have this SHA-256 fingerprint (urllib3 checks it on every
    new connection). Chain and host name checks don't apply: the certificate itself is the trust anchor."""

    def __init__(self, fingerprint, **kwargs):
        self.fingerprint = fingerprint
        super().__init__(**kwargs)

    def init_poolmanager(self, *args, **kwargs):
        kwargs["assert_fingerprint"] = self.fingerprint
        return super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        # Requests creates separate urllib3 pools for proxies, including HTTPS_PROXY.
        proxy_kwargs["assert_fingerprint"] = self.fingerprint
        return super().proxy_manager_for(proxy, **proxy_kwargs)


class Swis:
    def __init__(self, target=None, settings=None, session=None):
        s = settings or get_settings()
        t = target if target is not None else TARGETS.current()
        self.name = t.get("name", "default")
        self.url = swis_url(t)
        if not (self.url and t.get("username") and t.get("password")):
            raise SwisError("SolarWinds needs SOLARWINDS_HOST, SOLARWINDS_USERNAME and SOLARWINDS_PASSWORD", 503)
        self.host = self.url.split("/")[2]
        self.timeout = (CONNECT_TIMEOUT, s.sw_timeout)
        self.verify = verify(t)
        if self.verify is False:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        self.session = session or requests.Session()
        self.session.auth = (t["username"], t["password"])
        self.session.headers.update({"User-Agent": "netclaw-solarwinds-mcp (read-only)"})
        self.calls = 0
        self.last_error = None
        self.pinned = None   # the fingerprint, once the server's own certificate was found in the CA bundle

    # -- the single network path -------------------------------------------------------------------
    def query(self, swql, **params):
        """Run a SWQL SELECT and return its rows as a list of dicts (redacted)."""
        swql = guard.check(swql)
        try:
            self.calls += 1
            try:
                resp = self._post(swql, params)
            except requests.exceptions.SSLError:
                if self.pinned or not self._pin():
                    raise
                resp = self._post(swql, params)
        except requests.exceptions.SSLError as e:
            self.last_error = "TLS error"
            raise SwisError("TLS error talking to SolarWinds. Check SOLARWINDS_CA_BUNDLE"
                            f": {type(e).__name__}") from None
        except requests.RequestException as e:
            self.last_error = type(e).__name__
            raise SwisError("Cannot reach SolarWinds. Check host, port and firewall. "
                            f"{type(e).__name__}", 504) from None
        if resp.status_code in (401, 403):
            self.last_error = str(resp.status_code)
            raise SwisError("SolarWinds rejected the credentials of the service account (SOLARWINDS_USERNAME / SOLARWINDS_PASSWORD)", 502)
        if resp.status_code == 400:
            # Return useful schema guidance without forwarding private request data or stack traces.
            if "cannot resolve property" in resp.text[:500].lower():
                raise SwisError("Cannot resolve property. Check column names with solarwinds_describe_entity.", 400)
            raise SwisError("SolarWinds rejected the query. Check the SWQL syntax, entity and column names.", 400)
        if not 200 <= resp.status_code < 300:
            self.last_error = str(resp.status_code)
            raise SwisError(f"SolarWinds returned HTTP {resp.status_code}")
        try:
            rows = resp.json()["results"]
        except (ValueError, KeyError, TypeError):
            raise SwisError("SolarWinds returned an answer that is not a SWIS query result") from None
        self.last_error = None
        return guard.redact(rows)

    def _post(self, swql, params):
        # With a pin, PinnedAdapter checks the certificate's fingerprint; CA verification is what failed.
        return self.session.post(f"{self.url}/Query", json={"query": swql, "parameters": params},
                                 timeout=self.timeout, verify=False if self.pinned else self.verify,
                                 allow_redirects=False)

    def _pin(self):
        """After a TLS failure: pin the server's certificate if it is one of those in the CA bundle."""
        if not isinstance(self.verify, str):
            return False
        trusted = bundle_fingerprints(self.verify)
        if not trusted:
            return False
        host, _, port = self.host.rpartition(":")
        seen = peer_fingerprint(host.strip("[]"), int(port))
        if not seen or seen not in trusted:
            return False
        self.session.mount("https://", PinnedAdapter(seen))
        self.pinned = seen
        return True


_clients = {}
_client_lock = threading.Lock()


def get_client():
    """The shared Swis."""
    name = TARGETS.current_key()
    with _client_lock:
        if name not in _clients:
            _clients[name] = Swis(TARGETS.resolve(name))
        return _clients[name]


def reset_client(client=None, name="default"):
    """For tests: replace (or drop) the shared clients."""
    with _client_lock:
        _clients.clear()
        if client is not None:
            _clients[name] = client
