"""Named team publication pointers. Content lives exclusively in the approved team cohort."""

import hmac
import re
from pathlib import Path

from . import named_reviews, resource_policy
from .local_accounts import digest
from .protected_contract import (
    ProtectedError,
    confirmation_method,
    decode,
    digest_field,
    encode,
    exact,
    require,
    sha256,
    uuid_field,
)
from .protected_owner import private_file
from .team_knowledge_facts import evidence_kind

COLLECTION = 'knowledge:team'
TOOL = 'team-knowledge'
ROOT = 'identity/reviews/team-knowledge/'
INDEX = ROOT + 'directory'
PUBLIC = (
    'id',
    'digest',
    'state',
    'author',
    'reviewer',
    'created',
    'reviewed',
    'devices',
    'profile',
    'baseline',
    'supersedes',
)
FIELDS = {
    'preview': 'profile',
    'confirm': 'id digest profile baseline supersedes',
    'inbox': '',
    'list': '',
    'inspect': 'id digest',
    'export': 'id digest',
    'decide': 'id digest decision',
    'verify': 'id digest',
}
DEVICE_FIELDS = ('device', 'site', 'device_role', 'device_group', 'tag', 'member')


def item(ident):
    return ROOT + 'items/' + ident


def found(ok):
    require(ok, 'knowledge_not_found', 404)


def fields(row, current_rows, inventory_revision, can_export):
    result = {name: row[name] for name in PUBLIC}
    original = team_effects(row['inventory'], row['border'])
    classified = team_effects(current_rows, row['border'])
    result['stale'] = (
        bool(
            row.get('stale')
            or row.get('inventory_revision') != inventory_revision
            or set(map(encode, original)) != set(map(encode, classified))
        )
        if row['profile']
        else None
    )
    result['canExport'] = can_export
    result['evidenceKind'] = evidence_kind(current_rows)
    return result


def grant(tx, hashed, action, effects):
    result = tx.decision(hashed, action, effects)
    found(result['allowed'])
    if action == 'approve':
        rules = [
            rule
            for rule in tx.approver_rules(hashed)
            if rule['role'] == 'Approver' or rule['effect'] == 'deny'
        ]
        found(resource_policy.permits(rules, result['subject'], [], action, effects, tx.now))
    return result


def team_effects(rows, border):
    base = {'border': [border], 'tool': [TOOL], 'integration': [COLLECTION]}
    return [dict(base, **{key: r[key] for key in DEVICE_FIELDS}) for r in rows] or [base]


def scope_union(*scopes):
    return list({encode(effect): effect for scope in scopes for effect in scope}.values())


def access_scope(row, current, border):
    # A successor's immutable projection refers to the older entry. Keep the older device
    # classifications within the successor's disclosure boundary throughout the chain.
    scopes = [team_effects(row['inventory'], border), team_effects(current, border)]
    if row.get('lineage_inventory'):
        scopes.append(team_effects(row['lineage_inventory'], border))
    return scope_union(*scopes)


def review_record(row, scope):
    return {
        'requester': row['author'],
        'request_session': row['request_session'],
        'request_person': row['request_person'],
        'request_attestor': row['request_attestor'],
        'plan': {'resources': scope},
    }


def record_event(tx, who, row, scope, event, method=None):
    head = named_reviews.audit_head(tx)
    named_reviews.append_payload(
        tx,
        {
            **({'confirmation_method': method} if method is not None else {}),
            'audience': tx.audience,
            'sequence': head['sequence'] + 1,
            'previous': head['hash'],
            'actor': who,
            'requester': row['author'],
            'approver': row['reviewer'],
            'at_ms': tx.now,
            'event': 'team_knowledge_' + event,
            'review_id': row['id'],
            'revision': row.get('consent_revision', 1),
            'digest': row['digest'],
            'action': {'confirmed': 'prepare', 'exported': 'administer'}.get(event, 'approve'),
            'resources': scope,
            'targets': [COLLECTION],
            'summary': TOOL,
            'change_ref': None,
            'state': row['state'],
        },
    )


