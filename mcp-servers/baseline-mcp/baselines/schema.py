"""Bounded value types shared by the offline MCP and named Border.

No expression language, path supplied by an agent, dynamic import or credential
support. Exceptions carry fixed reason codes suitable for ordinary telemetry.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import unicodedata


class Error(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(ok, code='invalid_input'):
    if not ok:
        raise Error(code)


def fields(obj, required, optional=''):
    require(isinstance(obj, dict) and set(required.split()) <= set(obj) <= set((required+' '+optional).split()),
            'invalid_fields')
    return obj


def sequence(items, maximum=128, minimum=0):
    require(isinstance(items, list) and minimum <= len(items) <= maximum, 'invalid_list')
    return items


def integer(value, lo=0, hi=2**53-1):
    require(type(value) is int and lo <= value <= hi, 'invalid_integer')
    return value


def ident(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.:_-]{0,79}', value),
            'invalid_identifier')
    return value


def resource_id(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.:_-]{0,79}(?:/device-[1-9][0-9]{0,15})?', value),
            'invalid_resource')
    return value


def digest(value):
    require(isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value), 'invalid_digest')
    return value


def encode(value):
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    except (TypeError, ValueError, RecursionError):
        raise Error('invalid_encoding') from None


def fingerprint(value):
    return hashlib.sha256(encode(value)).hexdigest()


def _pairs(items):
    result = dict(items)
    require(len(result) == len(items), 'duplicate_key')
    return result


def _invalid(_):
    raise Error('invalid_number')


def decode(data, limit=524288):
    require(isinstance(data, bytes) and 0 < len(data) <= limit, 'input_limit')
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=_pairs, parse_float=_invalid, parse_constant=_invalid)
    except Error:
        raise
    except (ValueError, RecursionError):
        raise Error('invalid_document') from None


# Keep imported bytes outside persisted definitions. Allow literal substitutions
# only in the dedicated renderer. Avoid accidentally echoing credentials in gaps.
_PRIVATE = re.compile(
    r'password|passphrase|passwd|secret|credential|private[ ._-]*key|api[ ._-]*key|'
    r'key[ ._-]*(?:ring|string|chain)|pre[ ._-]*shared|access[ ._-]*token|auth[ ._-]*token|'
    r'(^|[^a-z0-9])(?:token|key|psk|community|bearer|authorization|ssh-rsa|ssh-ed25519|'
    r'certificate|cookie|username|enable secret)(?:$|[^a-z0-9])|'
    r'-----BEGIN |://|[$`;|\\<>]|\{\{|\}\}|[a-z0-9+/]{48,}={0,2}|'
    r'AKIA[A-Z0-9]{16}|(?:gh[pousr]|github_pat|sk)[_-][a-z0-9_-]{16,}', re.I)


# Normalize only for inspection. Never change the user's original label or fact.
# Markers are defense in depth, not a general detector for arbitrary secrets.
_COMPACT_PRIVATE = re.compile(
    r'password|passphrase|passwd|secret|authpass|authpriv|communitystring|presharedkey|'
    r'privatekey|apikey|sshkey|rsakey|keypair|refreshtoken|authtoken|accesstoken|'
    r'tacacskey|radiuskey|authkey|recoverycode|passcode|pkcs(?:8|12)|clientassertion',re.I)
_PRIVATE_FORMAT = re.compile(
    r'(?<![a-z0-9])(?:0x)?[0-9a-f]{32,}(?![a-z0-9])|'
    r'(?:eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*)|'
    r'(?:xox[baprs]|sk-proj|glpat)-[a-z0-9_-]{8,}',re.I)


def text(value, limit=256):
    require(isinstance(value, str) and 0 < len(value) <= limit and value == value.strip() and
            value.isprintable(), 'unsafe_text')
    normalized=unicodedata.normalize('NFKC',value)
    require(not _PRIVATE.search(normalized) and not _PRIVATE_FORMAT.search(normalized)
            and not _COMPACT_PRIVATE.search(re.sub(r'[^a-zA-Z0-9]','',normalized)), 'unsafe_text')
    return value


def capture_id(value):
    # A managed MCP invocation ID is a UUID in hex form. This exception only
    # applies to its dedicated field, never to observed or proposed values.
    return value if re.fullmatch('[a-f0-9]{32}',ident(value)) else text(value)


def safe(value, depth=0):
    """Validate reusable material recursively, including unrecognized keys."""
    require(depth <= 12, 'input_depth')
    if isinstance(value, str):
        text(value, 512)
    elif isinstance(value, dict):
        require(len(value) <= 128, 'input_limit')
        for k, v in value.items():
            text(k, 80)
            safe(v, depth+1)
    elif isinstance(value, list):
        for v in sequence(value):
            safe(v, depth+1)
    elif type(value) is not bool:
        integer(value, -(2**53)+1)
    if depth == 0:
        require(len(encode(value)) <= 65536, 'input_limit')
    return value


def literal(v):
    require(type(v) in (str, int, bool), 'invalid_scalar')
    return safe(v)


def fact_value(v):
    if isinstance(v, list):
        return [literal(i) for i in sequence(v, 64)]
    return literal(v)


TYPES = ('integer', 'asn', 'boolean', 'text', 'label', 'ipv4', 'prefixes', 'enum')


def typed(value, spec):
    """A typed parameter is never evaluated or implicitly cast from a string."""
    require(isinstance(spec, dict) and spec.get('type') in TYPES, 'unsupported_type')
    kind = spec['type']
    if kind in ('integer', 'asn'):
        value = integer(value, 1 if kind == 'asn' else 0, 4294967295)
        require(spec.get('min', 0) <= value <= spec.get('max', 4294967295), 'out_of_range')
    elif kind == 'boolean':
        require(type(value) is bool, 'invalid_boolean')
    elif kind == 'enum':
        require(any(encode(v) == encode(literal(value)) for v in sequence(spec.get('choices'), 64, 1)), 'invalid_choice')
    elif kind == 'text':
        text(value, 128)
    elif kind == 'label':
        ident(text(value))
    else:
        try:
            if kind == 'ipv4':
                value = str(ipaddress.IPv4Address(text(value, 15)))
            else:
                value = sorted({str(ipaddress.ip_network(text(v, 50))) for v in sequence(value, 32, 1)})
        except ValueError:
            raise Error('invalid_address') from None
    return value
