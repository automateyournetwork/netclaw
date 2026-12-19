"""Spec 246 (issue #472 AC4): the hosted Microsoft Foundry profile on the current OpenClaw (2026.12.16).

Source behaviour only: no Docker, Foundry, DefenseClaw or network. The live x86_64 run is recorded in
specs/246-openclaw-current-foundry/verification.md.
"""
import asyncio
import copy

import pytest

from bgp.federation import protected_contract as contract
from bgp.federation import protected_docker as docker
from bgp.federation import protected_hosted as hosted
from bgp.federation import protected_openclaw as oc
from bgp.federation.protected_runtime import RuntimeRefused
from test_protected_containment_171 import inspected
from test_protected_revision_bindings import bound as bound, guard_inspect

FOUNDRY = {'schema_version': 1, 'provider': 'microsoft-foundry', 'model': 'gpt-oss-120b-dz',
           'egress_host': 'example-resource.openai.azure.com', 'max_output_tokens': 1024,
           'call_timeout_seconds': 90, 'task_timeout_seconds': 180}
ANTHROPIC = {'schema_version': 1, 'provider': 'anthropic', 'model': 'claude-sonnet-4-6',
             'egress_host': 'api.anthropic.com', 'max_output_tokens': 1024,
             'call_timeout_seconds': 60, 'task_timeout_seconds': 180}
CMD = [oc.CLI, 'agent', '--local', '--json', '--session-id', 'local', '--message', 'one authorized read',
       '--timeout', '180']


# ---- profile ---------------------------------------------------------------

def test_foundry_profile_is_valid_and_named():
    hosted.validate_profile(FOUNDRY)
    assert hosted.is_foundry(FOUNDRY) and not hosted.is_foundry(ANTHROPIC)
    assert hosted.profile_id(FOUNDRY) == 'hosted-foundry-gpt-oss-120b-dz'


@pytest.mark.parametrize('change', [
    {'egress_host': 'api.anthropic.com'}, {'egress_host': 'evil.example.com'},
    {'egress_host': 'x.openai.azure.com.evil.test'}, {'egress_host': '127.0.0.1'},
    {'model': '../gpt'}, {'model': 'a' * 65}, {'model': ''}, {'provider': 'azure'}])
def test_foundry_profile_refusals(change):
    with pytest.raises(hosted.HostedRefused):
        hosted.validate_profile(dict(FOUNDRY, **change))


def test_foundry_key_never_accepted_in_profile():
    with pytest.raises(hosted.HostedRefused) as caught:
        hosted.validate_profile(dict(FOUNDRY, egress_host='sk-abcdefghijklmnopqrstu'))
    assert 'sk-abcdefghijklmnopqrstu' not in str(caught.value)


# ---- signed contract -------------------------------------------------------

def model(provider, version, name='gpt-oss-120b-dz'):
    return {'profile_id': 'p', 'profile_revision': 'a' * 64, 'runtime_kind': 'openclaw',
            'runtime_version': version, 'provider': provider, 'model': name, 'guard_policy_sha256': 'b' * 64}


def test_contract_admits_current_only_for_foundry():
    contract.validate_model(model('microsoft-foundry', oc.CURRENT))
    for provider, name in (('anthropic', 'claude-sonnet-4-6'), ('ollama', 'qwen3:0.6b')):
        with pytest.raises(contract.ProtectedError, match='unqualified_execution_profile'):
            contract.validate_model(model(provider, oc.CURRENT, name))


# ---- profile revision (admission) -------------------------------------------

def base(profile, version):
    return {'model_profile': {'provider': profile['provider'], 'model': profile['model'], 'runtime_kind': 'openclaw',
                              'runtime_version': version, 'profile_id': hosted.profile_id(profile)},
            'hosted': copy.deepcopy(profile),
            'agent_image': oc.CURRENT_IMAGE['image'] if version == oc.CURRENT else 'sha256:' + '1' * 64, 'relay_image': 'r', 'guard': {}, 'docker': {},
            'docker_host': 'h', 'sandbox_address_pool': '198.18.0.0/24', 'mcp': {}, 'relay_transport': 'unix'}


