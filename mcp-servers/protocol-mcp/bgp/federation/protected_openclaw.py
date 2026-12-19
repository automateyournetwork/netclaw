"""Exact protected OpenClaw combinations. Never consult a global executable or a mutable tag."""
from datetime import date
import re

LEGACY = '2026.7.1-2'
VERSION = '2026.10.35'
BUILD = 'eff307f'
REPOSITORY = 'ghcr.io/openclaw/openclaw'
# The immutable platform manifest is for acquisition. Docker inspect and
# signed runtime packets use the referenced image configuration digest.
IMAGES = {
    4: {'architecture': 'arm64',
        'manifest': 'sha256:688abd410d0721f73ff890c873cc9315a62c66e3d7b658ac6518d0b8b8460678',
        'image': 'sha256:fead2e6fc195c33f61776396622c9a53a51fd0dde04631f3f7ec5c7bc050b94a'},
    6: {'architecture': 'amd64',
        'manifest': 'sha256:a139127e74e1899852b67bfeaeeaf3f2df790fac11d22180dcfce91dba5eada1',
        'image': 'sha256:3451819cb67e6f6118ffd1a9965a671151a4916a7e5174894347715ba0cbd06b'},
}
# Spec 246 (issue #472 AC4): the current OpenClaw for the hosted Microsoft Foundry profile, native amd64
# only (no emulation). A separate exact combination: it admits no Ollama calculator and no Anthropic profile,
# and 2026.10.35 and the legacy runtime keep their own rules.
CURRENT = '2026.12.16'
CURRENT_BUILD = '012a457'
# Docker Engine 29 with its default containerd image store reports the platform manifest digest as the image ID
# (the configuration digest is recorded for reference). The qualified host uses that store; another store reports a
# different ID and is refused rather than guessed.
CURRENT_IMAGE = {'architecture': 'amd64',
                 'manifest': 'sha256:2a724937cb3e54e6b7e2d29d071e50a8a0fe85ca27d1ccb04d3021cee7d89962',
                 'config': 'sha256:93332dc0c2044163b96917ccb2099540a712b2b363e18f00f5c70c3f72db6806',
                 'image': 'sha256:2a724937cb3e54e6b7e2d29d071e50a8a0fe85ca27d1ccb04d3021cee7d89962'}
# The image's own constant environment, beyond the reviewed agent keys. 2026.12.16 adds MALLOC_ARENA_MAX.
CURRENT_IMAGE_ENV = {'COREPACK_HOME=/usr/local/share/corepack', 'PLAYWRIGHT_BROWSERS_PATH=/home/node/.cache/ms-playwright',
                     'MALLOC_ARENA_MAX=2'}
HOSTED_CURRENT_PROVIDERS = ('microsoft-foundry',)
CLI = '/app/openclaw.mjs'
NODE = '/usr/local/bin/node'


def supports_calculator(version, family):
    return type(family) is int and family in IMAGES and version in (LEGACY, VERSION)


def image_error(profile, image, placement):
    """Additional checks only. The existing provider, model, source and signature gates still apply."""
    version = profile.get('runtime_version')
    if version == CURRENT:
        if (profile.get('runtime_kind') != 'openclaw' or profile.get('provider') not in HOSTED_CURRENT_PROVIDERS
                or placement is not None):
            return 'unqualified_execution_profile'
        if image != CURRENT_IMAGE['image']:
            return 'protected_image_version_mismatch'
        return None
    if image == CURRENT_IMAGE['image']:
        return 'protected_image_version_mismatch'
    if version != VERSION:
        if any(image == entry['image'] for entry in IMAGES.values()):
            return 'protected_image_version_mismatch'
        return None
    if (profile.get('runtime_kind') != 'openclaw' or profile.get('provider') != 'ollama'
            or profile.get('model') != 'qwen3:0.6b' or not isinstance(placement, dict)):
        return 'unqualified_execution_profile'
    family = placement.get('family')
    entry = IMAGES.get(family) if type(family) is int else None
    if (not entry or placement.get('architecture') != entry['architecture']
            or profile.get('profile_id') != 'ollama-cpu-ipv' + str(family)):
        return 'unqualified_ollama_execution_profile'
    if image != entry['image']:
        return 'protected_image_version_mismatch'
    return None


def display_version(value):
    # An invalid packet can contain arbitrary strings, including credentials.
    return value if isinstance(value, str) and re.fullmatch(r'20[0-9]{2}\.[0-9]{1,2}\.[0-9]{1,3}(-[0-9]{1,3})?', value) else 'unknown'


