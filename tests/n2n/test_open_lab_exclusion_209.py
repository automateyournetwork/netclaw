"""Spec 209 T015 / A-02, FR-005: open-lab is exclusive, opt-in for execution, and visible.

- Open-lab cannot start beside any owner, named or SSO identity store
  (standalone factory, HA factory, deployment validator).
- Without `protected_execution:'read-only'`, prepare and approve are refused and
  no row is written; with it, only READ_ONLY_TOOLS may run, and removing the
  opt-in stops a pending approval.
- Posture is DEGRADED; delegation is allowed but flagged, refused under strict-all.
"""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from protected_support_171 import OperationPair, module
from test_protected_role_172 import (  # noqa: F401  (pytest fixture)
    role,
    selected,
    write,
)

ProtectedError = module('protected_contract').ProtectedError
access = module('protected_access')


def lab(pair, read_only):
    pair.border.owner = access.OpenLabAccess(pair.border.identity['installation_id'], read_only_execution=read_only)
    pair.auth = {'access_mode': 'open-lab', 'installation_id': pair.border.identity['installation_id']}
    pair.owner.authorize = lambda *_: pytest.fail('owner authority must not be used')


def rows(pair):
    with pair.border.store.connection() as conn:
        return conn.execute("SELECT count(*) FROM protected_operation WHERE side='border'").fetchone()[0]


@pytest.mark.parametrize('value,valid', [
    ({'mode': 'open-lab'}, True),
    ({'mode': 'open-lab', 'protected_execution': 'read-only'}, True),
    ({'mode': 'open-lab', 'protected_execution': 'read-write'}, False),
    ({'mode': 'open-lab', 'protected_execution': True}, False),
    ({'mode': 'open-lab', 'protected_execution': 'read-only', 'extra': 1}, False),
    ({'mode': 'named-local', 'protected_execution': 'read-only'}, False),
    ({'protected_execution': 'read-only'}, False),
])
def test_access_validation(value, valid):
    if valid:
        assert access.validate_access(value) == value
    else:
        with pytest.raises(ProtectedError):
            access.validate_access(value)


