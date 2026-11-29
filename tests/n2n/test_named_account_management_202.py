"""Account-management rules run against both protected Border identity authorities."""
from concurrent.futures import ThreadPoolExecutor
import uuid

import pytest

from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from test_ha_group_identity_202 import cluster

PASS = 'management fixture password'
OTHER = 'second fixture password'
NEW = 'new individual fixture password'


@pytest.fixture(params=('standalone', 'ha'))
def deployment(request, tmp_path):
    if request.param == 'standalone':
        owner = OwnerAuthority(tmp_path / 'state', str(uuid.uuid4()))
        return (owner, owner)
    _, _, group, _ = cluster()
    return group[:2]


def setup(deployment):
    first, second = deployment
    original = first.local.bootstrap('owner', 'Same name', PASS)
    owner = first.local.authenticate('owner', PASS)['cookie']
    peer = first.local.administer(owner, 'add', name='admin', display='Same name', password=OTHER, admin=True)
    engineer = first.local.administer(owner, 'add', name='engineer', display='Same name', password=PASS)
    return original, peer, engineer, owner, second.local.authenticate('admin', OTHER)['cookie']


def test_directory_and_credential_lifecycle(deployment):
    first, second = deployment
    original, peer, engineer, owner, admin = setup(deployment)
    accounts = second.local.list_accounts(admin)['accounts']
    assert accounts == [{'name': name, 'subject': person['subject'], 'display_name': 'Same name',
                         'admin': name != 'engineer', 'disabled': False}
                        for name, person in [('admin', peer), ('engineer', engineer), ('owner', original)]]
    user = first.local.authenticate('engineer', PASS)['cookie']
    with pytest.raises(ProtectedError, match='administrator_required'):
        first.local.list_accounts(user)
    for name in ('admin', 'missing'):
        with pytest.raises(ProtectedError, match='self_only'):
            first.local.administer(user, 'change-password', name=name, current_password=PASS, password=NEW)
    first.local.administer(owner, 'update', name='engineer', display='Customer Engineer', admin=False)
    with pytest.raises(ProtectedError, match='invalid_session'):
        first.session(user)
    user = second.local.authenticate('engineer', PASS)['cookie']
    first.local.administer(owner, 'disable', name='engineer')
    with pytest.raises(ProtectedError, match='invalid_session'):
        second.session(user)
    assert second.local.list_accounts(admin)['accounts'][1]['disabled'] is True
    second.local.administer(admin, 'enable', name='engineer')
    with pytest.raises(ProtectedError, match='invalid_session'):
        second.session(user)
    authenticated = second.local.authenticate('engineer', PASS)
    assert authenticated['principal']['subject'] == engineer['subject']
    second.local.administer(admin, 'reset-password', name='engineer', password=NEW)
    with pytest.raises(ProtectedError, match='invalid_session'):
        second.session(authenticated['cookie'])
    with pytest.raises(ProtectedError, match='login_refused'):
        first.local.authenticate('engineer', PASS)
    current = second.local.authenticate('engineer', NEW)['cookie']
    with pytest.raises(ProtectedError, match='current_password_refused'):
        second.local.administer(current, 'change-password', current_password=PASS, password=OTHER)
    second.local.administer(current, 'change-password', current_password=NEW, password=OTHER)
    with pytest.raises(ProtectedError, match='invalid_session'):
        second.session(current)
    assert first.local.authenticate('engineer', OTHER)['principal']['subject'] == engineer['subject']
    events = second.local.events(admin)
    changes = [(event['event'], event['actor'], event['target']) for event in events]
    for kind, actor in [('update', original), ('disable', original), ('enable', peer), ('reset-password', peer),
                        ('current_password_refused', engineer), ('change-password', engineer)]:
        assert (kind, actor['subject'], 'engineer') in changes
    assert all(secret not in str(events) for secret in (PASS, NEW, OTHER))


def test_admin_password_reset_cannot_capture_original_or_former_admin_subject(deployment):
    first, second = deployment
    original, _, _, owner, admin = setup(deployment)
    with pytest.raises(ProtectedError, match='credential_self_service_required'):
        second.local.administer(admin, 'reset-password', name='owner', password=NEW)
    with pytest.raises(ProtectedError, match='credential_self_service_required'):
        second.local.administer(admin, 'update', name='owner', display='Same name', admin=False, current_password=OTHER)
    with pytest.raises(ProtectedError, match='credential_self_service_required'):
        first.local.administer(owner, 'reset-password', name='admin', password=NEW)
    with pytest.raises(ProtectedError, match='current_password_required'):
        first.local.administer(owner, 'update', name='owner', display='Changed', admin=False)
    first.local.administer(owner, 'update', name='owner', display='Changed', admin=False, current_password=PASS)
    with pytest.raises(ProtectedError, match='invalid_session'):
        first.session(owner)
    with pytest.raises(ProtectedError, match='credential_self_service_required'):
        second.local.administer(admin, 'reset-password', name='owner', password=NEW)
    demoted = first.local.authenticate('owner', PASS)
    assert demoted['principal'] == dict(original, display_name='Changed', roles=['operator'])
    with pytest.raises(ProtectedError, match='last_administrator'):
        second.local.administer(admin, 'disable', name='admin')
    with pytest.raises(ProtectedError, match='last_administrator'):
        second.local.administer(admin, 'update', name='admin', display='Same name', admin=False, current_password=OTHER)
    assert second.session(admin)['principal']['roles'] == ['owner']


