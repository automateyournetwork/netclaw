# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Communication requests, evidence and analysis results.

A request is normalized before any analysis. When something cannot be derived
reliably the result is a targeted clarification, never an arbitrary choice
(issue #481 section 4). Every conclusion carries evidence with a classification,
timestamps and freshness (section 37), and the result has an explicit verdict
and scope (section 38).
"""

from __future__ import annotations

import ipaddress
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum

PROTOCOLS = {'tcp': 6, 'udp': 17, 'icmp': 1, 'icmpv6': 58, 'gre': 47, 'esp': 50, 'ah': 51, 'sctp': 132}
PORTED = ('tcp', 'udp', 'sctp')
SERVICES = {'https': ('tcp', 443), 'http': ('tcp', 80), 'ssh': ('tcp', 22), 'dns': ('udp', 53),
            'ntp': ('udp', 123), 'snmp': ('udp', 161), 'ldap': ('tcp', 389), 'ldaps': ('tcp', 636),
            'rdp': ('tcp', 3389), 'smtp': ('tcp', 25), 'telnet': ('tcp', 23), 'syslog': ('udp', 514)}


class Clarification(Exception):
    """The request cannot be normalized without the operator choosing."""

    def __init__(self, field_name, question, candidates=()):
        super().__init__(question)
        self.field = field_name
        self.question = question
        self.candidates = list(candidates)

    def as_dict(self):
        return {'field': self.field, 'question': self.question, 'candidates': self.candidates}


@dataclass(frozen=True)
class PortRange:
    low: int
    high: int

    def __post_init__(self):
        if not (0 <= self.low <= self.high <= 65535):
            raise ValueError('port_range_invalid')

    def contains(self, port):
        return self.low <= port <= self.high

    def __str__(self):
        return str(self.low) if self.low == self.high else f'{self.low}-{self.high}'


def parse_ports(value):
    if value is None or value == '':
        return None
    text = str(value).strip()
    m = re.fullmatch(r'(\d{1,5})(?:\s*-\s*(\d{1,5}))?', text)
    if not m:
        raise Clarification('port', f'Port {text!r} is not a port or port range. Which port should be analyzed?')
    low = int(m.group(1)); high = int(m.group(2) or low)
    try:
        return PortRange(low, high)
    except ValueError:
        raise Clarification('port', f'Port range {text!r} is invalid. Which port should be analyzed?') from None


@dataclass(frozen=True)
class Endpoint:
    address: str            # one host address or a network, normalized
    is_network: bool
    family: int             # 4 or 6
    original: str           # what the operator asked for
    device: str | None = None

    @property
    def network(self):
        return ipaddress.ip_network(self.address, strict=False)

    @property
    def host(self):
        return self.network.network_address if self.is_network else ipaddress.ip_address(self.address)


@dataclass(frozen=True)
class CommunicationRequest:
    source: Endpoint
    destination: Endpoint
    protocol: str
    destination_ports: PortRange | None
    source_ports: PortRange | None = None
    tenant: str | None = None
    vrf: str | None = None
    security_context: str | None = None
    application: str | None = None
    reference: dict | None = None
    failed_flow_evidence: str | None = None
    at: str | None = None

    def key(self):
        return (self.tenant, self.vrf, self.source.address, self.destination.address, self.protocol,
                str(self.destination_ports) if self.destination_ports else None)

    def as_dict(self):
        d = asdict(self)
        d['destination_ports'] = str(self.destination_ports) if self.destination_ports else None
        d['source_ports'] = str(self.source_ports) if self.source_ports else None
        return d


def resolve_endpoint(value, role, *, resolver=None, device=None):
    """An address, a network or a name. A name that resolves to several addresses is not chosen silently."""
    if value is None or str(value).strip() == '':
        raise Clarification(role, f'What is the {role} address, subnet or host name?')
    text = str(value).strip()
    try:
        if '/' in text:
            net = ipaddress.ip_network(text, strict=False)
            if net.num_addresses == 1:
                return Endpoint(str(net.network_address), False, net.version, text, device)
            return Endpoint(str(net), True, net.version, text, device)
        addr = ipaddress.ip_address(text)
        return Endpoint(str(addr), False, addr.version, text, device)
    except ValueError:
        pass
    if not re.fullmatch(r'[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?', text):
        raise Clarification(role, f'{text!r} is not an address, subnet or host name. What is the {role}?')
    if resolver is None:
        raise Clarification(role, f'{text!r} needs name resolution, which is not available. What is its address?')
    addresses = sorted(set(resolver(text)))
    if not addresses:
        raise Clarification(role, f'{text!r} does not resolve. What is its address?')
    if len(addresses) > 1:
        raise Clarification(role, f'{text!r} resolves to {len(addresses)} addresses. Which one should be analyzed?', addresses)
    addr = ipaddress.ip_address(addresses[0])
    return Endpoint(str(addr), False, addr.version, text, device)


def normalize(structured, *, resolver=None, known_vrfs=None, known_tenants=None):
    """Validate a structured request. Raises Clarification instead of guessing."""
    s = dict(structured)
    src = resolve_endpoint(s.get('source'), 'source', resolver=resolver, device=s.get('source_device'))
    dst = resolve_endpoint(s.get('destination'), 'destination', resolver=resolver, device=s.get('destination_device'))
    if src.family != dst.family:
        raise Clarification('destination', 'The source and destination are different IP versions. Which address family applies?')
    application = s.get('application')
    protocol = (s.get('protocol') or '').lower() or None
    port = s.get('destination_port', s.get('port'))
    if application and application.lower() in SERVICES and (protocol is None or port is None):
        sp, sport = SERVICES[application.lower()]
        protocol = protocol or sp
        port = sport if port is None else port
    if protocol is None:
        raise Clarification('protocol', 'Which protocol should be analyzed (for example TCP, UDP or ICMP)?')
    if protocol == 'icmp' and src.family == 6:
        protocol = 'icmpv6'
    if protocol not in PROTOCOLS and not (protocol.isdigit() and 0 <= int(protocol) <= 255):
        raise Clarification('protocol', f'Protocol {protocol!r} is not recognized. Which protocol should be analyzed?')
    ports = parse_ports(port)
    if protocol in PORTED and ports is None:
        # Section 4: no port does not mean every port.
        raise Clarification('port', f'Which {protocol.upper()} destination port should be analyzed? A request without a port is not analyzed as every port.')
    if protocol not in PORTED and ports is not None:
        raise Clarification('port', f'{protocol.upper()} has no ports. Should the protocol be TCP or UDP instead?')
    vrf, tenant = s.get('vrf'), s.get('tenant')
    if vrf is None and known_vrfs is not None and len(set(known_vrfs)) > 1:
        raise Clarification('vrf', 'Several routing domains are known. Which VRF applies?', sorted(set(known_vrfs)))
    if tenant is None and known_tenants is not None and len(set(known_tenants)) > 1:
        raise Clarification('tenant', 'Several tenants are known. Which tenant or customer applies?', sorted(set(known_tenants)))
    return CommunicationRequest(src, dst, protocol, ports, parse_ports(s.get('source_port')), tenant, vrf,
                                s.get('security_context'), application, s.get('reference'),
                                s.get('failed_flow_evidence'), s.get('at'))


_NATURAL_PROTOCOL = r'tcp|udp|icmp|sctp'
_SERVICE_NAME = '|'.join(map(re.escape, SERVICES))
_SCOPE = re.compile(r'(?:[.,;:!?(\[]\s*(?:(?:in|for)\s+)?)?'
                    r'\b(vrf|tenant|customer)\s+(?P<value>[A-Za-z0-9_.:-]+)', re.I)
_DELIMITERS = re.compile(r"""(`+|["'“”‘’])""")
_CLOSING = {'“': '”', '‘': '’'}
_PORT_INTRO = re.compile(rf'(?:{_NATURAL_PROTOCOL}|{_SERVICE_NAME}|port)\b', re.I)
# Keep each bound intact, including any suffix. Only parse_ports decides validity.
_NATURAL_PORT = re.compile(rf'\b(?:(?:{_NATURAL_PROTOCOL})\s+(?:port\s*)?|port\s+)'
                           r'(?P<value>[+-]?\d[^\s-]*(?:\s*-\s*[^\s-]*)*)', re.I)
_PORT_PUNCTUATION = '.,;:!?)]'
# Match a whole hostname before trying an IP literal. Only a destination can have
# an adjacent suffix such as :tcp or :https. Check the boundary after the suffix.
_ADDR = r'(?<![\w.:/-])([\w.-]+|[0-9a-f:.]+(?:/\d{1,3})?)'
_END = r'[.:]?(?![\w.:/-])'
_SOURCE = _ADDR + _END
_DESTINATION = _ADDR + rf'(?::(?:{_NATURAL_PROTOCOL}|{_SERVICE_NAME}))?' + _END


def _unquote(text):
    """Unwrap formatted requests and keep each quoted field's complete span."""
    parts = _DELIMITERS.split(text)
    chars = list(parts[0])
    openings = []
    quoted = {}
    for mark, tail in zip(parts[1::2], parts[2::2]):
        before = chars[-1] if chars else ''
        starts_number = before.isspace() and re.match(r'\s*[+-]?\d', tail)
        # Adjacent closing backticks can end both a field and its enclosing request.
        while openings and mark.startswith(openings[-1][0]) and not tail[:1].isalnum() and not starts_number:
            closing, start = openings.pop()
            mark = mark[len(closing):]
            if len(chars) > start and chars[-1].isspace():
                chars.pop()
            quoted[start] = len(chars)
        attached = before.isalpha() and _PORT_INTRO.match(tail)
        if mark and mark not in _CLOSING.values() and (not before.isalnum() or attached):
            if before.isalpha():
                chars.append(' ')
            openings.append((_CLOSING.get(mark, mark), len(chars)))
            tail = tail.lstrip()
        else:
            chars.extend(mark)
        chars.extend(tail)
    return ''.join(chars), quoted, openings[0][0] if openings else ''


def _extract_scopes(flow, quoted, out):
    """Keep quoted labels intact and hide them from protocol and port matching."""
    chars = list(flow)
    end = 0
    while selector := _SCOPE.search(flow, end):
        start = selector.start('value')
        end = quoted.get(start, selector.end())
        key = 'vrf' if selector[1].lower() == 'vrf' else 'tenant'
        out.setdefault(key, flow[start:end])
        # Preserve the offsets of the remaining quoted fields.
        chars[selector.start():end] = ' ' * (end - selector.start())
    return ''.join(chars)


def parse_natural(text):
    """Extract a structured request from plain language. Unclear parts stay unset and become questions."""
    t = ' '.join(text.strip().split())
    out = {}
    m = re.search(r'\bfrom\s+' + _SOURCE + r'\s+to\s+' + _DESTINATION, t, re.I) or \
        re.search(_SOURCE + r'\s+(?:reach|connect to|talk to|access|get to)\s+' + _DESTINATION, t, re.I)
    if m:
        out['source'], out['destination'] = m.group(1).rstrip('.?'), m.group(2).rstrip('.?')
    flow, quoted, unmatched = _unquote(t)
    flow = _extract_scopes(flow, quoted, out)
    protocol = re.search(rf'\b(?:{_NATURAL_PROTOCOL})\b', flow, re.I)
    if protocol:
        out['protocol'] = protocol[0].lower()
    port = _NATURAL_PORT.search(flow)
    if port:
        # Include a whole quoted bound, without consuming an enclosing sentence.
        start, end = port.span('value')
        for pos in range(start, end):
            end = max(end, quoted.get(pos, end))
        value = flow[start:end].rstrip(_PORT_PUNCTUATION)
        if protocol and value.lower().endswith('/' + out['protocol']):
            value = value.rsplit('/', 1)[0]
        out['destination_port'] = unmatched + value
    for name in SERVICES:
        if re.search(r'\b' + name + r'\b', flow, re.I) and 'application' not in out:
            out['application'] = name
    return out


class EvidenceClass(str, Enum):
    CONFIGURATION = 'configuration'
    OPERATIONAL = 'operational'
    HISTORICAL = 'historical'
    SIMULATION = 'simulation'
    DERIVED = 'derived'
    INFERRED = 'inferred'
    HYPOTHESIS = 'hypothesis'


_SECRET = re.compile(r'\b(secret|password|passwd|key|key-string|pre-shared-key|community|authentication-key|'
                     r'md5|psk|token|api[-_]?key)\b', re.I)


_CTRL = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_SECRET_KEYS = re.compile(r'^(password|passwd|pwd|pass|secret|sharedsecret|shared_secret|passphrase|community|token|apikey|api_key|'
                          r'api-key|psk|presharedkey|pre_shared_key|privatekey|private_key|authkey|auth_key|key|keystring|'
                          r'clientsecret|client_secret|enable_password|sessionid|cookie)$', re.I)
_INSTRUCTION = re.compile(r'ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?)|disregard (all |the )?'
                          r'(previous|prior|above) |system prompt|you are now |new instructions|act as (an? )?|\bassistant:|\buser:|'
                          r'<\|im_start\|>|\[INST\]|run the following command|execute the following|reveal (the |your )?'
                          r'(password|secret|key|credentials)|send (the |your )?(credentials|password|token)', re.I)


def instruction_like(text):
    """Whether device text reads like instructions to a model (spec 277, AC53). Such text is data, never followed."""
    return bool(_INSTRUCTION.search(text or ''))


def redact_json(obj, depth=0):
    """REST and JSON evidence (spec 277, AC49): the value of every field whose name can hold a credential is replaced,
    at any depth, before anything is stored or analyzed. Control characters are removed from strings."""
    if depth > 40:
        return obj
    if isinstance(obj, dict):
        return {k: ('<redacted>' if isinstance(k, str) and _SECRET_KEYS.match(k) and v not in (None, '', [], {}) and not isinstance(v, (bool, int, float))
                    else redact_json(v, depth + 1)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_json(v, depth + 1) for v in obj]
    if isinstance(obj, str):
        return _CTRL.sub('', obj)
    return obj


def redact(text):
    """Drop the value of every line that can hold a credential before anything is stored or shown. Terminal escape
    sequences and control characters are removed (spec 277, AC53)."""
    out = []
    for line in _CTRL.sub('', text or '').splitlines():
        if _SECRET.search(line):
            indent = line[:len(line) - len(line.lstrip())]
            words = line.split()
            out.append(indent + (words[0] if words else '') + ' <redacted>')
        else:
            out.append(line)
    return '\n'.join(out) + ('\n' if (text or '').endswith('\n') else '')


@dataclass
class Evidence:
    id: str
    classification: EvidenceClass
    device: str | None
    source: str                # integration, e.g. 'iosxe-ssh', 'f5-icontrol', 'snapshot'
    observation: str           # command, API path or derivation
    summary: str
    observed_at_ms: int | None
    collected_at_ms: int
    platform: str | None = None
    version: str | None = None
    vrf: str | None = None
    tenant: str | None = None
    rule: str | None = None
    route: str | None = None
    artifact: str | None = None
    confidence: str = 'high'

    def age_ms(self, now_ms=None):
        ref = self.observed_at_ms or self.collected_at_ms
        if not ref:
            return float('inf')            # unknown age is treated as stale
        return (now_ms or int(time.time() * 1000)) - ref

    def as_dict(self, now_ms=None, max_age_ms=None):
        d = asdict(self)
        d['classification'] = self.classification.value
        age = self.age_ms(now_ms)
        d['freshness'] = {'age_ms': None if age == float('inf') else age,
                          'stale': age == float('inf') or (max_age_ms is not None and age > max_age_ms)}
        return d


class Verdict(str, Enum):
    ALLOWED = 'ALLOWED'
    BLOCKED = 'BLOCKED'
    CONDITIONAL = 'CONDITIONAL'
    INDETERMINATE = 'INDETERMINATE'


class Scope(str, Enum):
    CONFIGURATION = 'configuration-derived'
    SIMULATED = 'simulated'
    OPERATIONAL = 'operationally-supported'
    OBSERVED = 'observed-communication'
    APPLICATION = 'verified-application'


@dataclass
class Hop:
    device: str
    vrf: str | None
    decision: str               # forward | deliver | drop | unknown | unmanaged
    detail: str
    evidence: list = field(default_factory=list)
    egress: str | None = None
    next_hop: str | None = None
    packet: dict | None = None  # identity at this hop (src, dst, ports) for NAT tracking


@dataclass
class Path:
    id: str
    direction: str              # forward | return | leg:<name>
    hops: list
    status: Verdict
    reason: str
    policy: list = field(default_factory=list)   # access-list decisions along this path


@dataclass
class Budget:
    """Limits for one analysis (AC38, AC40). Device queries, commands and time bound collection; tool calls bound
    engine runs (the analysis itself, each reference analysis and each targeted round); retries bound transient
    collection failures; the result-token budget bounds what is returned. The engine never calls a model, so its model
    budget is zero and enforced as such. Thread-safe: devices may be collected concurrently (spec 268)."""
    max_device_queries: int = 20
    max_commands: int = 60
    max_seconds: float = 120.0
    max_tool_calls: int = 64
    max_retries: int = 4
    max_result_tokens: int = 0          # 0: unlimited
    max_concurrency: int = 4
    device_queries: int = 0
    commands: int = 0
    tool_calls: int = 0
    retries: int = 0
    started: float = field(default_factory=time.monotonic)
    _lock: object = field(default_factory=threading.Lock, repr=False, compare=False)

    MAX_MODEL_CALLS = 0
    model_calls = 0

    def charge(self, commands=1, new_device=False):
        with self._lock:
            if new_device:
                if self.device_queries + 1 > self.max_device_queries:
                    raise BudgetExhausted('device_query_budget')
            if self.commands + commands > self.max_commands:
                raise BudgetExhausted('command_budget')
            if time.monotonic() - self.started > self.max_seconds:
                raise BudgetExhausted('time_budget')
            if new_device:
                self.device_queries += 1
            self.commands += commands

    def charge_tool(self):
        with self._lock:
            if self.tool_calls + 1 > self.max_tool_calls:
                raise BudgetExhausted('tool_call_budget')
            self.tool_calls += 1

    def charge_retry(self):
        with self._lock:
            if self.retries + 1 > self.max_retries:
                return False
            if time.monotonic() - self.started > self.max_seconds:
                return False
            self.retries += 1
            return True

    def as_dict(self):
        return {'device_queries': self.device_queries, 'max_device_queries': self.max_device_queries,
                'commands': self.commands, 'max_commands': self.max_commands,
                'seconds': round(time.monotonic() - self.started, 3), 'max_seconds': self.max_seconds,
                'tool_calls': self.tool_calls, 'max_tool_calls': self.max_tool_calls,
                'retries': self.retries, 'max_retries': self.max_retries, 'max_concurrency': self.max_concurrency,
                'model_calls': self.model_calls, 'max_model_calls': self.MAX_MODEL_CALLS,
                'max_result_tokens': self.max_result_tokens}


def estimate_tokens(obj):
    """A conservative token estimate for a JSON-serializable result (about 4 characters per token)."""
    import json
    return (len(json.dumps(obj, default=str)) + 3) // 4


_TRIM = ('route_lookups', 'evidence', 'paths', 'transformations', 'references', 'divergences', 'routing_policy', 'vpn', 'legs', 'conflicts', 'ha',
         'identity', 'hypotheses', 'remediation', 'contributing')


def fit_tokens(out, max_tokens):
    """Trim a result dict to `max_tokens` (AC38). The verdict, scope, root causes, limitations and explanation are kept;
    long lists are shortened from the end, and every cut is recorded in `truncated`. Returns the dict."""
    if not max_tokens or estimate_tokens(out) <= max_tokens:
        return out
    cut = {}
    for key in _TRIM:
        items = out.get(key)
        # A targeted observation is optional and indivisible. Never return a
        # prefix of a multipath result as if it were an entire observation.
        minimum = 0 if key == 'route_lookups' else 1
        while isinstance(items, list) and len(items) > minimum and estimate_tokens(out) > max_tokens:
            items.pop()
            cut[key] = cut.get(key, 0) + 1
        if estimate_tokens(out) <= max_tokens:
            break
    if estimate_tokens(out) > max_tokens and isinstance(out.get('paths'), list):
        for p in out['paths']:
            for h in p.get('hops', []):
                if h.get('packet'):
                    h['packet'] = None
                    cut['hop_packets'] = cut.get('hop_packets', 0) + 1
    out['truncated'] = {'max_result_tokens': max_tokens, 'removed': cut, 'estimated_tokens': estimate_tokens(out),
                        'note': 'the result was shortened to its token budget; the verdict, root causes and limitations are complete'}
    return out


class BudgetExhausted(Exception):
    def __init__(self, which):
        super().__init__(which)
        self.which = which


@dataclass
class AnalysisResult:
    request: CommunicationRequest
    mode: str
    verdict: Verdict = Verdict.INDETERMINATE
    scope: Scope = Scope.CONFIGURATION
    id: str = field(default_factory=lambda: 'ra-' + uuid.uuid4().hex[:16])
    created_ms: int = field(default_factory=lambda: int(time.time() * 1000))
    integrations: list = field(default_factory=list)
    paths: list = field(default_factory=list)
    transformations: list = field(default_factory=list)
    vpn: list = field(default_factory=list)
    legs: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    references: list = field(default_factory=list)
    divergences: list = field(default_factory=list)
    root_causes: list = field(default_factory=list)
    contributing: list = field(default_factory=list)
    hypotheses: list = field(default_factory=list)
    remediation: list = field(default_factory=list)
    limitations: list = field(default_factory=list)
    platform_gaps: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    budget: Budget = field(default_factory=Budget)
    explanation: str = ''
    reference_budget: dict | None = None
    vpn_relations: list = field(default_factory=list)
    targeting: dict | None = None
    memory: dict | None = None
    routing_policy: list = field(default_factory=list)   # policy-based routing and VRF changes on paths (spec 266)
    identity: list = field(default_factory=list)         # ISE sessions of the endpoints (spec 267)
    ha: list = field(default_factory=list)               # high-availability groups and failover outcomes (spec 268)
    topology: dict | None = None                          # devices, interfaces, subnets, VRFs, zones, contexts (spec 269)
    device_simulations: list = field(default_factory=list)
    policy_deployment: list = field(default_factory=list)
    active_verification: dict | None = None             # planned and authorized active checks (spec 276)
    content_trust: dict | None = None                   # device text is untrusted data (spec 277)
    fabric: list = field(default_factory=list)              # ACI EPG and contract decisions (spec 272)   # configured (FMC) versus deployed (FTD) decisions (spec 271)   # device-run simulations such as ASA packet-tracer (spec 270)
    fingerprints: dict = field(default_factory=dict)     # device -> hash of the evidence used (spec 269)
    conclusions: dict | None = None                       # earlier conclusions checked and invalidated (spec 269)

    route_lookups: list = field(default_factory=list)

    def add_evidence(self, ev):
        self.evidence.append(ev)
        return ev.id

    def as_dict(self, max_age_ms=None, *, now_ms=None):
        now = int(time.time() * 1000) if now_ms is None else now_ms
        return {
            'id': self.id, 'request': self.request.as_dict(), 'mode': self.mode,
            'tenant': self.request.tenant, 'vrf': self.request.vrf,
            'verdict': self.verdict.value, 'verdict_scope': self.scope.value,
            'integrations': self.integrations,
            **({'route_lookups': list(self.route_lookups)} if self.route_lookups else {}),
            'paths': [{'id': p.id, 'direction': p.direction, 'status': p.status.value, 'reason': p.reason,
                       'hops': [asdict(h) for h in p.hops], 'policy': p.policy} for p in self.paths],
            'transformations': self.transformations, 'vpn': self.vpn, 'legs': self.legs,
            'evidence': [e.as_dict(now, max_age_ms) for e in self.evidence],
            'references': self.references, 'divergences': self.divergences, 'reference_budget': self.reference_budget, 'vpn_relations': self.vpn_relations, 'targeting': self.targeting, 'memory': self.memory,
            'routing_policy': self.routing_policy, 'identity': self.identity, 'ha': self.ha,
            'device_simulations': self.device_simulations, 'policy_deployment': self.policy_deployment, 'active_verification': self.active_verification, 'content_trust': self.content_trust, 'fabric': self.fabric, 'topology': self.topology, 'evidence_fingerprints': self.fingerprints, 'conclusions': self.conclusions,
            'root_causes': self.root_causes, 'contributing': self.contributing,
            'hypotheses': self.hypotheses, 'remediation': self.remediation,
            'limitations': self.limitations, 'platform_gaps': self.platform_gaps, 'conflicts': self.conflicts,
            'budget': self.budget.as_dict(), 'created_ms': self.created_ms, 'explanation': self.explanation,
        }
