"""Spec 210 T033: a protected Border is control-only, so a Hermes Border is runtime-neutral.

The selected-role fixture from spec 172 is reused; only the runtime kind and the
harness configuration change. Hermes *members* stay limited to the named
diagnostic profile (spec 206), which this file also pins.
"""
import pytest

from test_protected_role_172 import role, selected, write  # noqa: F401  (pytest fixture)


def _hermes(file, cfg):
    home = cfg['home']
    write(__import__('pathlib').Path(home) / 'netclaw-federation/owner.json',
          {'schemaVersion': 1, 'installationId': cfg['installation_id'], 'kind': 'hermes', 'home': home})
    cfg['runtime_kind'] = 'hermes'
    write(file, cfg)


def test_control_only_hermes_border_validates_with_hermes_environment(selected):
    file, cfg = selected; _hermes(file, cfg)
    result, env = role.validate(file)
    assert result['runtime_kind'] == 'hermes' and env['NETCLAW_RUNTIME'] == 'hermes'
    assert env['HERMES_HOME'] == cfg['home'] and 'OPENCLAW_HOME' not in env
    assert env['N2N_PROTECTED_OPERATIONS'] == '1' and env['NETCLAW_DRY_RUN'] == 'true'


@pytest.mark.parametrize('name', ['config.yaml', 'config.yml'])
def test_hermes_border_with_a_harness_configuration_is_refused(selected, name):
    from pathlib import Path
    file, cfg = selected; _hermes(file, cfg)
    write(Path(cfg['home']) / name, b'model:\n  provider: anthropic\n')
    with pytest.raises(role.RoleRefused, match='border_harness_config_refused'): role.validate(file)


def test_hermes_border_openclaw_marker_must_stay_control_only(selected):
    from pathlib import Path
    file, cfg = selected; _hermes(file, cfg)
    write(Path(cfg['home']) / 'openclaw.json', {'netclaw': {'controlOnly': True}})
    role.validate(file)  # the runtime-neutral marker is allowed
    write(Path(cfg['home']) / 'openclaw.json', {'agents': {'defaults': {'model': 'x'}}})
    with pytest.raises(role.RoleRefused, match='border_harness_config_refused'): role.validate(file)


def test_hermes_border_must_still_be_control_only(selected):
    file, cfg = selected; _hermes(file, cfg)
    cfg['control_only'] = False; write(file, cfg)
    with pytest.raises(role.RoleRefused, match='control_only_required'): role.validate(file)


def test_owner_record_kind_must_match_the_hermes_selection(selected):
    file, cfg = selected
    cfg['runtime_kind'] = 'hermes'; write(file, cfg)  # owner.json still says openclaw
    with pytest.raises(role.RoleRefused, match='owner_mismatch'): role.validate(file)


def test_hermes_member_outside_the_named_ha_profile_stays_unqualified(selected):
    """T035 limit: a non-HA Hermes member is refused before any execution authority."""
    file, cfg = selected; _hermes(file, cfg)
    cfg.update(schemaVersion=2, role='member', control_only=False, origin=None,
               guard_token_file=cfg['home'] + '/netclaw-federation/guard-capability')
    write(file, cfg)
    with pytest.raises(role.RoleRefused, match='cloud_harness_unqualified'): role.validate(file)


def test_isolation_runtime_border_validates(selected):
    """T034 hook: NETCLAW_ISOLATION_RUNTIME (openclaw|hermes) selects the Border kind under test."""
    import os
    kind = os.environ.get('NETCLAW_ISOLATION_RUNTIME', 'openclaw')
    assert kind in ('openclaw', 'hermes')
    file, cfg = selected
    if kind == 'hermes': _hermes(file, cfg)
    result, env = role.validate(file)
    assert result['runtime_kind'] == kind and env['NETCLAW_RUNTIME'] == kind
    assert ('HERMES_HOME' in env) is (kind == 'hermes')