@pytest.fixture
def relaxed(monkeypatch):
    monkeypatch.setattr(docker, 'validate_runtime_fields', lambda config: 'mcp')
    monkeypatch.setattr(docker, '_image', lambda value: value)
    monkeypatch.setattr(docker, 'guard_policy_digest', lambda guard: 'g' * 64)
    monkeypatch.setattr(docker, '_native_identity', lambda value: {'resolved_path': '/d'})
    monkeypatch.setattr(docker, '_docker_host', lambda value: value)


def test_foundry_runs_only_on_current_and_anthropic_only_on_legacy(relaxed):
    legacy = docker._QUALIFIED_HARNESSES['openclaw']
    first = docker.runtime_profile_revision(base(FOUNDRY, oc.CURRENT))
    assert first == docker.runtime_profile_revision(base(FOUNDRY, oc.CURRENT))
    docker.runtime_profile_revision(base(ANTHROPIC, legacy))
    for profile, version in ((FOUNDRY, legacy), (FOUNDRY, oc.VERSION), (ANTHROPIC, oc.CURRENT)):
        with pytest.raises(RuntimeRefused, match='unqualified_(hosted_)?execution_profile'):
            docker.runtime_profile_revision(base(profile, version))


def test_profile_must_name_the_configured_provider_and_deployment(relaxed):
    for field, value in (('provider', 'anthropic'), ('model', 'gpt-oss-120b'), ('profile_id', 'hosted-foundry-x')):
        config = base(FOUNDRY, oc.CURRENT)
        config['model_profile'][field] = value
        # A non-Foundry provider on the current image is refused earlier, by the image pin rules.
        with pytest.raises(RuntimeRefused, match='unqualified_(hosted_)?execution_profile'):
            docker.runtime_profile_revision(config)


def test_revision_changes_with_deployment_and_host(relaxed):
    first = docker.runtime_profile_revision(base(FOUNDRY, oc.CURRENT))
    for change in ({'model': 'gpt-oss-120b'}, {'egress_host': 'other.openai.azure.com'}):
        assert docker.runtime_profile_revision(base(dict(FOUNDRY, **change), oc.CURRENT)) != first


def test_non_hosted_runtime_cannot_claim_current(relaxed):
    config = base(FOUNDRY, oc.CURRENT)
    del config['hosted']
    config['model_profile'].update(provider='anthropic', model='claude-sonnet-4-6')
    with pytest.raises(RuntimeRefused, match='unqualified_execution_profile'):
        docker.runtime_profile_revision(config)


# ---- image pins ---------------------------------------------------------------

def test_current_image_is_only_for_current_foundry():
    profile = model('microsoft-foundry', oc.CURRENT)
    assert oc.image_error(profile, oc.CURRENT_IMAGE['image'], None) is None
    assert oc.image_error(profile, oc.IMAGES[4]['image'], None) == 'protected_image_version_mismatch'
    assert oc.image_error(profile, 'sha256:' + '1' * 64, None) == 'protected_image_version_mismatch'
    assert oc.image_error(profile, oc.CURRENT_IMAGE['image'], {'family': 4}) == 'unqualified_execution_profile'
    for version in (oc.VERSION, oc.LEGACY):
        assert oc.image_error(model('ollama', version, 'qwen3:0.6b'), oc.CURRENT_IMAGE['image'], None) == \
            'protected_image_version_mismatch'


def test_compatibility_diagnostic_names_current_for_foundry():
    report = oc.diagnostic(model('microsoft-foundry', '2026.12.1'), 'unsupported_openclaw_version')
    assert report['supported_versions'] == [oc.CURRENT]


# ---- container inspection --------------------------------------------------------

def current_container():
    container, network, _, mounts = inspected()
    container['Image'] = oc.CURRENT_IMAGE['image']
    container['Config'].update(Cmd=CMD[:], Entrypoint=[oc.NODE], Healthcheck={'Test': ['NONE']})
    container['Config']['Env'] += sorted(oc.CURRENT_IMAGE_ENV)
    return container, network, mounts


