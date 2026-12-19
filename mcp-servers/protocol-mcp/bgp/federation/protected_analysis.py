"""Protected contract v3: one approved multi-step read-only analysis (spec 249, issue #472 AC2, AC8, AC15, AC21, AC22).

v1 and v2 approve one exact tool call and two inference calls. v3 approves an ANALYSIS: a task, the
read-only tools and resources the agent may use, and a budget. The model chooses each call's
arguments; every call is still checked, on the server side and before it runs, against:

- the signed analysis (tool, resource, the tool's own argument policy);
- the grant it was issued under (live, not revoked, not expired, tools and resources in scope);
- the budget (model calls, tokens, tool calls, devices, output, wall time), which latches on breach;
- the step ledger: an uncertain step stops the analysis and is never replayed.

Everything here is opt-in: a Border issues v3 only when its operator enables it, and v1/v2 behave as
before. Domain-separated schema ids mean a v3 signature can never be read as v1/v2, or the reverse.
Standard library only.
"""
import hashlib
import json
import os
import re
import sqlite3
import stat
import threading
from pathlib import Path

from .enterprise_budget import BudgetExceeded, KEYS as BUDGET_KEYS
from .enterprise_contract_v3 import V3_LIMITS, ContractV3Error, to_budget_limits, validate_limits_v3, within_grant
from .enterprise_shared import SharedError

APPROVAL_V3 = 'netclaw.execution.approval.v3'
RESULT_V3 = 'netclaw.execution.result.v3'
ACK_V3 = 'netclaw.execution.ack.v3'
V3_SCHEMAS = (APPROVAL_V3, RESULT_V3, ACK_V3)
REVIEW_FIELDS = ('principal', 'border', 'member', 'model_profile', 'analysis', 'limits', 'grant', 'change_request_ref')
MAX_TASK = 2000
MAX_STEPS = 64
CALCULATOR = 'calculator'
# Structural caps of the wire format. The operator ceilings (config/enterprise-budgets.json) and the
# grant are checked by the Border on top of these, and are never wider.
CAPS = {'max_inference_calls': MAX_STEPS + 1, 'max_tool_calls': MAX_STEPS, 'max_input_tokens': 4_000_000,
        'max_output_tokens': 1_000_000, 'max_wall_seconds': 3600, 'max_devices': 256}
_TASK_CHARS = re.compile(r'^[^\x00-\x08\x0b-\x1f\x7f]+$')


def _c():
    from . import protected_contract
    return protected_contract


# Spec 252: the user's own private memory namespace on the Border. Not network tools and never
# production changes: `memory_put` writes only the analysing user's namespace, and only when the
# owner's grant names it explicitly. Network writes stay refused (`change_request_ref` is null).
MEMORY = 'memory'
PERSONAL_TOOLS = ('memory_get', 'memory_put')
MEMORY_VALUE_MAX = 16 * 1024
_MEMORY_KEY = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')


# Spec 253: a sub-agent. `delegate_task` starts a child analysis under the same user, grant and budget.
SUBAGENT = 'subagent'
DELEGATION_TOOLS = ('delegate_task',)
BORDER_TOOLS = PERSONAL_TOOLS + DELEGATION_TOOLS
MAX_DELEGATE_ANSWER = 4000
# Spec 261 (issue #481): communication analysis over this analysis's own device reads. The tool runs in the
# member with no network access of its own; it needs device reads in the same analysis and its own resource.
REACHABILITY = 'reachability'
REACHABILITY_TOOLS = ('reachability_analyze',)
REACHABILITY_PROTOCOLS = ('icmp', 'tcp', 'udp')
SKILL_NAME = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}$')     # spec 254: a workspace skill's directory name


def analysis_tools():
    return frozenset(_c().READ_ONLY_TOOLS) | frozenset(BORDER_TOOLS) | frozenset(REACHABILITY_TOOLS)


