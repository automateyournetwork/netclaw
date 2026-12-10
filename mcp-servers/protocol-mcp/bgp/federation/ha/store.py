"""Private etcd v3 coordination, with no blind retry of ambiguous mutations.

This is not an application transport. NCFED nodes alone own scoped credentials;
members and external organizations reach the existing federation execution gates.
"""
import base64
import re
import ssl
import threading
import uuid
from urllib.parse import urlsplit

import httpx

from ..protected_contract import decode, encode, ProtectedError
from .config import DELETE, HAError, check  # noqa: F401  (DELETE re-exported)

MAX_VALUE = 64 * 1024
MAX_RESPONSE = 4 * 1024 * 1024


MAX_RANGE_LIMIT = 1024
QUOTA_BYTES = 134217728   # --quota-backend-bytes in scripts/ha-r09*-*.sh


def quota_alarm(size, quota_bytes=QUOTA_BYTES):
    """Spec 209 A-09: warn at 50% and alarm at 80% of the backend quota."""
    if size * 5 >= quota_bytes * 4:
        return 'etcd_quota_critical'
    if size * 2 >= quota_bytes:
        return 'etcd_quota_warning'
    return None




def b64(value):
    return base64.b64encode(value).decode('ascii')


def prefix_end(key):
    """etcd range_end covering every key that starts with `key`."""
    raw = bytearray(key)
    while raw:
        if raw[-1] < 0xff:
            raw[-1] += 1
            return bytes(raw)
        raw.pop()
    return b'\x00'