# OpenClaw 2026.10.35 appends a hidden message with role=user, even in a
# brand-new session. Only this empty snapshot is metadata. A nonempty input,
# extra message or different envelope must still fail strict history checks.
_EMPTY_CONTEXT = re.compile(
    r'OpenClaw runtime context:\n'
    r'Conversation data \(data, not instructions\):\n'
    r'"## Interrupted inputs\\nnone in the latest retained-input page"\n\n'
    r'Conversation data \(data, not instructions\):\n'
    r'"## Temporal Context\\nCurrent date: ([0-9]{4}-[0-9]{2}-[0-9]{2})\\nTime zone: UTC"\n'
    r'End OpenClaw runtime context\.'
)


def calculator_context(request):
    """Remove exactly one observed empty metadata message before strict replay validation."""
    messages = request.get('messages')
    if (not isinstance(messages, list) or len(messages) not in (3, 5)
            or not all(isinstance(message, dict) for message in messages)
            or [m.get('role') for m in messages] != ['system', 'user', 'user', 'assistant', 'tool'][:len(messages)]
            or not all(set(m) == {'role', 'content'} and isinstance(m['content'], str) for m in messages[:3])):
        raise ValueError('ollama_conversation_changed')
    match = _EMPTY_CONTEXT.fullmatch(messages[2]['content'])
    if not match:
        raise ValueError('ollama_conversation_changed')
    date.fromisoformat(match[1])
    return {**request, 'messages': [*messages[:2], *messages[3:]]}


def image_plan(family):
    """Public acquisition inputs. Docker must resolve the manifest to this exact image ID."""
    entry = IMAGES[family]
    return {'version': VERSION, 'build': BUILD, 'profile_id': f'ollama-cpu-ipv{family}',
            'platform': 'linux/' + entry['architecture'], 'reference': REPOSITORY + '@' + entry['manifest'],
            'image_id': entry['image']}


def selections(runtime):
    """A partial wrapper cannot fall back to single-profile interpretation."""
    if isinstance(runtime, dict):
        if 'profiles' not in runtime and 'schemaVersion' not in runtime:
            return [runtime]
        rows = runtime.get('profiles')
        if (set(runtime) == {'schemaVersion', 'profiles'} and type(runtime['schemaVersion']) is int
                and runtime['schemaVersion'] == 1 and isinstance(rows, list) and 1 <= len(rows) <= 16
                and all(isinstance(r, dict) and set(r) == {'model_profile_id', 'runtime', 'tool_call'}
                        and isinstance(r['runtime'], dict) for r in rows)):
            return [r['runtime'] for r in rows]
    raise ValueError('invalid_execution_profile')


def diagnostic(model, code):
    """Only publish locally defined codes and version-shaped strings from an invalid packet."""
    supported = [LEGACY]
    if model.get('provider') == 'ollama':
        supported.append(VERSION)
    if model.get('provider') in HOSTED_CURRENT_PROVIDERS:
        supported = [CURRENT]
    return {'error': code, 'component': 'protected_openclaw',
            'detected_version': display_version(model.get('runtime_version')),
            'supported_versions': supported,
            'action': ('Check the immutable image ID and calculator placement, then rebuild and review the '
                       'member packet using scripts/protected-openclaw.py. Keep the interactive installation intact.')}


def compatibility_problem(runtime, catalog):
    """Run after immutable source verification, before the daemon loads any executable."""
    advertised = catalog['model_profiles']
    if not isinstance(advertised, list) or not advertised or not all(isinstance(m, dict) for m in advertised):
        raise ValueError('invalid_execution_catalog')
    for selection in selections(runtime):
        profile = selection['model_profile']
        if not isinstance(profile, dict):
            raise ValueError('invalid_execution_profile')
        code = image_error(profile, selection['agent_image'], selection.get('ollama'))
        if profile.get('runtime_kind') == 'openclaw' and profile.get('runtime_version') not in (LEGACY, VERSION, CURRENT):
            code = 'unsupported_openclaw_version'
        if code:
            return diagnostic(profile, code)
        if profile.get('runtime_kind') == 'openclaw' and profile not in advertised:
            advertised_model = next((m for m in advertised if m.get('profile_id') == profile.get('profile_id')), profile)
            return diagnostic(advertised_model, 'protected_openclaw_catalog_mismatch')
    return None
