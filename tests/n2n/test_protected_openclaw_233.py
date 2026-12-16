"""Issue 466. Real local bindings and signed revisions, with no installed global binary."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from bgp.federation import protected_contract as contract
from bgp.federation import protected_docker as docker
from bgp.federation.protected_runtime import RuntimeRefused
from test_protected_ollama_selection_176 import bound, mcp_config, selected  # noqa: F401
from test_protected_containment_171 import inspected

ROOT = Path(__file__).resolve().parents[2]
VERSION = '2026.10.35'
OLD = '2026.7.1-2'
IMAGES = {
    4: 'sha256:fead2e6fc195c33f61776396622c9a53a51fd0dde04631f3f7ec5c7bc050b94a',
    6: 'sha256:3451819cb67e6f6118ffd1a9965a671151a4916a7e5174894347715ba0cbd06b',
}


def upgrade(selected):
    _, cfg, request = selected
    cfg = copy.deepcopy(cfg)
    request = copy.deepcopy(request)
    cfg['model_profile']['runtime_version'] = VERSION
    cfg['agent_image'] = IMAGES[cfg['ollama']['family']]
    return cfg, request


def reviewed(selected):
    cfg, request = upgrade(selected)
    revision = docker.revision_bindings(cfg)
    cfg['model_profile']['profile_revision'] = revision['profile_revision']
    request['model_profile'] = copy.deepcopy(cfg['model_profile'])
    return cfg, request


def test_unchanged_install_requires_its_own_new_review(selected):
    _, before, old_request = selected
    docker.validate_execution_bindings(before, old_request)
    cfg, request = upgrade(selected)
    contract.validate_model(cfg['model_profile'])
    with pytest.raises(RuntimeRefused, match='signed_execution_revision_changed'):
        docker.validate_execution_bindings(cfg, request)
    cfg, request = reviewed(selected)
    assert cfg['model_profile']['profile_revision'] != before['model_profile']['profile_revision']
    assert before['model_profile']['runtime_version'] == OLD
    contract.validate_tool(request['tool_call'], model=request['model_profile'])
    docker.validate_execution_bindings(cfg, request)
    with pytest.raises(RuntimeRefused, match='signed_execution_revision_changed'):
        docker.validate_execution_bindings(before, request)


@pytest.mark.parametrize('change', [
    'tag', 'arbitrary', 'other_family', 'legacy_label', 'future', 'typo', 'provider',
    'model', 'hermes', 'profile', 'guard', 'relay', 'selection', 'limit', 'adapter',
])
def test_never_derive_trust_from_version_only(selected, change, monkeypatch):
    cfg, request = reviewed(selected)
    profile = cfg['model_profile']
    if change == 'tag':
        cfg['agent_image'] = 'ghcr.io/openclaw/openclaw:' + VERSION
    elif change == 'arbitrary':
        cfg['agent_image'] = 'sha256:' + '1' * 64
    elif change == 'other_family':
        cfg['agent_image'] = IMAGES[10 - cfg['ollama']['family']]
    elif change == 'legacy_label':
        profile['runtime_version'] = OLD
    elif change == 'future':
        profile['runtime_version'] = '2026.10.36'
    elif change == 'typo':
        profile['runtime_version'] = VERSION + '-dev'
    elif change == 'provider':
        profile['provider'] = 'anthropic'
    elif change == 'model':
        profile['model'] = 'not-reviewed'
    elif change == 'hermes':
        profile['runtime_kind'] = 'hermes'
    elif change == 'profile':
        profile['profile_id'] = 'ollama-cpu-ipv' + str(10 - cfg['ollama']['family'])
    elif change == 'guard':
        cfg['guard']['image'] = 'sha256:' + '8' * 64
    elif change == 'relay':
        cfg['relay_image'] = 'sha256:' + '8' * 64
    elif change == 'selection':
        request['tool_call']['endpoint_sha256'] = '8' * 64
    elif change == 'limit':
        request['limits']['max_tool_calls'] = 2
    else:
        monkeypatch.setitem(docker._HOST_SOURCE_PINS, 'protected_openclaw.py', '9' * 64)
    with pytest.raises(RuntimeRefused):
        if change in {'guard', 'relay', 'selection', 'limit'}:
            docker.validate_execution_bindings(cfg, request)
        else:
            docker.revision_bindings(cfg)


def test_new_image_cannot_be_used_for_hosted_or_legacy_reads(bound):
    cfg, _, _ = bound
    for version in (VERSION, OLD):
        cfg['model_profile']['runtime_version'] = version
        cfg['agent_image'] = IMAGES[4]
        with pytest.raises(RuntimeRefused):
            docker.revision_bindings(cfg)


def test_only_one_direct_tool_and_no_fallback(selected):
    cfg, request = reviewed(selected)
    setup = docker.openclaw_config(request, 'relay', ollama=cfg['ollama'])
    assert setup['tools']['codeMode'] is False
    assert setup['tools']['allow'] == ['approved__' + cfg['mcp']['tool']]
    assert setup['agents']['defaults']['model']['fallbacks'] == []
    assert set(setup['mcp']['servers']) == {'approved'}
    assert setup['mcp']['servers']['approved']['toolFilter'] == {'include': [cfg['mcp']['tool']]}
    srv = setup['mcp']['servers']['approved']
    assert (srv['requestTimeoutMs'], srv['connectionTimeoutMs']) == (150000, 10000)
    assert 'connectTimeout' not in srv and 'timeout' not in srv
    _, before, old_request = selected
    assert 'codeMode' not in docker.openclaw_config(old_request, 'relay', ollama=before['ollama'])['tools']
