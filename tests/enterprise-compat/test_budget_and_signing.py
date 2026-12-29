"""Spec 239: budget accounting fails closed and constrains delegation; registry signatures are pinned."""
import copy
import importlib.util
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT/rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ec = load('ec239', 'scripts/enterprise/enterprise-compat.py')
eb = load('eb239', 'mcp-servers/protocol-mcp/bgp/federation/enterprise_budget.py')
LIMITS = ec.load(ROOT, 'config/enterprise-budgets.json')['default']


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def make(**over):
    clock = Clock()
    return eb.Budget(dict(LIMITS, **over), clock=clock), clock


def code(fn, *a, **k):
    with pytest.raises(eb.BudgetExceeded) as exc:
        fn(*a, **k)
    return exc.value.code


def test_five_dependent_tool_calls_and_more_are_allowed_by_default():
    b, _ = make()
    for i in range(LIMITS['max_tool_calls']):
        b.charge_tool_call(f'r{i % 4}')
    assert code(b.charge_tool_call) == 'tool_calls_exceeded'


def test_first_breach_latches_and_refuses_everything_after():
    b, _ = make(max_model_calls=1)
    b.charge_model_call(10, 10)
    assert code(b.charge_model_call, 1, 1) == 'model_calls_exceeded'
    assert code(b.charge_tool_call) == 'model_calls_exceeded'
    assert b.exhausted == 'model_calls_exceeded'


def test_limits_for_tokens_bytes_devices_and_time():
    b, _ = make(max_input_tokens=100)
    assert code(b.charge_model_call, 101, 0) == 'input_tokens_exceeded'
    b, _ = make(max_output_bytes=10)
    assert code(b.charge_output, 11) == 'output_size_exceeded'
    b, _ = make(max_devices=2)
    b.charge_tool_call('a'); b.charge_tool_call('b'); b.charge_tool_call('a')
    assert code(b.charge_tool_call, 'c') == 'device_scope_exceeded'
    b, clock = make(max_wall_seconds=30)
    clock.now = 31
    assert code(b.charge_tool_call) == 'time_exceeded'


def test_invalid_amounts_and_limits_are_refused():
    b, _ = make()
    assert code(b.charge_output, -1) == 'budget_invalid'
    b, _ = make()
    assert code(b.charge_model_call, True, 1) == 'budget_invalid'
    assert code(eb.Budget, {'max_tool_calls': 1}) == 'budget_invalid'
    assert code(eb.Budget, dict(LIMITS, max_tool_calls=0)) == 'budget_invalid'


def test_child_cannot_exceed_or_outlive_the_parent():
    parent, _ = make(max_tool_calls=3)
    child = parent.child({'max_tool_calls': 100})
    child.charge_tool_call('a'); child.charge_tool_call('a'); child.charge_tool_call('a')
    assert code(child.charge_tool_call) == 'tool_calls_exceeded'
    assert code(parent.charge_tool_call) == 'tool_calls_exceeded'  # the child spent the parent's calls
    parent2, _ = make(max_tool_calls=2)
    sibling_a = parent2.child({'max_tool_calls': 2})
    sibling_b = parent2.child({'max_tool_calls': 2})
    sibling_a.charge_tool_call(); sibling_a.charge_tool_call()
    assert code(sibling_b.charge_tool_call) == 'tool_calls_exceeded'


def test_child_of_a_latched_or_empty_parent_is_refused():
    parent, _ = make(max_model_calls=1)
    parent.charge_model_call(1, 1)
    assert code(parent.child, {}) == 'no_budget_left_to_delegate'
    done, _ = make(max_tool_calls=1)
    code(lambda: [done.charge_tool_call(), done.charge_tool_call()])
    assert code(done.child, {}) == 'tool_calls_exceeded'


def test_unknown_outcome_is_never_replayed():
    b, _ = make()
    b.mark_unknown_outcome()
    assert code(b.charge_tool_call) == 'unknown_outcome_no_replay'


def test_refusals_do_not_echo_values():
    b, _ = make(max_output_bytes=10)
    assert 'bytes' not in code(b.charge_output, 12345678)


# ---- signing -------------------------------------------------------------------
pytest.importorskip('cryptography')


@pytest.fixture
def keys(tmp_path):
    return ec.keygen(tmp_path/'k')


def test_sign_and_verify_round_trip_and_key_permissions(keys):
    priv, pub = keys
    assert oct(priv.stat().st_mode & 0o777) == '0o600'
    sig = ec.sign_registry(REGISTRY, priv)
    assert ec.verify_signature(REGISTRY, sig, pub) == []


REGISTRY = ec.load(ROOT, 'config/enterprise-qualifications.json')


def test_registry_edit_after_signing_is_refused(keys):
    priv, pub = keys
    sig = ec.sign_registry(REGISTRY, priv)
    edited = copy.deepcopy(REGISTRY)
    edited['entries'][0]['state'] = 'NOT_QUALIFIED'
    assert ec.verify_signature(edited, sig, pub)


def test_other_key_and_forged_signature_are_refused(keys, tmp_path):
    priv, pub = keys
    sig = ec.sign_registry(REGISTRY, priv)
    _, other_pub = ec.keygen(tmp_path/'other')
    assert 'different key' in ec.verify_signature(REGISTRY, sig, other_pub)[0]
    forged = dict(sig, signature=sig['signature'][:-4] + 'AAAA')
    assert ec.verify_signature(REGISTRY, forged, pub)
    assert ec.verify_signature(REGISTRY, dict(sig, alg='none'), pub)


def test_cli_sign_then_require_signed(tmp_path, keys):
    priv, pub = keys
    root = tmp_path/'repo'
    (root/'config').mkdir(parents=True)
    (root/'config/enterprise-budgets.json').write_text((ROOT/'config/enterprise-budgets.json').read_text())
    (root/'config/enterprise-qualifications.json').write_text(json.dumps({'schema_version': 1, 'note': 'x', 'entries': []}))
    base = ['--root', str(root)]
    assert ec.main(['validate', '--require-signed', '--pubkey', str(pub)] + base) == 1  # no signature yet
    assert ec.main(['sign', '--key', str(priv)] + base) == 0
    assert ec.main(['validate', '--require-signed', '--pubkey', str(pub)] + base) == 0
    reg = json.loads((root/'config/enterprise-qualifications.json').read_text())
    reg['note'] = 'tampered'
    (root/'config/enterprise-qualifications.json').write_text(json.dumps(reg))
    assert ec.main(['validate', '--require-signed', '--pubkey', str(pub)] + base) == 1