def check(container, network, mounts, **extra):
    return docker.inspect_agent(container, network, image=oc.CURRENT_IMAGE['image'], mounts=mounts,
                                uid=10001, gid=10001, expected_args=CMD, **extra)


def test_current_image_inspection_accepts_exact_launch():
    container, network, mounts = current_container()
    assert check(container, network, mounts)['image'] == oc.CURRENT_IMAGE['image']


@pytest.mark.parametrize('change', [
    {'Cmd': CMD + ['--deliver']}, {'Cmd': ['node', 'openclaw.mjs', 'gateway']}, {'Entrypoint': ['/bin/sh']},
    {'Healthcheck': {'Test': ['CMD', 'node', 'dist/docker-healthcheck.js']}}, {'Healthcheck': None}])
def test_current_image_launch_changes_refused(change):
    container, network, mounts = current_container()
    container['Config'].update(change)
    with pytest.raises(RuntimeRefused, match='protected_openclaw_launch_mismatch'):
        check(container, network, mounts)


@pytest.mark.parametrize('mutate', [
    lambda env: [e for e in env if not e.startswith('MALLOC_ARENA_MAX=')],
    lambda env: env + ['UNKNOWN=1'],
    lambda env: [('MALLOC_ARENA_MAX=8' if e.startswith('MALLOC_ARENA_MAX=') else e) for e in env],
    lambda env: env + ['COREPACK_HOME=/tmp']])
def test_current_image_environment_is_exact(mutate):
    container, network, mounts = current_container()
    container['Config']['Env'] = mutate(container['Config']['Env'])
    with pytest.raises(RuntimeRefused):
        check(container, network, mounts)


def test_current_image_refused_with_ollama_placement():
    container, network, mounts = current_container()
    container['HostConfig'].update(Memory=1536 * 1024**2, MemorySwap=1536 * 1024**2)  # pass the Ollama memory rule
    with pytest.raises(RuntimeRefused, match='protected_openclaw_launch_mismatch'):
        check(container, network, mounts, ollama={'family': 6, 'architecture': 'amd64'})


# ---- guard and image inspection on the executor -------------------------------------

@pytest.mark.parametrize('args, accepted', [
    (['--provider', 'foundry', '--foundry-host', FOUNDRY['egress_host']], True),
    ([], False),
    (['--provider', 'anthropic'], False),
    (['--provider', 'foundry', '--foundry-host', 'other.openai.azure.com'], False),
    (['--provider', 'foundry'], False)])
def test_guard_must_run_the_foundry_provider_for_the_pinned_host(bound, args, accepted):
    config, payload, root = bound
    inspected = guard_inspect(config, payload, root / 'guard')
    inspected['Config']['Cmd'] += args
    kwargs = dict(image=config['guard']['image'], home=root / 'guard', env_file=config['guard']['env_file'],
                  payload=payload, config_sha256=config['guard']['config_sha256'],
                  policy_manifest_sha256=config['guard']['policy_manifest_sha256'], running=True, hosted=FOUNDRY)
    if accepted:
        assert docker.inspect_guard(inspected, **kwargs) == 'http://127.0.0.1:12345'
    else:
        with pytest.raises(RuntimeRefused, match='guard_containment_changed'):
            docker.inspect_guard(inspected, **kwargs)
    # The Anthropic hosted guard keeps its unchanged launch.
    if not args:
        assert docker.inspect_guard(inspected, **dict(kwargs, hosted=ANTHROPIC)) == 'http://127.0.0.1:12345'


def test_executor_inspects_the_current_image_when_not_ollama():
    executor = object.__new__(docker.DockerExecutor)
    executor.ollama = None
    calls = []

    async def command(*args):
        calls.append(args)
        return f"{oc.CURRENT_IMAGE['image']} linux amd64\n".encode()
    executor.command = command
    asyncio.run(executor.inspect_openclaw_image())
    assert calls[0][-1] == oc.CURRENT_IMAGE['image']

    async def foreign(*args):
        return f"{oc.CURRENT_IMAGE['image']} linux arm64\n".encode()
    executor.command = foreign
    with pytest.raises(RuntimeRefused, match='protected_image_version_mismatch'):
        asyncio.run(executor.inspect_openclaw_image())