def test_without_the_opt_in_prepare_is_refused_and_nothing_is_written(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        lab(pair, read_only=False)
        with pytest.raises(ProtectedError, match='open_lab_execution_disabled'):
            await pair.prepare()
        with pytest.raises(ProtectedError, match='open_lab_execution_disabled'):
            await pair.border.combined_prepare({'auth_context': pair.auth, 'client_nonce': 'n', 'children': []})
        assert rows(pair) == 0 and pair.executor_calls == 0
    asyncio.run(run())


def test_with_the_opt_in_only_read_only_tools_run(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        lab(pair, read_only=True)
        params = {'auth_context': pair.auth, 'client_nonce': 'write-attempt', 'catalog_revision': 'r',
                  'member_id': 'm', 'model_profile_id': 'p', 'tool': 'pyats_configure_device', 'arguments': {}}
        with pytest.raises(ProtectedError, match='open_lab_tool_refused'):
            await pair.border.prepare(params)
        assert rows(pair) == 0
        prepared = await pair.prepare()
        assert prepared['review']['tool_call']['tool'] in module('protected_contract').READ_ONLY_TOOLS
        await pair.decide(prepared)
        await pair.drain()
        assert (await pair.reconcile(prepared['operation_id']))['state'] == 'completed'
    asyncio.run(run())


def test_removing_the_opt_in_stops_a_pending_approval_but_not_a_denial(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        lab(pair, read_only=True)
        first = await pair.prepare()
        pair.border.owner.read_only_execution = False
        with pytest.raises(ProtectedError, match='open_lab_execution_disabled'):
            await pair.decide(first)
        denied = await pair.decide(first, 'deny')
        assert denied['state'] == 'refused' and pair.executor_calls == 0
    asyncio.run(run())


def test_read_only_tools_are_a_fixed_source_constant():
    tools = module('protected_contract').READ_ONLY_TOOLS
    assert isinstance(tools, frozenset)
    assert tools == {'pyats_run_show_command', 'netbox_get_object_by_id', 'subnet_calculator', 'subnet_calculator_v6'}


# ---- exclusion ------------------------------------------------------------------

def _factory_service(pair, tmp_path, access_value):
    svc = module('protected_service')
    state = tmp_path / 'lab-state'; state.mkdir(mode=0o700)
    identity = pair.template['border']
    cfg = {'schemaVersion': 1, 'role': 'border', 'identity': identity, 'access': access_value}
    svc.write_private(state / 'protected-profile.json', json.dumps(cfg).encode())
    svc.write_private(state / 'protected-operator.env', ('NETCLAW_PROTECTED_OPERATOR_TOKEN=' + 'x' * 43).encode())
    risk = SimpleNamespace(is_border=lambda: True,
        hub_credential=lambda: (pair.border_signer['cert_pem'], pair.border_signer['key_pem']),
        get_risk=lambda: {'risk_name': identity['identity'].removesuffix('/border')}, list_members=list)
    return svc, state, SimpleNamespace(runtime=SimpleNamespace(installation=identity['installation_id'], state=state),
        risk=risk, manager=pair.managers['border'], audit=SimpleNamespace(protected=lambda *a, **kw: 'fixture'),
        member_channels={}, border_channel=None)


def test_open_lab_factory_refuses_an_existing_identity_store(tmp_path):
    pair = OperationPair(tmp_path)
    svc, state, service = _factory_service(pair, tmp_path, {'mode': 'open-lab', 'protected_execution': 'read-only'})
    (state / 'protected-owner.sqlite').write_bytes(b'')
    with pytest.raises(ProtectedError, match='open_lab_conflict'):
        svc.from_service(service)
    (state / 'protected-owner.sqlite').unlink()
    op = svc.from_service(service)
    assert op.open_lab and op.owner.read_only_execution is True
    asyncio.run(op.close())


def test_open_lab_without_opt_in_builds_a_non_executing_lab(tmp_path):
    pair = OperationPair(tmp_path)
    svc, _state, service = _factory_service(pair, tmp_path, {'mode': 'open-lab'})
    op = svc.from_service(service)
    assert op.open_lab and op.owner.read_only_execution is False
    asyncio.run(op.close())


def test_deployment_validator_refuses_open_lab_beside_an_identity_store(selected):  # noqa: F811
    file, cfg = selected
    profile = Path(cfg['home']) / 'netclaw-federation/protected-profile.json'
    data = json.loads(profile.read_bytes())
    data['access'] = {'mode': 'open-lab', 'protected_execution': 'read-only'}
    cfg['profile_sha256'] = write(profile, data); write(file, cfg)
    assert role.validate(file)[0] == cfg
    database = Path(cfg['home']) / 'netclaw-federation/protected-owner.sqlite'
    database.write_bytes(b'')
    with pytest.raises(role.RoleRefused, match='open_lab_conflict'):
        role.validate(file)


# ---- HA -------------------------------------------------------------------------

def test_ha_group_policy_accepts_the_opt_in_only_for_open_lab():
    factory = module('ha.factory')
    open_manifest = SimpleNamespace(value={})
    named_manifest = SimpleNamespace(value={'identity_policy': 'named-local-v1'})
    factory.check_group_policy({'access': {'mode': 'open-lab'}}, open_manifest)
    factory.check_group_policy({'access': {'mode': 'open-lab', 'protected_execution': 'read-only'}}, open_manifest)
    factory.check_group_policy({'access': {'mode': 'named-local'}}, named_manifest)
    for profile, manifest in (({'access': {'mode': 'named-local', 'protected_execution': 'read-only'}}, named_manifest),
                              ({'access': {'mode': 'open-lab', 'protected_execution': 'read-only'}}, named_manifest),
                              ({'access': {'mode': 'open-lab', 'protected_execution': 'all'}}, open_manifest)):
        with pytest.raises(module('ha.config').HAError, match='ha_access_unqualified'):
            factory.check_group_policy(profile, manifest)


def test_ha_open_lab_execution_gate():
    border = module('ha.border')
    ops = SimpleNamespace(open_lab=True, lab_read_only=False)
    check = lambda action, params: border.ClusterBorderOperations._check_lab_execution(ops, action, params)
    for action, params in (('prepare', {'tool': 'subnet_calculator'}), ('combined_prepare', {}),
                           ('decision', {'decision': 'approve'})):
        with pytest.raises(ProtectedError, match='open_lab_execution_disabled'):
            check(action, params)
    check('decision', {'decision': 'deny'})
    check('status', {})
    ops.lab_read_only = True
    check('prepare', {'tool': 'subnet_calculator'})
    check('decision', {'decision': 'approve'})
    with pytest.raises(ProtectedError, match='open_lab_tool_refused'):
        check('prepare', {'tool': 'pyats_configure_device'})
    ops.open_lab = False
    ops.lab_read_only = False
    check('prepare', {'tool': 'anything'})  # named HA: R17 gates apply instead


# ---- posture ----------------------------------------------------------------------

def test_open_lab_delegation_is_flagged_and_refused_under_strict_all():
    posture = module('posture')
    state = {'mode': 'production', 'missing': ['authenticated-access'],
             'controls': [{'name': 'authenticated-access', 'kind': 'identity'}]}
    decision = posture.posture_ok_for_delegation(state)
    assert decision['allow'] and decision['enforcement'] == 'unauthenticated-lab'
    strict = posture.posture_ok_for_delegation(state, strict_all=True)
    assert not strict['allow'] and strict['refused_control'] == 'authenticated-access'
    state['missing'].append('audit'); state['controls'].append({'name': 'audit', 'kind': 'audit'})
    assert posture.posture_ok_for_delegation(state)['enforcement'] == 'audit-degraded'
