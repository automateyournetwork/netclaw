"""Hosted foundation-model execution profile (spec 182); parity-minded, not qualified.

The profile carries no credential: the provider key reaches only the DefenseClaw
guard through its existing read-only env file. Every refusal is a fixed code with
no echo of the offending value. See specs/182-multi-region-ha-borders/model-transport.md
for the gaps this profile does not close (guard upstream target, egress filtering,
confinement proof, REAL evidence).
"""
import hashlib
import json
import re

from .protected_ollama import PROMPT_VERSION, SYSTEM_PROMPT

PROVIDER = 'anthropic'
MODEL = 'claude-sonnet-5-5'
# The DefenseClaw guard image copies scripts/lib/protected_provider.py at build time and refuses to start
# unless NETCLAW_OPERATION_MODEL equals that file's MODEL. The existing (R05/spec 171) guard image pins
# claude-sonnet-4-6, so that is the only model the current image can run; claude-sonnet-5-5 additionally needs a
# rebuilt, re-pinned guard image (a reviewed MODEL change). Both are accepted here so a profile can be written for
# either; a mismatch with the guard image fails closed at guard start, never at a provider call.
GUARD_IMAGE_MODEL = 'claude-sonnet-4-6'
ALLOWED_MODELS = (MODEL, GUARD_IMAGE_MODEL)
EGRESS_HOST = 'api.anthropic.com'
# Spec 246 (issue #472 AC3/AC4): Microsoft Foundry over the Responses API, behind the same DefenseClaw guard.
# The model is the operator's deployment name and the egress host is the operator's Foundry resource; both are
# pinned in the reviewed profile and passed to the guard runner (`--provider foundry`), never taken from a request.
FOUNDRY_PROVIDER = 'microsoft-foundry'
FOUNDRY_DEPLOYMENT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
FOUNDRY_HOST = re.compile(r'^[a-z0-9][a-z0-9-]{1,62}\.(openai\.azure\.com|services\.ai\.azure\.com|cognitiveservices\.azure\.com)$')
FIELDS = {'schema_version', 'provider', 'model', 'egress_host', 'max_output_tokens',
          'call_timeout_seconds', 'task_timeout_seconds'}
_CREDENTIAL_VALUE = re.compile(r'sk-[A-Za-z0-9_-]{8,}')


class HostedRefused(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def need(value, code):
    if not value:
        raise HostedRefused(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _bounded(value, low, high):
    return type(value) is int and low <= value <= high


def validate_profile(value):
    need(isinstance(value, dict) and set(value) == FIELDS, 'hosted_profile_fields_invalid')
    need(not any(isinstance(item, str) and _CREDENTIAL_VALUE.search(item) for item in value.values()),
         'hosted_credential_refused')
    need(type(value['schema_version']) is int and value['schema_version'] == 1, 'hosted_profile_invalid')
    if value['provider'] == FOUNDRY_PROVIDER:
        need(isinstance(value['model'], str) and FOUNDRY_DEPLOYMENT.fullmatch(value['model']) is not None, 'hosted_profile_unqualified')
        need(isinstance(value['egress_host'], str) and FOUNDRY_HOST.fullmatch(value['egress_host']) is not None, 'hosted_egress_host_refused')
    else:
        need(value['provider'] == PROVIDER and value['model'] in ALLOWED_MODELS, 'hosted_profile_unqualified')
        need(value['egress_host'] == EGRESS_HOST, 'hosted_egress_host_refused')
    need(_bounded(value['max_output_tokens'], 1, 4096), 'hosted_limits_invalid')
    need(_bounded(value['call_timeout_seconds'], 1, 120), 'hosted_limits_invalid')
    need(_bounded(value['task_timeout_seconds'], 1, 180), 'hosted_limits_invalid')


def limits(profile):
    validate_profile(profile)
    return {'model': profile['model'], 'max_output_tokens': profile['max_output_tokens'], 'max_inference_calls': 2,
            'max_tool_calls': 1, 'call_timeout_seconds': profile['call_timeout_seconds'],
            'task_timeout_seconds': profile['task_timeout_seconds']}


def profile_binding(value):
    validate_profile(value)
    return {'schema': 'netclaw.hosted-profile.v1', 'profile': value, 'limits': limits(value),
            'prompt_version': PROMPT_VERSION, 'prompt_sha256': hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()}


def profile_id(value):
    validate_profile(value)
    if value['provider'] == FOUNDRY_PROVIDER:
        return 'hosted-foundry-' + value['model']
    return 'hosted-anthropic-' + value['model']


def is_foundry(value):
    return isinstance(value, dict) and value.get('provider') == FOUNDRY_PROVIDER
