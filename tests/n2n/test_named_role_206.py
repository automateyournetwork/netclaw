"""Protected launch accepts only the opted-in outbound HA Hermes deterministic catalog."""
import sqlite3
from pathlib import Path

import pytest

from bgp.federation.ha.config import sign_manifest
from bgp.federation.protected_contract import key_id
from test_ha_contract_179 import manifest_fixture
from test_ha_role_179 import ha_role, selected
from test_protected_role_172 import role, write


@pytest.fixture
def hermes(ha_role):
    file, cfg, _ = ha_role
    home = Path(cfg['home'])
    state = home/'netclaw-federation'
    group, anchor, key = manifest_fixture()
    group['identity_policy'] = 'named-local-v1'
    write(home/'anchor.pem', anchor.encode())
    write(home/'manifest.json', sign_manifest(group, key))
    write(state/'ha-required.json', {k:group[k] for k in ('schema_version','cluster_id','generation')})
    config = dict(schema_version=1, role='member', manifest_file=str(home/'manifest.json'),
        anchor_certificate_file=str(home/'anchor.pem'), anchor_key_id=key_id(anchor),
        transport_ca_file=str(home/'tls.crt'), certificate_file=str(home/'tls.crt'), private_key_file=str(home/'tls.key'))
    config_sha256 = write(home/'ha-config.json', config)
    identity = dict(installation_id=cfg['installation_id'], member_id='r17/member', key_id='a'*64,
                    enrollment_generation='enrolled')
    model = {'profile_id':'one','runtime_kind':'hermes'}
    tool = {'tool':'subnet_calculator', 'arguments':{'cidr':'192.0.2.0/28'}}
    child = dict(model_profile=model, mcp={'tool':'subnet_calculator','kind':'subnet_summary'},
                 guard_token_env='NETCLAW_R04_GUARD_TOKEN')
    profile = dict(schemaVersion=2, role='member', identity=identity,
                   catalog={'member':identity,'tools':[dict(tool,limits={})],'model_profiles':[model]},
                   runtime={'schemaVersion':1,'profiles':[dict(tool_call=tool,model_profile_id='one',runtime=child)]},
                   ha={'config_file':str(home/'ha-config.json'),'config_sha256':config_sha256})
    write(state/'owner.json',dict(schemaVersion=1,installationId=cfg['installation_id'],kind='hermes',home=str(home)))
    write(state/'guard-capability',b'g'*43)
    with sqlite3.connect(home/'n2n/federation.db') as db:
        db.execute("UPDATE risk SET role='member',self_member_id=?", (identity['member_id'],))
    cfg.update(runtime_kind='hermes',role='member',origin=None,control_only=False,guard_token_file=str(state/'guard-capability'),
               environment={'NETCLAW_R17_NAMED_EXECUTION':'1'})
    def persist():
        cfg['profile_sha256'] = write(state/'protected-profile.json',profile)
        write(file,cfg)
    persist()
    return file,cfg,profile,group,key,persist


def test_scoped_hermes_launch_environment(hermes,monkeypatch):
    file,cfg,_,_,_,_ = hermes
    monkeypatch.setenv('ANTHROPIC_API_KEY','ambient')
    _, env = role.validate(file)
    assert env['HERMES_HOME'] == cfg['home'] and env['N2N_ROLE']=='member'
    assert env['NETCLAW_R17_NAMED_EXECUTION']=='1' and env['NETCLAW_R04_GUARD_TOKEN']=='g'*43
    assert not {'OPENCLAW_HOME','ANTHROPIC_API_KEY','N2N_EDGE_WS_PORT'} & env.keys()


def test_named_execution_defaults_on_when_contract_omits_it(hermes):
    # Owner decision 2026-12-09: named member execution is on by default in 2.0.
    file,cfg,_,_,_,persist = hermes
    cfg['environment'].clear(); persist()
    _, env = role.validate(file)
    assert env['NETCLAW_R17_NAMED_EXECUTION'] == '1'


@pytest.mark.parametrize('fault', ['disabled','wrong_flag','open_group','model','command','mcp','call','guard','listen'])
def test_hermes_opt_in_does_not_open_other_roles_or_effects(hermes,monkeypatch,fault):
    file,cfg,profile,manifest,key,persist = hermes
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    if fault=='disabled': cfg['environment']['NETCLAW_R17_NAMED_EXECUTION']='0'
    if fault=='wrong_flag': cfg['environment']['NETCLAW_R17_NAMED_EXECUTION']='true'
    if fault=='open_group':
        manifest.pop('identity_policy')
        write(Path(cfg['home'])/'manifest.json', sign_manifest(manifest,key))
    if fault=='model': profile['catalog']['model_profiles'][0]['runtime_kind']='openclaw'
    if fault=='command': profile['catalog']['tools'][0]['tool']='configure'
    if fault=='mcp': profile['runtime']['profiles'][0]['runtime']['mcp']['kind']='netbox'
    if fault=='call': profile['catalog']['tools'][0]['arguments']={'cidr':'198.51.100.0/24'}
    if fault=='guard': profile['runtime']['profiles'][0]['runtime']['guard_token_env']='NETCLAW_RUNTIME'
    if fault=='listen': cfg['environment']['N2N_EDGE_WS_PORT']='54871'
    persist()
    with pytest.raises(role.RoleRefused):
        role.validate(file)
