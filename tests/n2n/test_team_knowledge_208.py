from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import uuid

import pytest

from bgp.federation import team_knowledge as knowledge, team_knowledge_facts as facts
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority, write_private
from test_ha_group_identity_202 import cluster, ENGINEER, OWNER
from bgp.federation.protected_service import account_request
from attestors_209 import second_manager

PLACEMENT = 'a' * 64
BODY = 'b' * 64


@pytest.fixture(params=['standalone', 'group'])
def team(request, tmp_path, monkeypatch):
    if request.param == 'group':
        store, _, group, _ = cluster()
        first, second = group[:2]
        ingress = [node.installation_id for node in (first, second)]
    else:
        first = second = OwnerAuthority(tmp_path / 'authority', str(uuid.uuid4()), clock_ms=lambda: 1000000)
        ingress = [first.installation_id] * 2
        store = None
    a = first.local
    a.bootstrap('root', 'Manager', OWNER)
    root = a.authenticate('root', OWNER)['cookie']
    a.resource_policy(root, {'action': 'seed', 'revision': 0})
    accounts, rules = {}, []

    def binding(subject, role, actions, scope=None, effect='allow'):
        return {
            'subject': {'account': subject},
            'role': role,
            'actions': actions,
            'scope': scope or {'other': '*'},
            'effect': effect,
            'from_ms': 0,
            'until_ms': 2**53 - 1,
        }

    for name, role, actions in [
        ('author', 'Engineer', ['prepare', 'read', 'diagnose']),
        ('reviewer', 'Approver', ['approve']),
        ('alias', 'Approver', ['approve']),
        ('manager', 'Administrator', ['approve']),
        ('viewer', 'Viewer', ['read', 'diagnose']),
        ('outsider', 'Viewer', ['read']),
    ]:
        sid = a.administer(root, 'add', name=name, display='Same Name', password=ENGINEER)['subject']
        rules.append(
            binding(sid, role, actions, {'site': ['foreign'], 'other': '*'} if name == 'outsider' else None)
        )
        auth = second if name in ('reviewer', 'alias', 'manager') else first
        session = auth.local.authenticate(name, ENGINEER)
        accounts[name] = session
    a.resource_policy(root, {'action': 'replace', 'revision': 1, 'bindings': rules})
    # FR-031 (BDR-07): approvers are vouched for by a different manager than authors.
    vouch = second_manager(a, root, OWNER)
    person = str(uuid.uuid4())
    for name in ('author', 'alias', 'reviewer', 'manager'):
        a.attest_person(vouch if name in ('reviewer', 'manager') else root, name,
                        person if name in ('author', 'alias') else str(uuid.uuid4()))
    state = tmp_path / 'state'
    write_private(
        state / 'team-knowledge.json',
        {'schema': 1, 'collection': knowledge.COLLECTION, 'placement': PLACEMENT},
    )
    services = [
        SimpleNamespace(
            owner=node,
            named_state_dir=state,
            role='border',
            open_lab=False,
            identity={'installation_id': border},
        )
        for node, border in zip((first, second), ingress)
    ]
    data = {'site': 'site-a', 'fingerprint': 'e' * 64, 'matches': True, 'inventory': 'v1'}

    def classify(service, profile):
        assert profile == 'ise-auth-case'
        return [
            {
                'device': ['netbox/device-32'],
                'site': [data['site']],
                'member': ['ise-member'],
                'tag': [],
                'device_group': [],
                'device_role': ['ise'],
                'border': [service.identity['installation_id']],
                'integration': ['ise'],
                'tool': ['ise-authentication-observation'],
            }
        ]

    def resolve(service, profile, authorize, include_inventory=False):
        rows = classify(service, profile)
        authorize(rows)
        return rows, data['fingerprint'], data['matches'], data['inventory']

    monkeypatch.setattr(
        facts, 'classify_version', lambda service, profile: (classify(service, profile), data['inventory'])
    )
    monkeypatch.setattr(facts, 'resolve', resolve)

    def call(name, op, **args):
        session = accounts[name]
        service = services[int(name in ('reviewer', 'alias', 'manager'))]
        return knowledge.handle(
            service,
            {
                'cookie': session['cookie'],
                'csrf_token': session['csrf_token'],
                'request': dict(
                    {'op': op, 'collection': knowledge.COLLECTION, 'placement': PLACEMENT}, **args
                ),
            },
        )

    def confirm(profile='', previous=None):
        preview = call('author', 'preview', profile=profile)
        req = {
            'id': str(uuid.uuid4()),
            'digest': BODY,
            'profile': profile,
            'baseline': preview['baseline'],
            'supersedes': previous,
        }
        assert call('author', 'confirm', **req)['state'] == 'pending'
        return {k: req[k] for k in ('id', 'digest')}

    return SimpleNamespace(
        call=call,
        confirm=confirm,
        data=data,
        accounts=accounts,
        rules=rules,
        root=root,
        local=a,
        services=services,
        binding=binding,
        store=store,
        author_person=person,
    )