def validate_reachability_call(arguments):
    """`reachability_analyze(source, destination, protocol, port)`: two IP addresses of one family, a protocol, and a
    port for TCP and UDP (0 for ICMP)."""
    import ipaddress
    c = _c()
    c.require(isinstance(arguments, dict) and set(arguments) == {'source', 'destination', 'protocol', 'port'}, 'invalid_reachability_request')
    try:
        src, dst = (ipaddress.ip_address(arguments[k]) for k in ('source', 'destination'))
    except (TypeError, ValueError):
        raise c.ProtectedError('invalid_reachability_request') from None
    c.require(isinstance(arguments['source'], str) and isinstance(arguments['destination'], str) and src.version == dst.version
              and src != dst, 'invalid_reachability_request')
    c.require(arguments['protocol'] in REACHABILITY_PROTOCOLS, 'invalid_reachability_request')
    port = arguments['port']
    c.require(type(port) is int and (port == 0 if arguments['protocol'] == 'icmp' else 1 <= port <= 65535), 'invalid_reachability_request')


def network_tools(tools):
    """The member-provided tools of an analysis (personal and delegation tools are the Border's)."""
    return [t for t in tools if t not in BORDER_TOOLS]


def network_resources(resources):
    return [r for r in resources if r not in (MEMORY, SUBAGENT)]


def device_resources(resources):
    """The devices of an analysis (not the calculator, NetBox objects, or the reachability engine)."""
    return [r for r in network_resources(resources) if r not in (CALCULATOR, REACHABILITY) and not r.startswith('netbox:')]


def child_tools(parent_tools, resources):
    """A sub-agent's tools: the parent's, never delegate_task, and (spec 261) the reachability engine only
    when the delegated resources include it."""
    return [t for t in parent_tools if t not in DELEGATION_TOOLS
            and (t not in REACHABILITY_TOOLS or REACHABILITY in resources)]


def validate_delegate_call(arguments):
    """`delegate_task(task, resources, max_tool_calls)`: the sub-agent's own task, the network resources it
    may touch and its share of the tool calls. Everything else is the parent's."""
    c = _c()
    c.require(isinstance(arguments, dict) and set(arguments) == {'task', 'resources', 'max_tool_calls'}, 'unsupported_tool_policy')
    task = arguments['task']
    c.require(isinstance(task, str) and 1 <= len(task) <= MAX_TASK and task.strip() == task
              and _TASK_CHARS.match(task) is not None, 'invalid_task')
    resources = arguments['resources']
    c.require(isinstance(resources, list) and 1 <= len(resources) <= CAPS['max_devices']
              and all(isinstance(r, str) for r in resources) and resources == sorted(set(resources))
              and not set(resources) & {MEMORY, SUBAGENT}, 'invalid_resources')
    for item in resources:
        c.ident(item)
    c.require(type(arguments['max_tool_calls']) is int and 1 <= arguments['max_tool_calls'] <= MAX_STEPS, 'tool_limit_refused')


def validate_memory_call(tool, arguments):
    c = _c()
    c.require(isinstance(arguments, dict) and set(arguments) == ({'key'} if tool == 'memory_get' else {'key', 'value'}),
              'unsupported_tool_policy')
    c.require(isinstance(arguments['key'], str) and _MEMORY_KEY.match(arguments['key']) is not None, 'invalid_memory_key')
    if tool == 'memory_put':
        value = arguments['value']
        c.require(isinstance(value, str) and 0 < len(value.encode()) <= MEMORY_VALUE_MAX
                  and not any(ord(ch) < 32 and ch not in '\n\t' for ch in value), 'invalid_memory_value')


def resource_of(tool, arguments):
    """The resource a read touches. Grants and analyses scope resources by these names."""
    if tool in PERSONAL_TOOLS:
        return MEMORY
    if tool in DELEGATION_TOOLS:
        return SUBAGENT
    if tool == 'pyats_run_show_command':
        return arguments['device_name']
    if tool == 'netbox_get_object_by_id':
        return 'netbox:%s:%d' % (arguments['object_type'], arguments['object_id'])
    if tool in ('subnet_calculator', 'subnet_calculator_v6'):
        return CALCULATOR
    if tool in REACHABILITY_TOOLS:
        return REACHABILITY
    raise _c().ProtectedError('unsupported_tool')


