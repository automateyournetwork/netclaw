"""Exact protected OpenClaw combinations. Never consult a global executable or a mutable tag."""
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
CLI = '/app/openclaw.mjs'
NODE = '/usr/local/bin/node'


def supports_calculator(version, family):
    return version == LEGACY or (version == VERSION and family in IMAGES)


def image_error(profile, image, placement):
    """Additional checks only. The existing provider, model, source and signature gates still apply."""
    version = profile.get('runtime_version')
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
    r'"## Temporal Context\\nCurrent date: [0-9]{4}-[0-9]{2}-[0-9]{2}\\nTime zone: UTC"\n'
    r'End OpenClaw runtime context\.'
)


def calculator_context(request):
    messages = request['messages']
    if len(messages) >= 3:
        context = messages[2]
        if (isinstance(context, dict) and set(context) == {'role', 'content'}
                and context['role'] == 'user' and isinstance(context['content'], str)
                and _EMPTY_CONTEXT.fullmatch(context['content'])
                and messages[0].get('role') == 'system' and messages[1].get('role') == 'user'):
            return {**request, 'messages': [*messages[:2], *messages[3:]]}
    return request
