"""Spec 209 T017 / A-04 (D-8), BDR-29: the legacy R14 path in named mode.

- Once named accounts are on, catalog, prepare, combined prepare and approve are
  refused with `named_review_required` and no row is written.
- Existing rows stay readable: status, reconcile, deny and revoke still work.
- Single-owner (not named) Borders keep the R14 path.
- An approval issued before the upgrade never takes effect.
- HA parity: a human context never enters federation (`human_execution_unavailable`).
- `owner.features` reveals only `named` without a session.
"""
import asyncio
import secrets
from types import SimpleNamespace

import pytest
from protected_support_171 import OperationPair, module

Error = module('protected_contract').ProtectedError
service = module('protected_service')


def rows(pair):
    with pair.border.store.connection() as conn:
        return conn.execute("SELECT count(*) FROM protected_operation WHERE side='border'").fetchone()[0]


def context(login):
    return {key: login[key] for key in ('principal', 'auth_generation', 'session_hash')}


def go_named(pair):
    """Claim the existing owner as a named account, which turns named mode on."""
    password = secrets.token_urlsafe()
    claimed = pair.owner.local.bootstrap('owner', 'Owner', password, pair.owner.ticket())
    assert claimed == pair.principal
    login = pair.owner.local.authenticate('owner', password)
    pair.auth = context(login)
    return login


def test_named_mode_refuses_new_legacy_work_and_writes_nothing(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        try:
            go_named(pair)
            with pytest.raises(Error, match='named_review_required') as refused:
                await pair.border.catalog({'auth_context': pair.auth})
            assert refused.value.status == 403
            with pytest.raises(Error, match='named_review_required'):
                await pair.border.prepare({'auth_context': pair.auth, 'client_nonce': 'n', 'catalog_revision': 'r',
                                           'member_id': pair.template['member']['member_id'],
                                           'model_profile_id': pair.template['model_profile']['profile_id'],
                                           'tool': pair.template['tool_call']['tool'],
                                           'arguments': pair.template['tool_call']['arguments']})
            with pytest.raises(Error, match='named_review_required'):
                await pair.border.combined_prepare({'auth_context': pair.auth, 'client_nonce': 'c', 'children': []})
            assert rows(pair) == 0 and pair.executor_calls == 0
        finally:
            await pair.border.close()
    asyncio.run(run())


def test_existing_rows_stay_readable_and_can_be_denied_or_revoked(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        try:
            pending, other = await pair.prepare(), await pair.prepare(nonce='second')
            go_named(pair)
            found = await pair.border.status({'auth_context': pair.auth, 'operation_id': pending['operation_id']})
            assert found['review_digest'] == pending['review_digest']
            assert (await pair.reconcile(pending['operation_id']))['state'] == 'review_pending'
            with pytest.raises(Error, match='named_review_required'):
                await pair.decide(pending)
            assert pair.border.store.get('border', pending['operation_id'])['state'] == 'review_pending'
            assert (await pair.decide(pending, 'deny'))['state'] == 'refused'
            revoked = await pair.border.revoke({'auth_context': pair.auth, 'operation_id': other['operation_id']})
            assert revoked['operation_id'] == other['operation_id']
            assert rows(pair) == 2 and pair.executor_calls == 0
        finally:
            await pair.border.close()
    asyncio.run(run())


def test_single_owner_mode_keeps_the_legacy_path(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        try:
            prepared = await pair.prepare()
            await pair.decide(prepared)
            await pair.drain()
            assert (await pair.reconcile(prepared['operation_id']))['state'] == 'completed'
            assert pair.executor_calls == 1
        finally:
            await pair.border.close()
    asyncio.run(run())


def test_an_approval_issued_before_the_upgrade_fails_at_effect_time(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        try:
            prepared = await pair.prepare()
            row = pair.border.store.get('border', prepared['operation_id'])
            authorize = pair.border.effect_authorize
            calls = []

            async def upgrade_first(channel, params):
                # The owner turns on named accounts after approving, before the member asks.
                if not calls:
                    go_named(pair)
                calls.append(params['operation_id'])
                return await authorize(channel, params)
            pair.border.effect_authorize = upgrade_first
            await pair.decide(prepared)
            await pair.drain()
            assert calls == [row['operation_id']]
            assert pair.effects == []  # the executor started, but the effect gate refused
            assert pair.border.store.get('border', prepared['operation_id'])['state'] != 'completed'
        finally:
            await pair.border.close()
    asyncio.run(run())


def test_owner_authority_effect_and_binding_refuse_in_named_mode(tmp_path):
    pair = OperationPair(tmp_path)
    login = go_named(pair)
    with pytest.raises(Error, match='named_review_required'):
        pair.owner.bind_approval(context(login), 'a' * 64)
    with pytest.raises(Error, match='named_review_required'), pair.owner.effect_authority('a' * 64):
        pass
    asyncio.run(pair.border.close())


def test_ha_human_context_never_enters_federation():
    border = module('ha.border')
    ops = SimpleNamespace(open_lab=False)
    check = lambda params: border.ClusterBorderOperations._check_work_context(ops, params)
    for context_value in ({'principal': {'issuer': 'local', 'subject': 's'}}, {'access_mode': 'owner'}, None):
        with pytest.raises(Error, match='human_execution_unavailable') as refused:
            check({'auth_context': context_value})
        assert refused.value.status == 403
    check({'auth_context': {'access_mode': 'cluster-device-proof'}})


# ---- owner.features (BDR-29) -------------------------------------------------------

def test_features_reveal_only_named_without_a_session(tmp_path, monkeypatch):
    pair = OperationPair(tmp_path)
    owner = pair.owner
    assert service.account_request(owner, 'owner.features', {}) == {'named': False}
    login = go_named(pair)
    monkeypatch.setattr(module('policy_management'), 'read_local', lambda _db: {'fixture': True})
    assert service.account_request(owner, 'owner.features', {}) == {'named': True}
    assert service.account_request(owner, 'owner.features', {'cookie': 'F' * 43}) == {'named': True}
    signed_in = service.account_request(owner, 'owner.features', {'cookie': login['cookie']})
    assert signed_in == {'named': True, 'resourceAuthorization': True}
    monkeypatch.setattr(module('policy_management'), 'read_local', lambda _db: None)
    assert service.account_request(owner, 'owner.features', {'cookie': login['cookie']}) == {'named': True}
    with pytest.raises(Error):
        service.account_request(owner, 'owner.features', {'cookie': login['cookie'], 'extra': 1})
    asyncio.run(pair.border.close())