def test_approval_requires_exact_digest_open_independent_person_and_role(team):
    t = team
    ref = t.confirm()
    assert t.call('viewer', 'list') == {'entries': []}
    for user in ('author', 'viewer', 'alias', 'manager', 'outsider'):
        assert t.call(user, 'inbox') == {'entries': []}
        with pytest.raises(ProtectedError):
            t.call(user, 'inspect', **ref)
    assert t.call('reviewer', 'inbox')['entries'][0]['id'] == ref['id']
    with pytest.raises(ProtectedError, match='knowledge_review_required'):
        t.call('reviewer', 'decide', **ref, decision='approve')
    with pytest.raises(ProtectedError, match='knowledge_not_found'):
        t.call('reviewer', 'inspect', id=ref['id'], digest='f' * 64)
    preview = t.call('reviewer', 'inspect', **ref)
    assert preview['state'] == 'pending' and preview['stale'] is None and not preview['canExport']
    assert preview['evidenceKind'] == 'historical'
    decide = lambda: t.call('reviewer', 'decide', **ref, decision='approve')
    assert decide() == decide() == {'id': ref['id'], 'state': 'approved'}
    assert t.call('viewer', 'inspect', **ref)['reviewer'] == t.accounts['reviewer']['principal']['subject']
    assert t.call('outsider', 'list') == {'entries': []}
    assert t.call('viewer', 'verify', **ref)['verified'] is False
    assert t.call('viewer', 'list')['entries'][0]['author'] == t.accounts['author']['principal']['subject']


def test_supersession_and_rejection_never_leak_pending(team):
    t = team
    old = t.confirm('ise-auth-case')
    t.call('reviewer', 'inspect', **old)
    t.call('reviewer', 'decide', **old, decision='approve')
    rejected = t.confirm('ise-auth-case', old['id'])
    t.call('reviewer', 'inspect', **rejected)
    t.call('reviewer', 'decide', **rejected, decision='reject')
    assert [r['id'] for r in t.call('viewer', 'list')['entries']] == [old['id']]
    successors = [t.confirm('ise-auth-case', old['id']) for _ in range(2)]
    for ref in successors:
        t.call('reviewer', 'inspect', **ref)

    def decide(ref):
        try:
            return t.call('reviewer', 'decide', **ref, decision='approve')['state']
        except ProtectedError:
            return 'refused'

    with ThreadPoolExecutor(2) as pool:
        assert set(pool.map(decide, successors)) == {'approved', 'refused'}
    listed = t.call('viewer', 'list')['entries']
    assert [p['state'] for p in listed] == ['superseded', 'approved']
    with pytest.raises(ProtectedError):
        t.call('viewer', 'verify', **old)
    assert t.call('viewer', 'inspect', id=listed[1]['id'], digest=BODY)['supersedes'] == old['id']


