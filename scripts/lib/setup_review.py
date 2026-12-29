"""Spec 315: the apply review a person reads before typing APPLY.

The exact plan stays one keystroke away ('details'). This only renders it; the
approval still binds the full plan hash and effect list.
"""

HARNESS = {'openclaw': 'OpenClaw', 'hermes': 'Hermes'}
PORTS = (('gatewayPort', 'gateway'), ('hudPort', 'HUD'), ('hudUiPort', 'HUD UI'),
         ('companionPort', 'companion'), ('federationPort', 'federation'),
         ('bgpPort', 'BGP'), ('bgpApiPort', 'BGP API'))
PHASES = {
    'runtime': 'copy this NetClaw source into the home and install the agent runtime',
    'credentials': 'ask for the secrets above (hidden input) and store them in the home',
    'onboard': "run the agent's own onboarding, in this terminal",
    'components': 'download and install components: {components}',
    'skills': 'install the skills',
    'registration': 'register the components with the agent',
    'comms': 'set up channels: {comms}',
    'services': 'register and start background services ({services})',
    'verification': 'run checks: {verification}',
}
PLATFORM = {'macos': 'macOS', 'wsl2': 'WSL2', 'linux': 'Linux'}


def _phase(phase, plan, filler):
    """One line per phase, or None when the phase writes nothing for this plan."""
    claws = plan.get('claws', [])
    if phase == 'home':
        return 'create the new home folder' if len(claws) == 1 else 'create the %d new home folders' % len(claws)
    if phase == 'identity':
        files = [i.get('path') for i in plan.get('identity', [])]
        return 'install identity files: ' + _join(files) if files else None
    if phase == 'inventory':
        parts = []
        files = [i.get('path') for i in plan.get('inventory', [])]
        if files:
            parts.append('copy testbed files: ' + _join(files))
        dynamic = [c for c in claws if c.get('testbed', {}).get('mode') == 'dynamic']
        if dynamic:
            sources = sorted({s for c in dynamic for s in c['testbed'].get('sources', [])})
            parts.append('write the dynamic testbed policy (sources: %s)' % _join(sources))
        return '; '.join(parts) or None
    return PHASES.get(phase, phase).format(**filler)


def _join(values, empty='none'):
    values = [str(v) for v in values]
    return ', '.join(values) if values else empty


def _count(number, noun):
    return '%d %s%s' % (number, noun, '' if number == 1 else 's')


def _checks(plan):
    verification = plan.get('verification', {})
    extra = {4: 'one live model turn (may cost tokens)', 5: 'channel test messages',
             6: 'one read-only device check'}
    chosen = [extra[t] for t in sorted(verification.get('tiers', [])) if t in extra]
    return 'offline tiers 1-3' + ('' if not chosen else ', plus ' + ', '.join(chosen))


def _claw(claw, required):
    provider = claw.get('provider', {})
    capabilities = claw.get('capabilities', {})
    settings = claw.get('settings', {})
    secrets = {source: sorted(k for k, s in settings.items() if s.get('kind') == 'secret' and s.get('source') == source)
               for source in ('prompt', 'existing', 'later')}
    values = ['%s=%s' % (k, str(s.get('value'))[:60]) for k, s in sorted(settings.items()) if s.get('kind') == 'value']
    endpoints = claw.get('endpoints', {})
    ports = ' · '.join('%s %s' % (label, endpoints[key]) for key, label in PORTS if key in endpoints)
    service = claw.get('service', {})
    testbed = claw.get('testbed', {})
    lines = ['  %s  (%s)' % (claw.get('displayName', claw.get('id')), claw.get('role')),
             '    Home        ' + str(claw.get('runtimeHome')),
             '    Agent       %s %s · %s %s' % (HARNESS.get(claw.get('harness'), claw.get('harness')),
                                              claw.get('runtimeVersion', ''), provider.get('id'), provider.get('model')),
             '    Components  %s  (%s, profile %s)' % (_join(capabilities.get('components', [])),
                                                    _count(len(capabilities.get('skills', [])), 'skill'), capabilities.get('profile')),
             '    Channels    ' + _join(c.get('id') for c in claw.get('channels', [])),
             '    Ports       ' + ports,
             '    Service     %s (%s)' % (service.get('name'), 'always on' if service.get('mode') == 'hot' else 'on demand')]
    if testbed:
        lines.append('    Testbed     %s, sources: %s' % (testbed.get('mode'), _join(testbed.get('sources', []))))
    if secrets['prompt']:
        lines.append('    Secrets     ' + _join(secrets['prompt']) + '  (asked after you type APPLY)')
    if secrets['existing']:
        lines.append('    Existing    ' + _join(secrets['existing']))
    if secrets['later']:
        lines.append('    Later       ' + _join(secrets['later']) + '  (not set by this run)')
    if values:
        lines.append('    Settings    ' + ', '.join(values))
    if required:
        lines.append('    Still needed ' + _join(required) + '  (the run ends "configuration required" until set)')
    return lines


def summary(plan, explanation):
    claws = plan.get('claws', [])
    required = {}
    for item in explanation.get('configurationRequired', []):
        required.setdefault(item.get('owner'), []).append(item.get('key'))
    posture = plan.get('posture', {}).get('mode')
    lines = ['Install %d NetClaw claw%s (%s shape, %s posture):' % (len(claws), '' if len(claws) == 1 else 's',
                                                                   plan.get('shape'), posture), '']
    for claw in claws:
        lines += _claw(claw, sorted(required.get(claw.get('id'), []))) + ['']
    manager = 'launchd' if plan.get('host', {}).get('platform') == 'macos' else 'systemd --user'
    components = sorted({e['component'] for e in explanation.get('effects', []) if e.get('phase') == 'components' and e.get('component')})
    channels = sorted({e['id'].rsplit(':', 1)[-1] for e in explanation.get('effects', []) if e.get('phase') == 'comms'})
    filler = {'components': _join(components), 'comms': _join(channels), 'services': manager, 'verification': _checks(plan)}
    seen = []
    for effect in explanation.get('effects', []):
        if effect.get('phase') not in seen:
            seen.append(effect.get('phase'))
    if seen:
        lines.append('This run will:')
        lines += ['  - ' + text for text in (_phase(phase, plan, filler) for phase in seen) if text]
        lines.append('')
    source = plan.get('source', {})
    host = plan.get('host', {})
    lines.append('Source  %s @ %s%s' % (source.get('path'), str(source.get('commit', ''))[:8], ' (dirty)' if source.get('dirty') else ''))
    lines.append('Host    %s %s %s' % (PLATFORM.get(host.get('platform'), host.get('platform')), host.get('osVersion'), host.get('architecture')))
    return lines