# Spec 251: the fixed read-only show commands a v3 analysis may run on an IOS/IOS-XE device. Exact
# strings with no arguments, and nothing that prints configuration, keys or secrets (no running- or
# startup-config, no `show tech`, no `| include`). v1/v2 and the named-device path stay `show version`.
V3_SHOW_COMMANDS = ('show access-lists', 'show cdp neighbors', 'show interfaces', 'show inventory', 'show ip arp',
                    'show ip interface brief', 'show ip protocols', 'show ip route', 'show version')
PYATS_TIMEOUT_MAX = 120    # the pinned adapter's own bound
SUMMARY_TOOLS = ('subnet_calculator', 'subnet_calculator_v6')


def validate_device_read(arguments):
    """v3 policy for `pyats_run_show_command`: one device, one command from V3_SHOW_COMMANDS, one attempt."""
    c = _c()
    c.require(isinstance(arguments, dict) and set(arguments) == {'device_name', 'command', 'timeout', 'retries'},
              'unsupported_tool_policy')
    c.require(isinstance(arguments['device_name'], str) and 0 < len(arguments['device_name']) <= 200
              and not any(ord(ch) < 32 for ch in arguments['device_name']), 'unsupported_tool_policy')
    c.require(arguments['command'] in V3_SHOW_COMMANDS, 'command_not_allowed')
    c.require(type(arguments['retries']) is int and arguments['retries'] == 1, 'unsupported_tool_policy')
    c.require(type(arguments['timeout']) is int and 1 <= arguments['timeout'] <= PYATS_TIMEOUT_MAX, 'unsupported_tool_policy')


def validate_step_arguments(tool, arguments, *, summary=False):
    """The tool's own fixed argument policy: v1's for the calculator and NetBox, the v3 show-command
    policy for a device read. `summary` applies to the calculator tools only."""
    c = _c()
    c.require(isinstance(arguments, dict) and len(c.encode(arguments)) <= c.MAX_ARGUMENTS, 'arguments_too_large')
    if tool == 'pyats_run_show_command':
        validate_device_read(arguments)
    elif tool in PERSONAL_TOOLS:
        validate_memory_call(tool, arguments)
    elif tool in DELEGATION_TOOLS:
        validate_delegate_call(arguments)
    elif tool in REACHABILITY_TOOLS:
        validate_reachability_call(arguments)
    else:
        c.validate_tool_arguments(tool, arguments, summary=summary and tool in SUMMARY_TOOLS)
    return resource_of(tool, arguments)


def _sorted_unique(values, check, minimum, maximum, code):
    c = _c()
    c.require(isinstance(values, list) and minimum <= len(values) <= maximum and values == sorted(set(values)), code)
    for value in values:
        check(value)


def validate_analysis(value):
    c = _c()
    c.exact(value, 'task tools resources tool_schema_sha256 endpoint_sha256 inventory_revision')
    task = value['task']
    c.require(isinstance(task, str) and 1 <= len(task) <= MAX_TASK and task.strip() == task
              and _TASK_CHARS.match(task) is not None, 'invalid_task')
    def tool(name):
        c.require(isinstance(name, str) and name in analysis_tools(), 'unsupported_tool')
    _sorted_unique(value['tools'], tool, 1, 6, 'invalid_tools')
    _sorted_unique(value['resources'], c.ident, 1, CAPS['max_devices'], 'invalid_resources')
    c.require(network_tools(value['tools']) != [], 'invalid_tools')       # memory alone is not an analysis
    c.require((MEMORY in value['resources']) == any(t in PERSONAL_TOOLS for t in value['tools']), 'invalid_resources')
    c.require((SUBAGENT in value['resources']) == any(t in DELEGATION_TOOLS for t in value['tools']), 'invalid_resources')
    c.require((REACHABILITY in value['resources']) == any(t in REACHABILITY_TOOLS for t in value['tools']), 'invalid_resources')
    c.require(not any(t in REACHABILITY_TOOLS for t in value['tools']) or 'pyats_run_show_command' in value['tools'], 'invalid_tools')
    c.require(network_resources(value['resources']) != [], 'invalid_resources')
    c.digest_field(value['tool_schema_sha256']); c.digest_field(value['endpoint_sha256'])
    c.ident(value['inventory_revision'])