def test_current_grants_classification_and_sticky_freshness(team, monkeypatch):
    t = team
    # The fixture clock is frozen; the per-entry verify spacing (spec 209 FR-024) is tested elsewhere.
    monkeypatch.setattr(knowledge, 'VERIFY_ENTRY_MS', 0)
    ref = t.confirm('ise-auth-case')
    t.call('reviewer', 'inspect', **ref)
    t.call('reviewer', 'decide', **ref, decision='approve')
    assert t.call('viewer', 'verify', **ref)['verified']
    assert t.call('viewer', 'verify', **ref)['evidenceKind'] == 'ise-authentication'
    t.data['fingerprint'] = 'c' * 64
    assert t.call('viewer', 'verify', **ref)['stale']
    t.data['fingerprint'] = 'e' * 64
    # BDR-28: a stale verification is recorded for that verification, not flipped on the shared row.
    assert not t.call('viewer', 'list')['entries'][0]['stale']
    assert t.call('viewer', 'verify', **ref)['verified']
    assert not t.call('viewer', 'list')['entries'][0]['stale']
    t.data['inventory'] = 'v2'
    assert t.call('viewer', 'list')['entries'][0]['stale']
    t.data['site'] = 'site-b'
    assert t.call('viewer', 'list')['entries'][0]['stale']
    rule = t.binding(
        t.accounts['viewer']['principal']['subject'],
        'Viewer',
        ['read'],
        {'site': ['site-b'], 'other': '*'},
        'deny',
    )
    t.local.resource_policy(t.root, {'action': 'replace', 'revision': 4, 'bindings': [*t.rules, rule]})
    assert t.call('viewer', 'list') == {'entries': []}
    with pytest.raises(ProtectedError):
        t.call('viewer', 'inspect', **ref)


def test_open_review_is_fenced_by_revoke_placement_and_quorum(team):
    t = team
    ref = t.confirm()
    t.call('reviewer', 'inspect', **ref)
    wrong = dict(ref, placement='f' * 64)
    with pytest.raises(ProtectedError, match='team_placement_refused'):
        t.call('reviewer', 'inspect', **wrong)
    sid = t.accounts['author']['principal']['subject']
    t.local.resource_policy(
        t.root,
        {
            'action': 'replace',
            'revision': 4,
            'bindings': [b for b in t.rules if b['subject'] != {'account': sid}],
        },
    )
    with pytest.raises(ProtectedError):
        t.call('reviewer', 'decide', **ref, decision='approve')
    assert t.call('reviewer', 'inbox') == {'entries': []}
    if t.store:
        t.store.available = False
        with pytest.raises(ProtectedError):
            t.call('viewer', 'list')


def test_export_requires_published_pointer_and_scoped_read_and_administer(team):
    t = team
    ref = t.confirm()
    sid = t.accounts['manager']['principal']['subject']
    administration = t.binding(
        sid, 'Administrator', ['read', 'administer'], {'integration': [knowledge.COLLECTION], 'other': '*'}
    )
    t.local.resource_policy(
        t.root, {'action': 'replace', 'revision': 4, 'bindings': [*t.rules, administration]}
    )
    with pytest.raises(ProtectedError):
        t.call('manager', 'export', **ref)
    t.call('reviewer', 'inspect', **ref)
    t.call('reviewer', 'decide', **ref, decision='approve')
    with pytest.raises(ProtectedError):
        t.call('viewer', 'export', **ref)
    assert t.call('manager', 'list')['entries'][0]['canExport']
    assert not t.call('viewer', 'list')['entries'][0]['canExport']
    assert t.call('manager', 'export', **ref)['state'] == 'approved'


def test_local_consent_survives_logout_but_requires_active_attested_account(team):
    t = team
    one, two = t.confirm(), t.confirm()
    session = t.accounts['author']
    t.services[0].owner.logout(session['cookie'], session['csrf_token'])
    assert len(t.call('reviewer', 'inbox')['entries']) == 2
    t.call('reviewer', 'inspect', **one)
    assert t.call('reviewer', 'decide', **one, decision='approve')['state'] == 'approved'
    t.call('reviewer', 'inspect', **two)
    t.local.administer(t.root, 'disable', name='author')
    with pytest.raises(ProtectedError):
        t.call('reviewer', 'decide', **two, decision='approve')


