"""Spec 243: the inert v3 limits proposal is strict, bounded and consistent with budgets and grants."""
import importlib
import json
from pathlib import Path
import sys
import types
import pytest

ROOT = Path(__file__).resolve().parents[2]
if 'entpkg' not in sys.modules:
    pkg = types.ModuleType('entpkg')
    pkg.__path__ = [str(ROOT / 'mcp-servers/protocol-mcp/bgp/federation')]
    sys.modules['entpkg'] = pkg
v3 = importlib.import_module('entpkg.enterprise_contract_v3')
eb = importlib.import_module('entpkg.enterprise_budget')
POLICY = json.loads((ROOT / 'config/enterprise-budgets.json').read_text())
CEIL, DEFAULT = POLICY['ceilings'], POLICY['default']


def good(**over):
    v = dict(expires_at_ms=1, inference_timeout_ms=60000, tool_timeout_ms=30000, max_inference_calls=10,
             max_tool_calls=10, max_output_bytes=100000, max_input_tokens=1000, max_output_tokens=1000,
             max_wall_seconds=300, max_devices=4)
    v.update(over)
    return v


def code(fn, *a):
    with pytest.raises(v3.ContractV3Error) as e:
        fn(*a)
    return e.value.code


def test_valid_limits_and_budget_conversion():
    v3.validate_limits_v3(good(), CEIL)
    b = v3.to_budget_limits(good(), CEIL)
    assert set(b) == set(eb.KEYS) and b['max_model_calls'] == 10
    eb.Budget(b)   # accepted by the real tracker


def test_exact_fields_and_types():
    assert code(v3.validate_limits_v3, {k: v for k, v in good().items() if k != 'max_devices'}, CEIL) == 'limits_fields'
    assert code(v3.validate_limits_v3, dict(good(), extra=1), CEIL) == 'limits_fields'
    assert code(v3.validate_limits_v3, good(max_tool_calls=True), CEIL) == 'limits_type'
    assert code(v3.validate_limits_v3, good(max_tool_calls=0), CEIL) == 'limits_type'
    assert code(v3.validate_limits_v3, good(max_tool_calls='5'), CEIL) == 'limits_type'
    assert code(v3.validate_limits_v3, 'x', CEIL) == 'limits_fields'


def test_ceilings_enforced_for_every_field():
    for src, dst in v3._TO_BUDGET.items():
        assert code(v3.validate_limits_v3, good(**{src: CEIL[dst] + 1}), CEIL) == 'limit_over_ceiling'
    assert code(v3.validate_limits_v3, good(inference_timeout_ms=600001), CEIL) == 'timeout_over_ceiling'
    assert code(v3.validate_limits_v3, good(max_wall_seconds=10), CEIL) == 'wall_shorter_than_one_step'
    assert code(v3.validate_limits_v3, good(), {'max_model_calls': 1}) == 'ceilings_invalid'


def test_request_cannot_exceed_grant():
    grant = dict(DEFAULT)
    v3.within_grant(good(max_inference_calls=5, max_tool_calls=5, max_devices=4), grant)
    assert code(v3.within_grant, good(max_tool_calls=26), grant) == 'request_exceeds_grant'
    assert code(v3.within_grant, good(max_devices=17), grant) == 'request_exceeds_grant'
    assert code(v3.within_grant, good(), {'max_tool_calls': 1}) == 'grant_limits_invalid'


def test_module_is_used_only_by_the_v3_contract():
    """Spec 249/250 wire the limits into contract v3 only. Before them, nothing imported this module (spec 243)."""
    hits = sorted(p.name for p in (ROOT / 'mcp-servers/protocol-mcp').rglob('*.py')
                  if 'enterprise_contract_v3' in p.read_text(errors='ignore') and p.name != 'enterprise_contract_v3.py')
    assert hits == ['protected_analysis.py', 'protected_analysis_service.py']
    contract = (ROOT / 'mcp-servers/protocol-mcp/bgp/federation/protected_contract.py').read_text()
    # The v1/v2 validator reaches v3 only through the three domain-separated v3 schema ids.
    assert contract.count('protected_analysis.validate(') == 1
    assert 'if schema in protected_analysis.V3_SCHEMAS:' in contract