class Request:
    def __init__(self, service, cookie, request):
        self.service, self.hashed, self.req = service, digest(cookie), request
        self.local = service.owner.local
        self.classifications = {}
        self.border = service.identity['installation_id']
        uuid_field(self.border)

    def directory(self, tx):
        catalog = tx.get(INDEX)
        if catalog is None:
            return {'placement': self.req['placement'], 'audience': tx.audience, 'revision': 0, 'entries': []}
        require(
            catalog['placement'] == self.req['placement'] and catalog['audience'] == tx.audience,
            'team_placement_refused',
            403,
        )
        return catalog

    def tx(self, work, *, keys=(), origin=None):
        def run(view):
            self.directory(view)
            view.subject(self.hashed)
            return work(view)

        return self.local._named_tx(
            self.hashed, 'team-knowledge', {'team_keys': {INDEX, *keys}, 'origin_key': origin}, run
        )

    def current(self, profile):
        if not profile:
            return [], ''
        from .team_knowledge_facts import classify_version

        if profile not in self.classifications:
            self.classifications[profile] = classify_version(self.service, profile)
        return self.classifications[profile]

    def observations(self, profile, operation):
        if not profile:
            self.tx(lambda tx: grant(tx, self.hashed, operation, team_effects([], self.border)))
            return [], '', False, ''
        from .team_knowledge_facts import resolve

        def authorize(effects):
            def check(tx):
                grant(tx, self.hashed, operation, team_effects(effects, self.border))
                grant(tx, self.hashed, 'diagnose', effects)

            self.tx(check)

        result = resolve(self.service, profile, authorize, include_inventory=True)
        authorize(result[0])
        return result

    def submit(self):
        req = self.req
        rows, baseline, matches, inventory_revision = self.observations(req['profile'], 'prepare')
        if req['profile']:
            require(bool(rows) and bool(baseline) and matches, 'knowledge_observation_unconfirmed', 409)
        scope = team_effects(rows, self.border)
        devices = sorted({r['device'][0] for r in rows})
        if req['op'] == 'preview':
            return {'devices': devices, 'baseline': baseline, 'evidenceKind': evidence_kind(rows)}
        require(baseline == req['baseline'], 'knowledge_observation_changed', 409)
        key = item(req['id'])
        previous = item(req['supersedes']) if req['supersedes'] else None

        def commit(tx):
            who = grant(tx, self.hashed, 'prepare', scope)['subject']
            if rows:
                grant(tx, self.hashed, 'diagnose', rows)
            person = tx.person(self.hashed)
            require(person, 'independent_enrollment_required', 403)
            existing = tx.get(key)
            if existing:
                found(existing['author'] == who)
                grant(tx, self.hashed, 'prepare', access_scope(existing, rows, self.border))
                require(
                    all(existing[k] == req[k] for k in ('digest', 'profile', 'baseline', 'supersedes')),
                    'knowledge_revision_changed',
                    409,
                )
                if (
                    existing['state'] == 'pending'
                    and not existing.get('consent')
                    and existing['request_session'] != self.hashed
                ):
                    # Only a newly admitted directory session can refresh directory consent. A password
                    # login must not turn expired entitlements into a durable local confirmation.
                    require(
                        existing['request_person'] == person and tx.consent_authority(self.hashed) is None,
                        'requester_changed',
                        403,
                    )
                    require(
                        existing['devices'] == devices
                        and existing['inventory_revision'] == inventory_revision,
                        'knowledge_observation_changed',
                        409,
                    )
                    updated = dict(
                        existing,
                        request_session=self.hashed,
                        request_attestor=list(tx.certifier(self.hashed)),
                        border=self.border,
                        consent_revision=existing.get('consent_revision', 1) + 1,
                    )
                    tx.put(key, updated)
                    catalog = self.directory(tx)
                    tx.put(INDEX, dict(catalog, revision=catalog['revision'] + 1))
                    record_event(tx, who, updated, scope, 'confirmed')
                return {'id': existing['id'], 'state': existing['state']}
            lineage = []
            if previous:
                prior = tx.get(previous)
                found(
                    prior
                    and prior['state'] == 'approved'
                    and prior['profile'] == req['profile']
                    and prior['devices'] == devices
                )
                grant(tx, self.hashed, 'prepare', access_scope(prior, rows, self.border))
                lineage = scope_union(prior['inventory'], prior.get('lineage_inventory', []))
            catalog = self.directory(tx)
            require(len(catalog['entries']) < 1024, 'team_knowledge_capacity', 503)
            row = {
                **{k: req[k] for k in ('id', 'digest', 'profile', 'baseline', 'supersedes')},
                'state': 'pending',
                'author': who,
                'reviewer': None,
                'created': tx.now,
                'reviewed': None,
                'devices': devices,
                'inventory': rows,
                'lineage_inventory': lineage,
                'inventory_revision': inventory_revision,
                'consent': tx.consent_authority(self.hashed),
                'border': self.border,
                'request_session': self.hashed,
                'request_person': person,
                'request_attestor': list(tx.certifier(self.hashed)),
            }
            require(len(encode(row)) <= 8192, 'knowledge_scope_too_large', 400)
            tx.put(key, row)
            tx.put(
                INDEX,
                dict(catalog, revision=catalog['revision'] + 1, entries=[*catalog['entries'], row['id']]),
            )
            record_event(tx, who, row, scope, 'confirmed')
            return {'id': row['id'], 'state': row['state']}

        return self.tx(commit, keys=[key, *([previous] if previous else [])])

    def author_grant(self, tx, row, scope):
        if row.get('consent'):
            result = tx.consent_decision(row, scope)
            found(result['allowed'])
            return result
        named_reviews.current_requester(tx, review_record(row, scope), 'prepare')
        return grant(tx, row['request_session'], 'prepare', scope)

    def reviewer(self, tx, row, rows):
        current = access_scope(row, rows, self.border)
        decision = grant(tx, self.hashed, 'approve', current)
        named_reviews.reviewer(tx, self.hashed, review_record(row, current))
        origin_scope = access_scope(row, rows, row['border'])
        origin = self.author_grant(tx, row, origin_scope)
        return decision, current, min(origin['expires_ms'], decision['expires_ms'])

    def authorized_row(self, tx, key, rows, purpose):
        row = tx.get(key)
        found(row and (purpose in ('list', 'inbox') or row['digest'] == self.req['digest']))
        pending = row['state'] == 'pending'
        if purpose in ('inbox', 'decide'):
            found(pending or purpose == 'decide' and row.get('decision_session') == self.hashed)
        elif purpose == 'list':
            found(row['state'] in ('approved', 'superseded'))
        elif purpose in ('verify', 'export'):
            found(row['state'] == 'approved')
        elif purpose == 'inspect':
            found(pending or row['state'] in ('approved', 'superseded'))
        if pending or purpose == 'decide':
            decision, scope, deadline = self.reviewer(tx, row, rows)
        else:
            scope = access_scope(row, rows, self.border)
            decision = grant(tx, self.hashed, 'read', scope)
            if purpose == 'export':
                grant(tx, self.hashed, 'administer', scope)
            deadline = decision['expires_ms']
        return row, decision, scope, deadline

    def projection(self, tx, row, scope, rows, revision):
        can_export = row['state'] == 'approved' and tx.decision(self.hashed, 'administer', scope)['allowed']
        return fields(row, rows, revision, can_export)

    def candidate(self, ident, purpose):
        key = item(ident)

        def stored(tx):
            row = tx.get(key)
            found(row)
            self.authorized_row(tx, key, row['inventory'], purpose)
            return row

        saved = self.tx(stored, keys=[key], origin=key)
        rows, revision = self.current(saved['profile'])
        return saved, rows, revision

    def listing(self):
        purpose = self.req['op']

        def snapshot(tx):
            policy, expiry = tx.query_lifetime(self.hashed)
            return (self.directory(tx), policy, tx.identity_revision()), expiry

        stamp, deadline = self.tx(snapshot)
        entries = []
        ids = stamp[0]['entries']
        # Stay inside HA's bounded snapshot, even for a federated caller with provider joins.
        # Classify an inventory profile only after permission on its original scope is established.
        for offset in range(0, len(ids), 8):
            keys = [item(ident) for ident in ids[offset : offset + 8]]

            def select(tx):
                eligible = {}
                for key in keys:
                    row = tx.get(key)
                    if row is None or (
                        (row['state'] != 'pending')
                        if purpose == 'inbox'
                        else row['state'] not in ('approved', 'superseded')
                    ):
                        continue
                    try:
                        action = 'approve' if purpose == 'inbox' else 'read'
                        scope = access_scope(row, row['inventory'], self.border)
                        grant(tx, self.hashed, action, scope)
                        if purpose == 'inbox':
                            named_reviews.reviewer(tx, self.hashed, review_record(row, scope))
                    except ProtectedError as exc:
                        if exc.status in (403, 404):
                            continue
                        raise
                    eligible[key] = row['profile']
                return eligible

            profiles = self.tx(select, keys=keys)
            classified = {key: self.current(profile) for key, profile in profiles.items()}

            def authorized(tx, selected):
                visible = []
                for key in selected:
                    rows, revision = classified[key]
                    try:
                        row, _, scope, expiry = self.authorized_row(tx, key, rows, purpose)
                    except ProtectedError as exc:
                        if exc.status in (401, 403, 404):
                            continue
                        raise
                    visible.append((self.projection(tx, row, scope, rows, revision), expiry))
                return visible

            if purpose == 'inbox':
                # Each pending author has separate account/session joins, including provider logout state.
                visible = [
                    entry
                    for key in profiles
                    for entry in self.tx(lambda tx: authorized(tx, [key]), keys=[key], origin=key)
                ]
            else:
                visible = self.tx(lambda tx: authorized(tx, profiles), keys=profiles) if profiles else []
            for projection, expiry in visible:
                entries.append(projection)
                deadline = min(deadline, expiry)

        def release(tx):
            require(stamp == snapshot(tx)[0] and tx.now < deadline, 'knowledge_listing_changed', 409)
            return {'entries': entries}

        return self.tx(release)

    def detail(self):
        req, purpose = self.req, self.req['op']
        saved, rows, revision = self.candidate(req['id'], purpose)
        key = item(saved['id'])
        seen = ROOT + 'inspections/' + saved['id']
        previous = item(saved['supersedes']) if saved['supersedes'] else None
        observation = None
        if purpose == 'verify':
            observation = self.observations(saved['profile'], 'read')
            rows = observation[0]

        def finish(tx):
            row, decision, scope, deadline = self.authorized_row(tx, key, rows, purpose)
            if purpose == 'verify':
                observed, fingerprint, matches, _ = observation
                if observed:
                    grant(tx, self.hashed, 'diagnose', observed)
                stale = bool(fingerprint and fingerprint != row['baseline'])
                verified = bool(observed and matches and fingerprint and not stale)
                prior_stale = bool(row.get('stale'))
                current_stale = stale or (prior_stale and not verified)
                if current_stale != prior_stale:
                    tx.put(key, dict(row, stale=current_stale))
                    catalog = self.directory(tx)
                    tx.put(INDEX, dict(catalog, revision=catalog['revision'] + 1))
                reason = (
                    'verified'
                    if verified
                    else 'environment_changed'
                    if stale
                    else 'condition_unobserved'
                    if observed
                    else 'historical_only'
                )
                return {
                    'verified': verified,
                    'stale': current_stale,
                    'checkedAt': tx.now,
                    'reason': reason,
                    'evidenceKind': evidence_kind(observed),
                }
            if purpose == 'export':
                record_event(tx, decision['subject'], row, scope, 'exported')
                return self.projection(tx, row, scope, rows, revision)
            if purpose == 'inspect':
                if row['state'] == 'pending':
                    inspections = {
                        session: receipt
                        for session, receipt in (tx.get(seen) or {}).items()
                        if receipt['expires'] > tx.now
                    }
                    require(
                        self.hashed in inspections or len(inspections) < 32, 'knowledge_review_capacity', 429
                    )
                    inspections[self.hashed] = {
                        'digest': row['digest'],
                        'scope': sha256(scope),
                        'revision': decision['revision'],
                        'consent_revision': row.get('consent_revision', 1),
                        'expires': min(tx.now + 300_000, deadline),
                    }
                    tx.put(seen, inspections)
                return self.projection(tx, row, scope, rows, revision)
            terminal = 'approved' if req['decision'] == 'approve' else 'rejected'
            if row['state'] != 'pending':
                require(
                    row['state'] == terminal and row.get('decision_session') == self.hashed,
                    'knowledge_review_closed',
                    409,
                )
                return {'id': row['id'], 'state': terminal}
            receipt = (tx.get(seen) or {}).get(self.hashed)
            require(
                receipt
                and receipt['digest'] == row['digest']
                and receipt['scope'] == sha256(scope)
                and receipt['revision'] == decision['revision']
                and receipt.get('consent_revision') == row.get('consent_revision', 1)
                and tx.now < receipt['expires'],
                'knowledge_review_required',
                409,
            )
            if previous and terminal == 'approved':
                prior = tx.get(previous)
                found(
                    prior
                    and prior['state'] == 'approved'
                    and prior['profile'] == row['profile']
                    and prior['devices'] == row['devices']
                )
                grant(tx, self.hashed, 'approve', access_scope(prior, rows, self.border))
                self.author_grant(tx, row, access_scope(prior, rows, row['border']))
                tx.put(previous, dict(prior, state='superseded'))
            updated = dict(
                row,
                state=terminal,
                reviewed=tx.now,
                reviewer=decision['subject'],
                decision_session=self.hashed,
            )
            tx.put(key, updated)
            tx.put(seen, {})
            catalog = self.directory(tx)
            tx.put(INDEX, dict(catalog, revision=catalog['revision'] + 1))
            record_event(tx, decision['subject'], updated, scope, terminal, self.req.get('confirmation_method'))
            return {'id': row['id'], 'state': terminal}

        return self.tx(finish, keys=[key, seen, *([previous] if previous else [])], origin=key)


