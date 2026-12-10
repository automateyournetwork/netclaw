"""Spec 209 T044 / A-13, FR-021: one secret screen for standalone and HA recovery, display names
and the shared fixture; refused text never reaches audit; the read-only audit-secrets report."""
import json
from pathlib import Path
import uuid

import pytest

from bgp.federation import identity_policy as policy
from bgp.federation.ha.config import HAError
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from test_ha_group_identity_202 import ENGINEER, OWNER, configured

FIXTURE = json.loads((Path(__file__).resolve().parents[1] / 'fixtures' / 'secret-screen-209.json').read_text())


@pytest.mark.parametrize('case', FIXTURE['reject'], ids=lambda c: c['case'])
def test_fixture_reject(case):
    assert policy.screen(case['text'], known=FIXTURE['known']) is not None


@pytest.mark.parametrize('case', FIXTURE['accept'], ids=lambda c: c['case'])
def test_fixture_accept(case):
    assert policy.screen(case['text'], known=FIXTURE['known']) is None


def test_fixture_known_secret_only_counts_when_known():
    text = next(c['text'] for c in FIXTURE['reject'] if c['case'] == 'known_substring')
    assert policy.screen(text) is None and policy.screen(text, known=FIXTURE['known']) == 'known_secret'


def standalone(tmp_path):
    authority = OwnerAuthority(tmp_path / 'state', str(uuid.uuid4()), clock_ms=lambda: 1_000_000)
    accounts = authority.local
    accounts.bootstrap('owner', 'Owner', OWNER)
    admin = accounts.authenticate('owner', OWNER)['cookie']
    return accounts, admin


def group():
    _, _, nodes, _, owner, _ = configured()
    return nodes[0], owner['cookie'], nodes


def everything(accounts, cookie):
    return json.dumps(accounts.events(cookie, 0, 100))


@pytest.mark.parametrize('kind', ['standalone', 'group'])
def test_a_reason_carrying_the_factor_or_a_secret_is_refused_and_never_recorded(kind, tmp_path):
    if kind == 'standalone':
        accounts, admin = standalone(tmp_path)
        recover = accounts
    else:
        accounts, admin, nodes = group()
        recover = nodes[2]
    factor = accounts.administer(admin, 'enroll-custodian', name='casey')['factor']
    for reason in (f'Incident {factor}', 'password: hunter2', 'see -----BEGIN KEY', 'Bearer abc', 'x' * 43):
        with pytest.raises((ProtectedError, HAError), match='recovery_reason_required'):
            recover.open_recovery('casey', factor, reason)
    log = everything(accounts, admin)
    assert factor not in log and 'hunter2' not in log and 'BEGIN' not in log
    refused = [e for e in accounts.events(admin, 0, 100) if e['event'] == 'recovery_refused']
    assert len(refused) == 5 and all(e['actor'] == 'unknown' for e in refused)
    # A clean reason still works, and the factor is single-use.
    assert recover.open_recovery('casey', factor, 'Incident-202 IdP outage')['grant']


@pytest.mark.parametrize('kind', ['standalone', 'group'])
def test_display_names_entered_by_an_administrator_are_screened(kind, tmp_path):
    accounts, admin = standalone(tmp_path) if kind == 'standalone' else group()[:2]
    for display in ('password=hunter2', 'Bearer xyz', 'k' * 43):
        with pytest.raises((ProtectedError, HAError), match='invalid_display_name'):
            accounts.administer(admin, 'add', name='screened', display=display, password=ENGINEER)
    assert accounts.administer(admin, 'add', name='screened', display='Network Engineer', password=ENGINEER)


def test_audit_secrets_reports_pre_209_rows_without_echoing_them(tmp_path):
    accounts, admin = standalone(tmp_path)
    leaked = 'Q' * 43
    with accounts.authority.locked() as db:   # a row written before the screen existed
        accounts.event(db, 'recovery_granted', 'casey', 'restore-admin', f'Incident {leaked}')
        accounts.event(db, 'login', 'owner', '', '')
    report = policy.audit_secrets(accounts, admin)
    assert report['action'] == 'rotate-custodian' and report['scanned'] >= 2
    assert [f['event'] for f in report['findings']] == ['recovery_granted']
    assert report['findings'][0]['rule'] == 'token_shape' and leaked not in json.dumps(report)
    reader = accounts.administer(admin, 'add', name='reader', display='Reader', password=ENGINEER)
    assert reader
    cookie = accounts.authenticate('reader', ENGINEER)['cookie']
    with pytest.raises(ProtectedError, match='administrator_required'):
        policy.audit_secrets(accounts, cookie)


def test_group_audit_secrets_uses_the_same_rules():
    accounts, admin, _ = group()
    report = policy.audit_secrets(accounts, admin)
    assert report['findings'] == [] and report['action'] is None and report['scanned'] > 0