def test_concurrent_self_demotion_preserves_one_viable_administrator(deployment):
    first, second = deployment
    _, _, _, owner, admin = setup(deployment)
    calls = ((first, owner, 'owner', PASS), (second, admin, 'admin', OTHER))
    def attempt(args):
        instance, cookie, name, password = args
        try:
            return instance.local.administer(cookie, 'update', name=name, display='Changed', admin=False, current_password=password)
        except ProtectedError as exc:
            return exc.code
    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(attempt, calls))
    assert results.count('last_administrator') == 1 and results.count({'updated': True}) == 1
    survivors = [instance.local.authenticate(name, password)['principal']['roles'] for instance, _, name, password in calls]
    assert survivors.count(['owner']) == 1


def test_directory_limit_rolls_back_account_change(deployment, monkeypatch):
    from bgp.federation import local_accounts
    first, second = deployment
    _, _, engineer, owner, admin = setup(deployment)
    active = second.local.authenticate('engineer', PASS)
    monkeypatch.setattr(local_accounts, 'DIRECTORY_BYTES', 550)
    with pytest.raises(ProtectedError, match='identity_directory_capacity'):
        first.local.administer(owner, 'update', name='engineer', display='界' * 200, admin=True)
    assert second.session(active['cookie'])['principal'] == engineer
    assert second.local.list_accounts(admin)['accounts'][1]['admin'] is False


def test_pre_directory_group_derives_missing_names_from_confirmed_credentials_and_add_events():
    from bgp.federation.ha.identity import DIRECTORY
    store, _, group, _ = cluster()
    _, _, engineer, _, _ = setup(group[:2])
    store.rows.pop(DIRECTORY)
    for key, (record, _) in store.rows.items():
        if key.startswith('identity/accounts/'):
            record.pop('name', None)
            record.pop('was_admin', None)
    login = group[2].authenticate('owner', PASS)
    entries = group[2].list_accounts(login['cookie'])['accounts']
    assert [e['name'] for e in entries] == ['admin', 'engineer', 'owner']
    assert entries[1]['subject'] == engineer['subject']


def test_renamed_owner_retains_the_original_operation_history(tmp_path):
    import asyncio
    from protected_support_171 import OperationPair

    async def run():
        pair = OperationPair(tmp_path)
        try:
            original = await pair.prepare()
            owner = pair.owner
            claimed = owner.local.bootstrap('owner', 'Ignored during claim', PASS, owner.ticket())
            cookie = owner.local.authenticate('owner', PASS)['cookie']
            owner.local.administer(cookie, 'add', name='peer', display=claimed['display_name'], password=OTHER, admin=True)
            owner.local.administer(cookie, 'update', name='owner', display='Renamed owner', admin=True)
            session = owner.local.authenticate('owner', PASS)
            peer = owner.local.authenticate('peer', OTHER)
            def context(s):
                return {k: s[k] for k in ('principal', 'session_hash', 'auth_generation')}
            assert session['principal']['subject'] == claimed['subject'] and 'reference_subject' not in session
            operation = {'operation_id': original['operation_id']}
            found = await pair.border.status({**operation, 'auth_context': context(session)})
            assert found['review_digest'] == original['review_digest']
            with pytest.raises(ProtectedError) as refused:
                await pair.border.status({**operation, 'auth_context': context(peer)})
            assert refused.value.status == 404
        finally:
            await pair.border.close()
            await pair.member.close()
    asyncio.run(run())


def test_workspace_residency_binding_survives_distinct_border_sessions(deployment):
    first, second = deployment
    setup(deployment)
    a = first.local.authenticate('engineer', PASS)['cookie']
    other = second.local.authenticate('engineer', PASS)['cookie']
    victim = first.local.authenticate('admin', OTHER)['cookie']
    assert first.local.workspace_placement(a, 'a' * 64) == {'placement': 'a' * 64}
    assert second.local.workspace_placement(other, 'a' * 64) == {'placement': 'a' * 64}
    with pytest.raises(ProtectedError, match='workspace_residency_refused'):
        second.local.workspace_placement(other, 'b' * 64)
    assert first.local.workspace_placement(victim, 'b' * 64) == {'placement': 'b' * 64}