def handle(service, params):
    require(
        service.role == 'border' and not service.open_lab and service.owner is not None, 'method_refused', 404
    )
    exact(params, 'cookie csrf_token request')
    cookie, csrf, req = params['cookie'], params['csrf_token'], params['request']
    state = service.owner.session(cookie)
    require(
        isinstance(csrf, str) and csrf.isascii() and hmac.compare_digest(csrf, state['csrf_token']),
        'csrf_refused',
        403,
    )
    require(
        isinstance(req, dict) and isinstance(req.get('op'), str) and req['op'] in FIELDS,
        'invalid_team_request',
    )
    op = req['op']
    if op == 'decide':
        confirmation_method(req, 'op collection placement ' + FIELDS[op])
    else:
        exact(req, 'op collection placement ' + FIELDS[op])
    require(req['collection'] == COLLECTION, 'team_placement_refused', 403)
    digest_field(req['placement'])
    try:
        cfg = decode(private_file(Path(service.named_state_dir) / 'team-knowledge.json', 2048))
    except (OSError, ValueError, TypeError):
        raise ProtectedError('team_placement_unavailable', 503) from None
    require(
        isinstance(cfg, dict)
        and type(cfg.get('schema')) is int
        and cfg == {'schema': 1, 'collection': COLLECTION, 'placement': req['placement']},
        'team_placement_refused',
        403,
    )
    if 'id' in req:
        uuid_field(req['id'])
        digest_field(req['digest'])
    if 'profile' in req:
        require(
            isinstance(req['profile'], str)
            and (not req['profile'] or re.fullmatch('[a-z][a-z0-9-]{0,63}', req['profile'])),
            'invalid_knowledge_profile',
        )
    if op == 'confirm':
        if req['baseline'] != '':
            digest_field(req['baseline'])
        if req['supersedes'] is not None:
            uuid_field(req['supersedes'])
            require(req['supersedes'] != req['id'], 'invalid_supersession')
    if op == 'decide':
        require(req['decision'] in ('approve', 'reject'), 'invalid_review_decision')
    require(service.owner.local.resource_enabled(), 'resource_authority_required', 403)
    operation = Request(service, cookie, req)
    if op in ('preview', 'confirm'):
        return operation.submit()
    if op in ('list', 'inbox'):
        return operation.listing()
    return operation.detail()