def validate_limits(value):
    c = _c()
    c.exact(value, ' '.join(V3_LIMITS))
    for item in value.values():
        c.require(type(item) is int and 0 < item <= 2**53 - 1, 'invalid_limits')
    c.require(2 <= value['max_inference_calls'] <= min(CAPS['max_inference_calls'], value['max_tool_calls'] + 1), 'inference_limit_refused')
    c.require(1 <= value['max_tool_calls'] <= CAPS['max_tool_calls'], 'tool_limit_refused')
    c.require(value['max_output_bytes'] <= c.MAX_OUTPUT, 'output_limit_refused')
    for key in ('max_input_tokens', 'max_output_tokens', 'max_wall_seconds', 'max_devices'):
        c.require(value[key] <= CAPS[key], 'limit_over_cap')
    c.require(value['inference_timeout_ms'] <= 600000 and value['tool_timeout_ms'] <= 300000, 'timeout_over_cap')
    c.require(value['max_wall_seconds'] * 1000 >= max(value['inference_timeout_ms'], value['tool_timeout_ms']), 'wall_shorter_than_one_step')


def validate_grant(value):
    c = _c()
    c.exact(value, 'grant_id grant_sha256')
    c.uuid_field(value['grant_id']); c.digest_field(value['grant_sha256'])


def review_from_payload(payload):
    return {key: payload[key] for key in REVIEW_FIELDS}


def validate_review(review):
    c = _c()
    c.exact(review, ' '.join(REVIEW_FIELDS))
    c.validate_principal(review['principal'])
    # Named, signed-in users only (SSO accounts are local principals with owner or operator role);
    # never the unauthenticated lab operator or a bare device key.
    c.require(review['principal']['issuer'] == 'local', 'named_principal_required')
    c.validate_binding(review['border'], 'border'); c.validate_binding(review['member'], 'member')
    c.validate_model(review['model_profile'])
    c.require(review['model_profile']['provider'] != 'ollama', 'unqualified_execution_profile')
    validate_analysis(review['analysis'])
    validate_limits(review['limits'])
    c.require(len(review['analysis']['resources']) <= review['limits']['max_devices'], 'resources_over_limit')
    validate_grant(review['grant'])
    c.require(review['change_request_ref'] is None, 'writes_not_supported')


def _validate_step(step):
    c = _c()
    c.exact(step, 'ordinal tool arguments_sha256 resource outcome evidence_sha256')
    c.require(type(step['ordinal']) is int and 1 <= step['ordinal'] <= MAX_STEPS, 'invalid_step')
    c.require(step['tool'] in analysis_tools(), 'unsupported_tool')
    c.digest_field(step['arguments_sha256']); c.ident(step['resource'])
    c.require(step['outcome'] in ('finished', 'refused', 'unknown'), 'invalid_step')
    c.require((step['evidence_sha256'] is None) == (step['outcome'] != 'finished'), 'invalid_step')
    if step['evidence_sha256'] is not None:
        c.digest_field(step['evidence_sha256'])