def test_directory_backed_consent_never_downgrades_to_a_password_grant(team):
    t = team
    first = t.services[0].owner
    current = first.session(t.root)
    issuer = 'https://synthetic.issuer'
    subject = 'synthetic-team-author'
    account_request(
        first,
        'owner.sso_link',
        dict(
            cookie=t.root,
            csrf_token=current['csrf_token'],
            action='link',
            name='author',
            issuer=issuer,
            subject=subject,
        ),
    )
    # Linking invalidates person enrollment; the manager independently attests the linked account again.
    t.local.attest_person(t.root, 'author', t.author_person)
    proof = dict(
        issuer=issuer,
        subject=subject,
        display_name='Same Name',
        jit=False,
        client_id='synthetic-registration',
        proof_issued_at_ms=1000000,
        fresh_until_ms=1000000 + 300000,
        entitlements=[{'kind': 'group', 'id': 'engineers', 'present': True}],
    )
    sso = account_request(first, 'owner.sso_login', proof)
    t.accounts['author'] = sso
    ref = t.confirm()
    t.call('reviewer', 'inspect', **ref)
    first.logout(sso['cookie'], sso['csrf_token'])
    with pytest.raises(ProtectedError):
        t.call('reviewer', 'decide', **ref, decision='approve')

    # Spec 209 D-9: a linked account signs in with its password only through an explicit fallback.
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        first.local.authenticate('author', ENGINEER)
    t.local.administer(t.root, 'allow-password-fallback', name='author')
    t.accounts['author'] = first.local.authenticate('author', ENGINEER)
    submission = dict(ref, profile='', baseline='', supersedes=None)
    with pytest.raises(ProtectedError, match='requester_changed'):
        t.call('author', 'confirm', **submission)
    t.accounts['author'] = account_request(first, 'owner.sso_login', proof)
    assert t.call('author', 'confirm', **submission)['state'] == 'pending'
    with pytest.raises(ProtectedError, match='knowledge_review_required'):
        t.call('reviewer', 'decide', **ref, decision='approve')
    t.call('reviewer', 'inspect', **ref)
    assert t.call('reviewer', 'decide', **ref, decision='approve')['state'] == 'approved'


def test_supersession_after_device_moves_preserves_predecessor_scope(team):
    t = team
    old = t.confirm('ise-auth-case')
    t.call('reviewer', 'inspect', **old)
    t.call('reviewer', 'decide', **old, decision='approve')
    t.data['site'] = 'site-b'
    successor = t.confirm('ise-auth-case', old['id'])
    t.call('reviewer', 'inspect', **successor)
    t.call('reviewer', 'decide', **successor, decision='approve')
    sid = t.accounts['viewer']['principal']['subject']
    limited = [r for r in t.rules if r['subject'] != {'account': sid}]
    limited.append(t.binding(sid, 'Viewer', ['read'], {'site': ['site-b'], 'other': '*'}))
    t.local.resource_policy(t.root, {'action': 'replace', 'revision': 4, 'bindings': limited})
    assert t.call('viewer', 'list') == {'entries': []}
    with pytest.raises(ProtectedError):
        t.call('viewer', 'inspect', **successor)


def test_read_revoked_between_inventory_and_delivery_returns_no_entries(team, monkeypatch):
    t = team
    ref = t.confirm('ise-auth-case')
    t.call('reviewer', 'inspect', **ref)
    t.call('reviewer', 'decide', **ref, decision='approve')
    original = facts.classify_version

    def revoked(service, profile):
        result = original(service, profile)
        sid = t.accounts['viewer']['principal']['subject']
        t.local.resource_policy(
            t.root,
            {
                'action': 'replace',
                'revision': 4,
                'bindings': [r for r in t.rules if r['subject'] != {'account': sid}],
            },
        )
        return result

    monkeypatch.setattr(facts, 'classify_version', revoked)
    with pytest.raises(ProtectedError, match='knowledge_listing_changed'):
        t.call('viewer', 'list')
    assert t.call('viewer', 'list') == {'entries': []}
