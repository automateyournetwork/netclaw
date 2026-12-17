"""PROPOSED limits block for a future protected contract v3 (spec 243, issue #472 7.5).

INERT: nothing imports this module. The signed v1/v2 contracts (`protected_contract.py`) are
unchanged and still fix two inference calls and one tool call. It exists so a reviewer can read
and test the exact semantics before any enforcement code is touched. Standard library only.
"""
from .enterprise_budget import KEYS

V3_LIMITS = ('expires_at_ms inference_timeout_ms tool_timeout_ms max_inference_calls max_tool_calls '
             'max_output_bytes max_input_tokens max_output_tokens max_wall_seconds max_devices').split()
_TO_BUDGET = {'max_inference_calls': 'max_model_calls', 'max_tool_calls': 'max_tool_calls',
              'max_output_bytes': 'max_output_bytes', 'max_input_tokens': 'max_input_tokens',
              'max_output_tokens': 'max_output_tokens', 'max_wall_seconds': 'max_wall_seconds',
              'max_devices': 'max_devices'}


class ContractV3Error(ValueError):
    def __init__(self, code='invalid_contract'):
        self.code = code
        super().__init__(code)


def _int(value):
    return type(value) is int and 0 < value <= 2**53 - 1


def validate_limits_v3(value, ceilings):
    """Exact field set, positive integers, every budget field at or under the operator ceiling."""
    if not isinstance(value, dict) or set(value) != set(V3_LIMITS):
        raise ContractV3Error('limits_fields')
    if not all(_int(v) for v in value.values()):
        raise ContractV3Error('limits_type')
    if not isinstance(ceilings, dict) or set(ceilings) != set(KEYS):
        raise ContractV3Error('ceilings_invalid')
    for src, dst in _TO_BUDGET.items():
        if value[src] > ceilings[dst]:
            raise ContractV3Error('limit_over_ceiling')
    if not (value['inference_timeout_ms'] <= 600000 and value['tool_timeout_ms'] <= 300000):
        raise ContractV3Error('timeout_over_ceiling')
    if value['max_wall_seconds'] * 1000 < max(value['inference_timeout_ms'], value['tool_timeout_ms']):
        raise ContractV3Error('wall_shorter_than_one_step')


def to_budget_limits(value, ceilings):
    """Validated v3 limits as the dict `enterprise_budget.Budget` takes."""
    validate_limits_v3(value, ceilings)
    return {dst: value[src] for src, dst in _TO_BUDGET.items()}


def within_grant(value, grant_limits):
    """A request may never ask for more than the shared-agent grant allows (spec 240)."""
    budget = {dst: value[src] for src, dst in _TO_BUDGET.items()}
    if not isinstance(grant_limits, dict) or set(grant_limits) != set(KEYS):
        raise ContractV3Error('grant_limits_invalid')
    if any(budget[k] > grant_limits[k] for k in KEYS):
        raise ContractV3Error('request_exceeds_grant')