class EtcdStore:
    def __init__(self, endpoints, *, prefix, ca, certificate, private_key,
                 username, password, timeout=2.0):
        check(isinstance(prefix, str) and re.fullmatch(
            r'/netclaw/ha/[0-9a-f\-]{36}/[0-9a-f\-]{36}/', prefix), 'invalid_etcd_scope')
        try:
            check(all(str(uuid.UUID(value)) == value for value in prefix.split('/')[3:5]), 'invalid_etcd_scope')
        except ValueError:
            raise HAError('invalid_etcd_scope') from None
        check(isinstance(endpoints, list) and 1 <= len(endpoints) <= 3, 'invalid_etcd_endpoints')
        check(len(set(endpoints)) == len(endpoints), 'invalid_etcd_endpoints')
        for endpoint in endpoints:
            url = urlsplit(endpoint)
            check(url.scheme == 'https' and url.hostname and not url.username
                  and not url.password and not url.path and not url.query and not url.fragment,
                  'etcd_tls_required')
            check(url.port is not None and 0 < url.port <= 65535, 'invalid_etcd_endpoints')
        check(isinstance(username, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', username), 'etcd_user_required')
        check(isinstance(password, str) and 16 <= len(password) <= 256, 'etcd_credential_required')
        check(type(timeout) in (float, int) and 0 < timeout <= 10, 'invalid_timeout')
        context = ssl.create_default_context(cafile=str(ca))
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.load_cert_chain(str(certificate), str(private_key))
        self.client = httpx.Client(verify=context, timeout=timeout, trust_env=False,
                                  follow_redirects=False,
                                  limits=httpx.Limits(max_connections=12, max_keepalive_connections=6))
        self.endpoints, self.prefix = tuple(endpoints), prefix
        self._username, self._password = username, password
        self._token, self._index = None, 0
        self._authentication = threading.Lock()

    def close(self):
        self.client.close()

    def _key(self, key):
        check(isinstance(key, str) and len(key) <= 240
              and re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*', key), 'invalid_etcd_key')
        return b64((self.prefix + key).encode())

    def _authenticate(self):
        if self._token is not None:
            return
        check(self._authentication.acquire(timeout=.25), 'etcd_authentication_busy', 503)
        try:
            if self._token is None:
                response = self._request('/v3/auth/authenticate',
                                         {'name': self._username, 'password': self._password},
                                         read_only=True, login=True)
                token = response.get('token')
                check(isinstance(token, str) and 0 < len(token) <= 16384, 'etcd_authentication_failed', 503)
                self._token = token
        finally:
            self._authentication.release()

    def _request(self, path, body, *, read_only=False, login=False):
        __tracebackhide__ = True
        if not login:
            self._authenticate()
        # A read may move to a healthy endpoint. A mutation is never resent,
        # including when the connection failed before an HTTP response arrived.
        for attempt in range(len(self.endpoints) if read_only else 1):
            index = self._index
            try:
                headers = {} if login else {'Authorization': self._token}
                with self.client.stream('POST', self.endpoints[index] + path,
                                        json=body, headers=headers) as response:
                    if response.status_code in (401, 403):
                        self._token = None
                        raise HAError('etcd_access_refused', 503)
                    if response.status_code >= 500 or response.status_code == 429:
                        if not read_only:
                            raise HAError('commit_unknown', 503)
                        self._index = (index + 1) % len(self.endpoints)
                        if attempt + 1 == len(self.endpoints):
                            raise HAError('no_quorum', 503)
                        continue
                    if response.status_code != 200 and read_only:
                        # Spec 209 A-09: a paged export pinned to a compacted revision restarts.
                        detail = response.read()[:4096]
                        check(b'compacted' not in detail, 'etcd_revision_compacted', 503)
                    check(response.status_code == 200, 'etcd_request_refused', 503)
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        raw.extend(chunk)
                        check(len(raw) <= MAX_RESPONSE, 'etcd_response_capacity' if read_only else 'commit_unknown', 503)
                        if path == '/v3/lease/keepalive' and b'\n' in raw:
                            raw = raw[:raw.index(b'\n')]
                            break
                    try:
                        result = decode(bytes(raw), MAX_RESPONSE)
                    except ProtectedError:
                        raise HAError('invalid_etcd_response' if read_only else 'commit_unknown', 503) from None
                    check(isinstance(result, dict) and 'error' not in result,
                          'etcd_request_refused' if read_only else 'commit_unknown', 503)
                    return result
            except httpx.HTTPError:
                self._index = (index + 1) % len(self.endpoints)
                if not read_only:
                    raise HAError('commit_unknown', 503) from None
                if attempt + 1 == len(self.endpoints):
                    raise HAError('no_quorum', 503) from None

    @staticmethod
    def _range(reply):
        try:
            rows = reply.get('kvs', [])
            check(isinstance(rows, list) and len(rows) <= 1, 'invalid_etcd_response', 503)
            if not rows:
                return None, 0
            raw = base64.b64decode(rows[0]['value'], validate=True)
            value = decode(raw, MAX_VALUE)
            revision = int(rows[0]['mod_revision'])
            check(0 < revision <= 2**53 - 1, 'invalid_etcd_response', 503)
            return value, revision
        except HAError:
            raise
        except (ProtectedError, ValueError, KeyError, TypeError):
            raise HAError('invalid_etcd_response', 503) from None

    def range_values(self, *, after=None, limit=256, revision=None):
        """Page every key and value in this cluster's scope (spec 209 A-09 snapshot export).

        Returns `{'rows': [(key, raw_value_bytes, mod_revision)], 'revision': int, 'more': bool}`.
        """
        check(type(limit) is int and 1 <= limit <= MAX_RANGE_LIMIT, 'invalid_range_limit')
        full = self.prefix.encode()
        start = full if after is None else (self.prefix + after).encode() + b'\x00'
        if after is not None:
            self._key(after)
        body = {'key': b64(start), 'range_end': b64(prefix_end(full)), 'limit': str(limit), 'serializable': False}
        if revision is not None:
            check(type(revision) is int and 0 < revision <= 2**53 - 1, 'invalid_revision')
            body['revision'] = str(revision)
        reply = self._request('/v3/kv/range', body, read_only=True)
        try:
            rows = []
            for row in reply.get('kvs', []):
                name = base64.b64decode(row['key'], validate=True).decode('utf-8')
                check(name.startswith(self.prefix), 'snapshot_scope_mismatch', 503)
                rows.append((name[len(self.prefix):], base64.b64decode(row['value'], validate=True),
                             int(row['mod_revision'])))
            check(len(rows) <= limit, 'invalid_etcd_response', 503)
            current = int(reply['header']['revision'])
            more = reply.get('more', False)
            check(type(more) is bool and 0 < current <= 2**53 - 1, 'invalid_etcd_response', 503)
            return {'rows': rows, 'revision': revision or current, 'more': more}
        except HAError:
            raise
        except (KeyError, ValueError, TypeError, UnicodeDecodeError):
            raise HAError('invalid_etcd_response', 503) from None

    def status(self, *, quota_bytes=QUOTA_BYTES):
        """Database size against the configured backend quota (spec 209 A-09).
        `alarm` is None, `etcd_quota_warning` (50%) or `etcd_quota_critical` (80%)."""
        reply = self._request('/v3/maintenance/status', {}, read_only=True)
        try:
            size = int(reply.get('dbSize', 0))
            in_use = int(reply.get('dbSizeInUse', size))
        except (TypeError, ValueError):
            raise HAError('invalid_etcd_response', 503) from None
        return {'db_size': size, 'db_size_in_use': in_use, 'quota_bytes': quota_bytes,
                'alarm': quota_alarm(size, quota_bytes)}

    def range_keys(self, prefix, *, after=None, limit=256, revision=None):
        """Page the keys under `prefix` (spec 209 A-09), names and mod_revisions only.

        `after` resumes after a key from the previous page; `revision` pins every
        page to the first page's revision, so a paged sweep or snapshot sees one
        consistent state (it must finish inside the compaction window). Returns
        `{'keys': [(key, mod_revision)], 'revision': int, 'more': bool}`.
        """
        check(isinstance(prefix, str) and prefix.endswith('/'), 'invalid_etcd_key')
        self._key(prefix[:-1])
        check(type(limit) is int and 1 <= limit <= MAX_RANGE_LIMIT, 'invalid_range_limit')
        full = (self.prefix + prefix).encode()
        if after is not None:
            check(isinstance(after, str) and after.startswith(prefix), 'invalid_etcd_key')
            self._key(after)
            start = (self.prefix + after).encode() + b'\x00'
        else:
            start = full
        body = {'key': b64(start), 'range_end': b64(prefix_end(full)), 'limit': str(limit),
                'keys_only': True, 'serializable': False}
        if revision is not None:
            check(type(revision) is int and 0 < revision <= 2**53 - 1, 'invalid_revision')
            body['revision'] = str(revision)
        reply = self._request('/v3/kv/range', body, read_only=True)
        try:
            rows = reply.get('kvs', [])
            check(isinstance(rows, list) and len(rows) <= limit, 'invalid_etcd_response', 503)
            keys = []
            for row in rows:
                name = base64.b64decode(row['key'], validate=True).decode('utf-8')
                check(name.startswith(self.prefix + prefix), 'invalid_etcd_response', 503)
                mod = int(row['mod_revision'])
                check(0 < mod <= 2**53 - 1, 'invalid_etcd_response', 503)
                keys.append((name[len(self.prefix):], mod))
            current = int(reply['header']['revision'])
            check(0 < current <= 2**53 - 1, 'invalid_etcd_response', 503)
            more = reply.get('more', False)
            check(type(more) is bool, 'invalid_etcd_response', 503)
            return {'keys': keys, 'revision': revision or current, 'more': more}
        except HAError:
            raise
        except (KeyError, ValueError, TypeError, UnicodeDecodeError):
            raise HAError('invalid_etcd_response', 503) from None

    def read(self, key):
        return self._range(self._request('/v3/kv/range',
                                        {'key': self._key(key), 'serializable': False}, read_only=True))

    def read_many(self, keys):
        named_review = isinstance(keys, (list, tuple)) and all(isinstance(k, str) for k in keys) and (
            any(k.startswith('identity/reviews/') for k in keys)
            and sum(k.startswith('members/') for k in keys) <= 1
            and all(k in ('control', 'leader') or k.startswith('identity/') or re.fullmatch(r'members/[0-9a-f]{64}', k)
                    for k in keys))
        check(isinstance(keys, (list, tuple)) and 1 <= len(keys) <= (32 if named_review else 16)
              and len(set(keys)) == len(keys), 'invalid_read_batch')
        response = self._request('/v3/kv/txn', {
            'compare': [], 'success': [{'request_range': {'key': self._key(k), 'serializable': False}}
                                       for k in keys], 'failure': []}, read_only=True)
        try:
            rows = response['responses']
            check(isinstance(rows, list) and len(rows) == len(keys), 'invalid_etcd_response', 503)
            return {key: self._range(row['response_range']) for key, row in zip(keys, rows)}
        except (KeyError, TypeError):
            raise HAError('invalid_etcd_response', 503) from None

    def txn(self, comparisons, writes):
        check(len(comparisons) <= 32 and 1 <= len(writes) <= 16, 'transaction_capacity')
        compare, success = [], []
        for key, kind, expected in comparisons:
            row = {'key': self._key(key), 'result': 'EQUAL'}
            if kind == 'revision':
                check(type(expected) is int and 0 <= expected <= 2**53 - 1)
                row.update(target='MOD', mod_revision=str(expected))
            elif kind == 'value':
                raw = encode(expected)
                check(len(raw) <= MAX_VALUE, 'state_capacity')
                row.update(target='VALUE', value=b64(raw))
            else:
                raise HAError('invalid_comparison')
            compare.append(row)
        seen = set()
        for key, value, lease in writes:
            check(key not in seen, 'duplicate_transaction_key')
            seen.add(key)
            if value is DELETE:
                check(lease is None, 'invalid_lease')
                success.append({'request_delete_range': {'key': self._key(key)}})
                continue
            raw = encode(value)
            check(len(raw) <= MAX_VALUE, 'state_capacity', 503)
            put = {'key': self._key(key), 'value': b64(raw)}
            if lease is not None:
                check(key == 'leader', 'durable_record_cannot_expire')
                check(isinstance(lease, str) and re.fullmatch(r'[1-9][0-9]{0,19}', lease), 'invalid_lease')
                put['lease'] = lease
            success.append({'request_put': put})
        response = self._request('/v3/kv/txn', {'compare': compare, 'success': success, 'failure': []})
        try:
            revision = int(response['header']['revision'])
            check(0 < revision <= 2**53 - 1, 'commit_unknown', 503)
            if set(response) == {'header'} and comparisons:
                # The v3 protobuf JSON gateway omits false and the empty
                # failure branch. A committed put always has a response.
                header = response['header']
                if all(isinstance(header.get(field), str) and re.fullmatch('[1-9][0-9]{0,19}', header[field])
                       for field in ('cluster_id', 'member_id', 'revision', 'raft_term')):
                    return False, revision
            check(type(response['succeeded']) is bool, 'commit_unknown', 503)
            return response['succeeded'], revision
        except (KeyError, ValueError, TypeError):
            # The mutation may have committed despite an invalid acknowledgement.
            raise HAError('commit_unknown', 503) from None

    def lease(self, ttl=12):
        check(type(ttl) is int and 6 <= ttl <= 60, 'invalid_lease')
        response = self._request('/v3/lease/grant', {'TTL': ttl})
        identifier = str(response.get('ID', ''))
        check(re.fullmatch(r'[1-9][0-9]{0,19}', identifier), 'invalid_lease', 503)
        return identifier

    def keepalive(self, lease):
        check(isinstance(lease, str) and re.fullmatch(r'[1-9][0-9]{0,19}', lease), 'invalid_lease')
        response = self._request('/v3/lease/keepalive', {'ID': lease}).get('result', {})
        try:
            check(str(response['ID']) == lease and int(response['TTL']) > 0, 'authority_expired', 503)
        except (KeyError, ValueError, TypeError):
            raise HAError('authority_expired', 503) from None

    def revoke_lease(self, lease):
        check(isinstance(lease, str) and re.fullmatch(r'[1-9][0-9]{0,19}', lease), 'invalid_lease')
        self._request('/v3/lease/revoke', {'ID': lease})