def validate(schema, p):
    """Entry point from protected_contract.validate_payload for the three v3 schemas."""
    c = _c()
    if schema == APPROVAL_V3:
        c.exact(p, 'approval_id operation_id nonce issued_at_ms review_sha256 ' + ' '.join(REVIEW_FIELDS))
        c.uuid_field(p['approval_id']); c.uuid_field(p['operation_id'])
        c.require(isinstance(p['nonce'], str) and re.fullmatch(r'[A-Za-z0-9_-]{43}', p['nonce']) is not None)
        c.timestamp(p['issued_at_ms'])
        validate_review(review_from_payload(p))
        c.digest_field(p['review_sha256'])
        c.require(c.sha256(review_from_payload(p)) == p['review_sha256'], 'review_digest_mismatch')
        c.require(p['issued_at_ms'] < p['limits']['expires_at_ms'], 'approval_expired')
        c.require(p['limits']['expires_at_ms'] - p['issued_at_ms'] <= p['limits']['max_wall_seconds'] * 1000, 'expiry_beyond_wall_limit')
    elif schema == RESULT_V3:
        c.exact(p, 'receipt_id operation_id approval_id approval_sha256 attempt_id principal border member model_profile '
                   'analysis_sha256 grant started_at_ms finished_at_ms outcome effect_status steps output output_sha256 '
                   'tool_evidence_sha256 usage audit_refs error_code')
        for key in ('receipt_id', 'operation_id', 'approval_id', 'attempt_id'):
            c.uuid_field(p[key])
        for key in ('approval_sha256', 'analysis_sha256', 'output_sha256', 'tool_evidence_sha256'):
            c.digest_field(p[key])
        c.validate_principal(p['principal']); c.validate_binding(p['border'], 'border'); c.validate_binding(p['member'], 'member')
        c.validate_model(p['model_profile']); validate_grant(p['grant'])
        c.timestamp(p['started_at_ms']); c.timestamp(p['finished_at_ms'])
        c.require(p['finished_at_ms'] >= p['started_at_ms'])
        c.require(p['outcome'] in ('succeeded', 'refused', 'failed') and p['effect_status'] in ('not_started', 'finished', 'partial'))
        c.require(isinstance(p['steps'], list) and len(p['steps']) <= MAX_STEPS, 'invalid_steps')
        for index, step in enumerate(p['steps'], 1):
            _validate_step(step)
            c.require(step['ordinal'] == index, 'invalid_steps')
        finished = sum(step['outcome'] == 'finished' for step in p['steps'])
        c.require(p['outcome'] != 'succeeded' or (p['effect_status'] == 'finished' and finished >= 1
                  and all(step['outcome'] == 'finished' for step in p['steps'])), 'invalid_outcome')
        c.require(p['effect_status'] != 'not_started' or finished == 0, 'invalid_outcome')
        c.require(len(c.encode(p['output'])) <= c.MAX_OUTPUT, 'output_too_large')
        c.require(c.sha256(p['output']) == p['output_sha256'], 'output_digest_mismatch')
        c.require(isinstance(p['usage'], dict) and isinstance(p['audit_refs'], dict))
        if p['error_code'] is not None:
            c.require(isinstance(p['error_code'], str) and re.fullmatch('[a-z0-9_]{1,80}', p['error_code']) is not None)
    elif schema == ACK_V3:
        c.exact(p, 'ack_id operation_id approval_id attempt_id receipt_id receipt_sha256 border member accepted_at_ms audit_ref')
        for key in ('ack_id', 'operation_id', 'approval_id', 'attempt_id', 'receipt_id'):
            c.uuid_field(p[key])
        c.digest_field(p['receipt_sha256'])
        c.validate_binding(p['border'], 'border'); c.validate_binding(p['member'], 'member')
        c.timestamp(p['accepted_at_ms']); c.ident(p['audit_ref'])
    else:
        raise c.ProtectedError('unsupported_schema')


def policy_revision(mcp_config):
    """What an analysis's inventory_revision names for an MCP binding: its tool and input schema, not
    one frozen argument selection (v1 freezes the arguments; v3 checks them per call)."""
    c = _c()
    return c.sha256({'schema': 'netclaw.analysis.policy.v1', 'kind': mcp_config['kind'], 'tool': mcp_config['tool'],
                     'input_schema_sha256': mcp_config['input_schema_sha256']})


def pyats_policy_revision(pyats_config, devices):
    """Spec 251: what an analysis's inventory_revision names for the device read: the reviewed testbed,
    its devices and the fixed command set."""
    c = _c()
    return c.sha256({'schema': 'netclaw.analysis.policy.v1', 'kind': 'pyats', 'tool': 'pyats_run_show_command',
                     'commands': list(V3_SHOW_COMMANDS), 'testbed_sha256': pyats_config['testbed_sha256'],
                     'devices': sorted(devices)})


def grant_digest(grant):
    c = _c()
    return c.sha256({'grant_id': grant.grant_id, 'agent_id': grant.agent_id, 'grantee': grant.grantee,
                     'tools': sorted(grant.tools), 'resources': sorted(grant.devices), 'limits': grant.limits,
                     'not_after_ms': grant.not_after_ms})


class AnalysisRefused(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class AnalysisAuthority:
    """Border-side policy for v3: binds an analysis to a live grant and spends its budget step by step.

    ``shared`` is the spec 240 SharedAgentAuthority (grants, sessions, revocation, hash-chained audit).
    ``ceilings`` are the operator's budget ceilings (config/enterprise-budgets.json). Each approved
    analysis runs in its own child session, so its budget is carved out of the grant's and revoking
    the grant stops it at the next step.
    """

    def __init__(self, shared, ceilings):
        if not isinstance(ceilings, dict) or set(ceilings) != set(BUDGET_KEYS):
            raise AnalysisRefused('ceilings_invalid')
        self.shared, self.ceilings = shared, dict(ceilings)
        self._sessions, self._lock = {}, threading.Lock()

    def prepare(self, principal, grant_id, *, border, member, model_profile, analysis, limits):
        """The review a Border signs, or a fixed refusal. Opens the grantee's session (who, live, expiry)."""
        try:
            session = self.shared.open_session(principal, grant_id)
        except SharedError as exc:
            raise AnalysisRefused(exc.code) from None
        grant = session.grant
        try:
            if grant.agent_id != member.get('member_id'):
                raise AnalysisRefused('agent_not_granted')
            validate_analysis(analysis)
            if not set(analysis['tools']) <= grant.tools:
                raise AnalysisRefused('tool_not_granted')
            if not set(analysis['resources']) <= grant.devices:
                raise AnalysisRefused('resource_not_granted')
            validate_limits(limits)
            validate_limits_v3(limits, self.ceilings)
            within_grant(limits, grant.limits)
            child = session.spawn(analysis['tools'], analysis['resources'], to_budget_limits(limits, self.ceilings))
        except (ContractV3Error, SharedError) as exc:
            session.close()
            raise AnalysisRefused(exc.code) from None
        except Exception as exc:
            session.close()
            raise AnalysisRefused(getattr(exc, 'code', 'analysis_refused')) from None
        review = {'principal': principal, 'border': border, 'member': member, 'model_profile': model_profile,
                  'analysis': analysis, 'limits': limits,
                  'grant': {'grant_id': grant.grant_id, 'grant_sha256': grant_digest(grant)},
                  'change_request_ref': None}
        try:
            validate_review(review)
        except Exception as exc:
            session.close()
            raise AnalysisRefused(getattr(exc, 'code', 'analysis_refused')) from None
        return review, child

    def bind(self, operation_id, session):
        with self._lock:
            if operation_id in self._sessions:
                raise AnalysisRefused('operation_conflict')
            self._sessions[operation_id] = session

    def _session(self, operation_id):
        with self._lock:
            session = self._sessions.get(operation_id)
        if session is None:
            raise AnalysisRefused('unknown_analysis')
        return session

    def authorize_step(self, operation_id, step):
        """Checked before EVERY tool call: grant live, tool and resource in scope, budget left."""
        session = self._session(operation_id)
        try:
            session.authorize_tool(step['tool'], step['resource'])
        except SharedError as exc:
            raise AnalysisRefused(exc.code) from None
        return {'operation_id': operation_id, 'ordinal': step['ordinal'], 'authorized': True}

    def authorize_model(self, operation_id):
        """Checked before every model call: grant live and a model call left in the budget."""
        session = self._session(operation_id)
        if not session.is_live():
            raise AnalysisRefused('grant_revoked' if session.grant.revoked else 'session_closed')
        if session.budget.exhausted:
            raise AnalysisRefused(session.budget.exhausted)
        if session.budget.remaining()['max_model_calls'] < 1:
            raise AnalysisRefused('model_calls_exceeded')

    def charge_model(self, operation_id, usage):
        session = self._session(operation_id)
        tokens = (usage or {}) if isinstance(usage, dict) else {}
        prompt, completion = tokens.get('prompt_tokens'), tokens.get('completion_tokens')
        if type(prompt) is not int or type(completion) is not int or prompt < 0 or completion < 0:
            raise AnalysisRefused('inference_usage_unavailable')
        try:
            session.charge_model(prompt, completion)
        except SharedError as exc:
            raise AnalysisRefused(exc.code) from None

    def charge_output(self, operation_id, nbytes):
        session = self._session(operation_id)
        try:
            session.budget.charge_output(nbytes)
        except BudgetExceeded as exc:
            raise AnalysisRefused(exc.code) from None

    def mark_unknown(self, operation_id):
        self._session(operation_id).budget.mark_unknown_outcome()

    def close(self, operation_id):
        with self._lock:
            session = self._sessions.pop(operation_id, None)
        if session is not None:
            session.close()
            if session.parent is not None:
                session.parent.close()


def _sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


class StepLedger:
    """Member-side durable record of every tool step of an analysis. A claimed step that never
    finished is an unknown outcome: no later step of that analysis is ever started, and the step
    is never replayed, including after a restart."""

    def __init__(self, database):
        database = Path(database)
        if database.exists():
            info = database.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise AnalysisRefused('unsafe_step_ledger')
        fd = os.open(database, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        self.db = sqlite3.connect(database, timeout=10, isolation_level=None, check_same_thread=False)
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute("""CREATE TABLE IF NOT EXISTS analysis_step (
            operation_id TEXT NOT NULL, ordinal INTEGER NOT NULL, tool TEXT NOT NULL,
            arguments_sha256 TEXT NOT NULL, resource TEXT NOT NULL, state TEXT NOT NULL,
            evidence_sha256 TEXT, PRIMARY KEY(operation_id, ordinal), UNIQUE(operation_id, tool, arguments_sha256))""")

    def claim(self, operation_id, tool, arguments, resource, maximum):
        hashed = _sha(arguments)
        self.db.execute('BEGIN IMMEDIATE')
        try:
            rows = self.db.execute('SELECT state, tool, arguments_sha256 FROM analysis_step WHERE operation_id=? ORDER BY ordinal',
                                   (operation_id,)).fetchall()
            if any(state == 'claimed' for state, _, _ in rows):
                raise AnalysisRefused('prior_step_outcome_unknown')
            if any((t, a) == (tool, hashed) for _, t, a in rows):
                raise AnalysisRefused('step_already_run')
            if len(rows) >= maximum:
                raise AnalysisRefused('tool_calls_exceeded')
            ordinal = len(rows) + 1
            self.db.execute("INSERT INTO analysis_step VALUES (?,?,?,?,?,'claimed',NULL)",
                            (operation_id, ordinal, tool, hashed, resource))
            self.db.execute('COMMIT')
            return ordinal, hashed
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def _settle(self, operation_id, ordinal, state, evidence_sha256=None):
        changed = self.db.execute("UPDATE analysis_step SET state=?, evidence_sha256=? WHERE operation_id=? AND ordinal=? AND state='claimed'",
                                  (state, evidence_sha256, operation_id, ordinal)).rowcount
        if changed != 1:
            raise AnalysisRefused('step_state_conflict')

    def finish(self, operation_id, ordinal, evidence):
        self._settle(operation_id, ordinal, 'finished', _sha(evidence))

    def refuse(self, operation_id, ordinal):
        """Only for a step refused BEFORE its effect started."""
        self._settle(operation_id, ordinal, 'refused')

    def steps(self, operation_id):
        rows = self.db.execute('SELECT ordinal, tool, arguments_sha256, resource, state, evidence_sha256 FROM analysis_step '
                               'WHERE operation_id=? ORDER BY ordinal', (operation_id,)).fetchall()
        return [{'ordinal': o, 'tool': t, 'arguments_sha256': a, 'resource': r,
                 'outcome': 'unknown' if s == 'claimed' else s, 'evidence_sha256': e} for o, t, a, r, s, e in rows]

    def finished_count(self, operation_id):
        return self.db.execute("SELECT COUNT(*) FROM analysis_step WHERE operation_id=? AND state='finished'",
                               (operation_id,)).fetchone()[0]

    def close(self):
        self.db.close()


class StepNotStarted(Exception):
    """The gate refused a step before its effect began: safe to report as refused, not unknown."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class AnalysisBroker:
    """Member-side broker for v3. Each call: signed analysis scope -> tool policy -> durable claim ->
    the Border's per-step authorization (gate) -> the read -> durable finish."""

    def __init__(self, payload, gate, invoke, ledger, *, summary=False):
        self.payload, self.gate, self.invoke, self.ledger, self.summary = payload, gate, invoke, ledger, summary
        self.analysis, self.operation_id = payload['analysis'], payload['operation_id']
        self.evidence_list = []
        self.claimed = False
        self.halted = None
        self.stopped = None    # first refusal by the Border's authority or the budget: the run's outcome
        # Tool calls answered with a definite result (evidence or a refusal). The model may make
        # call k only after k-1 answers, so model calls can never run ahead of tool interactions.
        self.answered = 0

    @property
    def evidence(self):
        return list(self.evidence_list) or None

    async def call(self, tool, arguments):
        from .protected_runtime import RuntimeRefused
        if self.halted:
            raise RuntimeRefused(self.halted)
        try:
            evidence = await self._call(tool, arguments)
        except RuntimeRefused:
            self.answered += 1
            raise
        self.answered += 1
        return evidence

    async def _call(self, tool, arguments):
        from .protected_runtime import RuntimeRefused, RuntimeUnknown
        if tool not in self.analysis['tools']:
            raise RuntimeRefused('tool_not_in_analysis')
        try:
            resource = validate_step_arguments(tool, arguments, summary=self.summary)
        except Exception as exc:
            raise RuntimeRefused(getattr(exc, 'code', 'unsupported_tool_policy')) from None
        if resource not in self.analysis['resources']:
            raise RuntimeRefused('resource_not_in_analysis')
        if tool in DELEGATION_TOOLS and not set(arguments['resources']) <= set(network_resources(self.analysis['resources'])):
            raise RuntimeRefused('resource_not_in_analysis')      # spec 253: a sub-agent stays inside its parent
        try:
            ordinal, hashed = self.ledger.claim(self.operation_id, tool, arguments, resource, self.payload['limits']['max_tool_calls'])
        except AnalysisRefused as exc:
            if exc.code == 'prior_step_outcome_unknown':
                self.halted = exc.code
            elif exc.code == 'tool_calls_exceeded':
                self.stopped = self.stopped or exc.code
            raise RuntimeRefused(exc.code) from None
        self.claimed = True
        step = {'ordinal': ordinal, 'tool': tool, 'arguments_sha256': hashed, 'resource': resource}
        started = False

        async def effect():
            nonlocal started
            started = True
            return await self.invoke(tool, arguments, ordinal)
        try:
            evidence = await self.gate(step, effect)
        except BaseException as exc:
            # A Border-run effect (memory, delegation) that the Border refused did not run (spec 253).
            if not started or getattr(exc, 'effect_not_run', False):
                self.ledger.refuse(self.operation_id, ordinal)
                code = getattr(exc, 'code', 'step_not_authorized')
                self.stopped = self.stopped or code
                raise RuntimeRefused(code) from None
            self.halted = 'step_outcome_unknown'
            raise RuntimeUnknown('step_outcome_unknown') from None
        self.ledger.finish(self.operation_id, ordinal, evidence)
        self.evidence_list.append(evidence)
        return evidence
