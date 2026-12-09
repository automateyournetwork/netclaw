"""Named team publication pointers. Content lives exclusively in the approved team cohort."""

import hashlib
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
# Spec 209 T038 (A-12, A-14): the directory is sharded, capacity counts only active entries,
# entries expire (D-4), administrators can delete, and purged digests feed the HUD.
SHARD = ROOT + 'directory/'
PURGED = ROOT + 'purged'
# Spec 209 FR-024: verify triggers member-side integration reads, so it is rate limited per principal.
RATE = ROOT + 'rate/'
VERIFY_ENTRY_MS, VERIFY_WINDOW_MS, VERIFY_LIMIT = 60_000, 600_000, 20
SHARD_SIZE = 250
ACTIVE_LIMIT = 10_000
AUTHOR_PENDING = 16
AUTHOR_ACTIVE = 500
PURGE_WINDOW_MS = 7 * 86_400_000
PURGE_FEED_MAX = 1024
PURGE_PAGE = 512
MANY = 32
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
    'inspect_many': 'items',
    'delete': 'id digest',
    'purged': 'after',
}
DEVICE_FIELDS = ('device', 'site', 'device_role', 'device_group', 'tag', 'member')


def item(ident):
    return ROOT + 'items/' + ident


# ---- content-addressed scope storage (spec 210 T043, R20A T038 carry-over) -------------------
# An entry's device inventory, and the inventories of the entries it supersedes, are stored once
# under `scopes/<sha256>` as {'rows': [...], 'refs': n}. Entries hold `inventory_ref` and
# `lineage_refs`; readers see the same hydrated `inventory`/`lineage_inventory` as before. Legacy
# entries with inline scopes stay readable and are migrated by the retention sweep.
SCOPES = ROOT + 'scopes/'
ITEMS = ROOT + 'items/'
ROW_LIMIT = 8192
SCOPE_LIMIT = 65536
_HIDDEN = '_scope'


def scope_key(rows):
    return SCOPES + sha256(rows)


def stored_refs(raw):
    """Scope keys a stored (dehydrated) entry references."""
    if not isinstance(raw, dict) or 'inventory_ref' not in raw:
        return []
    return [SCOPES + raw['inventory_ref'], *(SCOPES + r for r in raw.get('lineage_refs', []))]


def _bump(tx, key, rows, delta):
    doc = tx.get(key)
    if doc is None:
        require(delta > 0, 'knowledge_scope_missing', 503)
        require(len(encode({'rows': rows, 'refs': 1})) <= SCOPE_LIMIT, 'knowledge_scope_too_large', 400)
        tx.put(key, {'rows': rows, 'refs': delta})
        return
    refs = doc['refs'] + delta
    if refs <= 0:
        tx.delete(key)
    else:
        tx.put(key, dict(doc, refs=refs))


def hydrate(tx, raw):
    """A stored entry as callers have always seen it: inline `inventory`/`lineage_inventory`."""
    if not isinstance(raw, dict) or 'inventory_ref' not in raw:
        return raw
    inventory = tx.get(SCOPES + raw['inventory_ref'])
    require(inventory is not None, 'knowledge_scope_missing', 503)
    lineage = [tx.get(SCOPES + r) for r in raw.get('lineage_refs', [])]
    require(all(doc is not None for doc in lineage), 'knowledge_scope_missing', 503)
    rest = {k: v for k, v in raw.items() if k not in ('inventory_ref', 'lineage_refs')}
    merged = scope_union(raw.get('lineage_inventory', []), *(doc['rows'] for doc in lineage))
    return dict(rest, inventory=inventory['rows'], lineage_inventory=merged,
                **{_HIDDEN: {'inventory_ref': raw['inventory_ref'], 'lineage_refs': raw.get('lineage_refs', []),
                             'inline_lineage': raw.get('lineage_inventory', [])}})


def dehydrate(tx, row, previous_raw):
    """Store `row`, sharing scope documents and keeping their reference counts exact."""
    meta = row.get(_HIDDEN)
    explicit = row.get('_lineage_refs')
    body = {k: v for k, v in row.items() if k not in (_HIDDEN, '_lineage_refs', 'inventory', 'lineage_inventory')}
    if meta is None and explicit is None and isinstance(previous_raw, dict) and 'inventory_ref' not in previous_raw:
        # A legacy inline entry rewritten in place stays inline until the sweep migrates it.
        return {k: v for k, v in row.items() if k != _HIDDEN}
    inventory_ref = sha256(row['inventory'])
    if explicit is not None:
        lineage_refs, inline = list(dict.fromkeys(explicit)), []
    elif meta is not None:
        lineage_refs, inline = meta['lineage_refs'], meta['inline_lineage']
    else:
        lineage_refs, inline = [], row.get('lineage_inventory', [])
    stored = dict(body, inventory_ref=inventory_ref, lineage_refs=lineage_refs,
                  **({'lineage_inventory': inline} if inline else {}))
    require(len(encode(stored)) <= ROW_LIMIT, 'knowledge_scope_too_large', 400)
    old = stored_refs(previous_raw)
    new = [SCOPES + inventory_ref, *(SCOPES + r for r in lineage_refs)]
    for key in set(old) | set(new):
        delta = new.count(key) - old.count(key)
        if delta:
            rows = row['inventory'] if key == SCOPES + inventory_ref else None
            _bump(tx, key, rows, delta)
    return stored


class ScopedTx:
    """Wraps a named-review view so team-knowledge entries are hydrated on read and their scope
    documents shared on write. Every other key passes through unchanged."""

    def __init__(self, view):
        self.__dict__['_view'] = view

    def __getattr__(self, name):
        return getattr(self._view, name)

    def __setattr__(self, name, value):
        setattr(self._view, name, value)

    def get(self, key):
        value = self._view.get(key)
        return hydrate(self._view, value) if key.startswith(ITEMS) else value

    def put(self, key, value):
        if key.startswith(ITEMS):
            value = dehydrate(self._view, value, self._view.get(key))
        self._view.put(key, value)

    def delete(self, key):
        if key.startswith(ITEMS):
            for ref in stored_refs(self._view.get(key)):
                _bump(self._view, ref, None, -1)
        self._view.delete(key)


def migrate_scope(tx, key):
    """Move one legacy inline entry to scope documents. Returns True when it changed."""
    raw = tx.get(key)
    if not isinstance(raw, dict) or 'inventory_ref' in raw or 'inventory' not in raw:
        return False
    lineage = raw.get('lineage_inventory') or []
    refs = [sha256(lineage)] if lineage else []
    for rows in ([raw['inventory']] + ([lineage] if lineage else [])):
        _bump(tx, scope_key(rows), rows, 1)
    body = {k: v for k, v in raw.items() if k not in ('inventory', 'lineage_inventory')}
    tx.put(key, dict(body, inventory_ref=sha256(raw['inventory']), lineage_refs=refs))
    return True


def legacy_scope_keys(raw):
    """Scope keys a legacy inline entry's migration writes (for HA snapshots)."""
    if not isinstance(raw, dict) or 'inventory_ref' in raw or 'inventory' not in raw:
        return []
    lineage = raw.get('lineage_inventory') or []
    return [scope_key(raw['inventory'])] + ([scope_key(lineage)] if lineage else [])


def inspection(ident):
    return ROOT + 'inspections/' + ident


def shard_key(n):
    return SHARD + str(n)


# ---- sharded directory (spec 209 T038) --------------------------------------------------------

def is_legacy(catalog):
    return 'entries' in catalog


def shard_numbers(catalog):
    if is_legacy(catalog):
        return list(range((len(catalog['entries']) + SHARD_SIZE - 1) // SHARD_SIZE))
    return list(catalog.get('shards', []))


def membership_keys(catalog, row=None):
    """Shard keys a membership change must observe: the open shard (or the target row's
    shard), plus every shard a legacy directory migrates into."""
    if is_legacy(catalog):
        return [shard_key(n) for n in shard_numbers(catalog)] + [shard_key(len(shard_numbers(catalog)))]
    if row is not None:
        if 'shard' in row:
            return [shard_key(row['shard'])]
        return [shard_key(n) for n in catalog.get('shards', []) if n < 5]   # pre-209 rows
    number = catalog.get('open', 0)
    # The open shard, and the next one in case the open shard is full.
    return [shard_key(number), shard_key(max([*catalog.get('shards', []), number]) + 1)]


def migrate(tx, catalog):
    """Move a pre-209 `entries` list into shards (legacy rows are not counted)."""
    if not is_legacy(catalog):
        return catalog
    ids = catalog['entries']
    shards = []
    for n, start in enumerate(range(0, len(ids), SHARD_SIZE)):
        tx.put(shard_key(n), {'ids': ids[start:start + SHARD_SIZE]})
        shards.append(n)
    rest = {k: v for k, v in catalog.items() if k != 'entries'}
    return dict(rest, shards=shards, open=shards[-1] if shards else 0, counts={'active': 0, 'authors': {}})


def adjust(catalog, author, pending=0, active=0):
    counts = catalog.get('counts') or {'active': 0, 'authors': {}}
    authors = dict(counts['authors'])
    mine = dict(authors.get(author) or {'pending': 0, 'active': 0})
    mine = {'pending': max(0, mine['pending'] + pending), 'active': max(0, mine['active'] + active)}
    if mine['pending'] or mine['active']:
        authors[author] = mine
    else:
        authors.pop(author, None)
    return dict(catalog, counts={'active': max(0, counts['active'] + active), 'authors': authors})


def check_capacity(catalog, author):
    counts = catalog.get('counts') or {'active': 0, 'authors': {}}
    mine = counts['authors'].get(author) or {'pending': 0, 'active': 0}
    require(counts['active'] < ACTIVE_LIMIT, 'team_knowledge_capacity', 503)
    require(mine['pending'] < AUTHOR_PENDING and mine['active'] < AUTHOR_ACTIVE, 'team_knowledge_author_quota', 429)


def add_member(tx, catalog, ident):
    catalog = migrate(tx, catalog)
    number = catalog.get('open', 0)
    shard = tx.get(shard_key(number)) or {'ids': []}
    if len(shard['ids']) >= SHARD_SIZE:
        number = max([*catalog.get('shards', []), number]) + 1
        shard = {'ids': []}
    tx.put(shard_key(number), {'ids': [*shard['ids'], ident]})
    shards = sorted({*catalog.get('shards', []), number})
    return dict(catalog, shards=shards, open=number), number


def drop_member(tx, catalog, row):
    catalog = migrate(tx, catalog)
    numbers = [row['shard']] if 'shard' in row else [n for n in catalog.get('shards', []) if n < 5]
    shards = list(catalog.get('shards', []))
    for number in numbers:
        current = tx.get(shard_key(number))
        if not current or row['id'] not in current['ids']:
            continue
        ids = [i for i in current['ids'] if i != row['id']]
        if ids or number == catalog.get('open'):
            tx.put(shard_key(number), {'ids': ids})
        else:
            tx.delete(shard_key(number))
            shards.remove(number)
    return dict(catalog, shards=shards)


def remove_entry(tx, catalog, row, reason):
    """Remove an entry, its inspection receipts and its shard row; record its digest in the
    7-day purged feed. Returns the updated directory (already written)."""
    catalog = drop_member(tx, catalog, row)
    if row.get('counted'):
        if row['state'] == 'pending':
            catalog = adjust(catalog, row['author'], pending=-1, active=-1)
        elif row['state'] == 'approved':
            catalog = adjust(catalog, row['author'], active=-1)
    tx.delete(item(row['id']))
    tx.delete(inspection(row['id']))
    feed = [e for e in (tx.get(PURGED) or []) if e['at'] > tx.now - PURGE_WINDOW_MS]
    feed.append({'id': row['id'], 'digest': row['digest'], 'at': tx.now, 'reason': reason})
    tx.put(PURGED, feed[-PURGE_FEED_MAX:])
    catalog = dict(catalog, revision=catalog['revision'] + 1)
    tx.put(INDEX, catalog)
    return catalog


def expires_at(row, days_ms):
    """D-4: when an entry expires, or None when it never does."""
    state = row.get('state')
    if state == 'pending':
        return row['created'] + days_ms
    if state in ('rejected', 'superseded'):
        return (row.get('superseded_at') or row.get('reviewed') or row['created']) + days_ms
    if state == 'approved':
        return max(row.get('reviewed') or 0, row.get('verified_at') or 0, row['created']) + days_ms
    return None


def rate_key(subject):
    return RATE + hashlib.sha256(subject.encode()).hexdigest()[:2]


def admit_verify(tx, subject, entry):
    """At most 1 verify per principal per entry per 60 s and 20 per principal per 10 min."""
    now, kept = tx.now, {}
    for who, rec in (tx.get(rate_key(subject)) or {}).items():
        times = [t for t in rec['times'] if now - t < VERIFY_WINDOW_MS]
        if times:
            kept[who] = {'times': times,
                         'entries': {e: t for e, t in rec['entries'].items() if now - t < VERIFY_ENTRY_MS}}
    rec = kept.get(subject, {'times': [], 'entries': {}})
    require(entry not in rec['entries'] and len(rec['times']) < VERIFY_LIMIT, 'verify_rate_limited', 429)
    kept[subject] = {'times': rec['times'] + [now], 'entries': dict(rec['entries'], **{entry: now})}
    tx.put(rate_key(subject), kept)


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
            'action': {'confirmed': 'prepare', 'exported': 'administer', 'deleted': 'administer', 'verified': 'read',
                       'verification_stale': 'read', 'verification_unconfirmed': 'read'}.get(event, 'approve'),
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

    def ids(self, catalog):
        """Every entry id in the directory, reading the shards in bounded transactions."""
        if is_legacy(catalog):
            return list(catalog['entries'])
        keys = [shard_key(n) for n in catalog.get('shards', [])]
        out = []
        for start in range(0, len(keys), 8):
            chunk = keys[start:start + 8]
            out += self.tx(lambda tx, chunk=chunk: [i for k in chunk for i in (tx.get(k) or {'ids': []})['ids']],
                           keys=chunk)
        return out

    def planned(self, row_key=None):
        """The directory and the shard keys a membership change will touch."""
        def read(tx):
            return self.directory(tx), tx.get(row_key) if row_key else None
        catalog, row = self.tx(read, keys=[row_key] if row_key else [])
        return catalog, membership_keys(catalog, row)

    def tx(self, work, *, keys=(), origin=None):
        def run(view):
            scoped = ScopedTx(view)
            self.directory(scoped)
            scoped.subject(self.hashed)
            return work(scoped)

        return self.local._named_tx(
            self.hashed, 'team-knowledge', {'team_keys': {INDEX, *keys}, 'origin_key': origin}, run
        )

    def current(self, profile):
        if not profile:
            return [], ''
        from .team_knowledge_facts import classify_version

        if profile not in self.classifications:
            with self.acting():
                self.classifications[profile] = classify_version(self.service, profile)
        return self.classifications[profile]

    def acting(self):
        """Spec 209 FR-023: delegated integration reads carry the requesting principal."""
        from . import resource_catalog

        return resource_catalog.acting(self.subject())

    def subject(self):
        if getattr(self, '_subject', None) is None:
            self._subject = self.tx(lambda tx: tx.subject(self.hashed))
        return self._subject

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

        with self.acting():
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
        planned, shards = self.planned()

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
            lineage, lineage_refs = [], []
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
                meta = prior.get(_HIDDEN)
                # Share the predecessor's scope documents; a legacy inline predecessor stays inline.
                lineage_refs = [meta['inventory_ref'], *meta['lineage_refs']] if meta and not meta['inline_lineage'] else None
            catalog = self.directory(tx)
            require(catalog == planned, 'team_knowledge_busy', 409)
            check_capacity(catalog, who)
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
            if lineage_refs is not None:
                row['_lineage_refs'] = lineage_refs
            catalog, number = add_member(tx, catalog, row['id'])
            row = dict(row, shard=number, counted=True)
            catalog = adjust(catalog, who, pending=1, active=1)
            tx.put(key, row)
            tx.put(INDEX, dict(catalog, revision=catalog['revision'] + 1))
            record_event(tx, who, row, scope, 'confirmed')
            return {'id': row['id'], 'state': row['state']}

        return self.tx(commit, keys=[key, scope_key(rows), *shards, *([previous] if previous else [])])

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
        if purpose == 'delete':
            scope = access_scope(row, rows, self.border)
            decision = self.decide_cached(tx, 'administer', scope)
            return row, decision, scope, decision['expires_ms']
        if pending or purpose == 'decide':
            decision, scope, deadline = self.reviewer(tx, row, rows)
        else:
            scope = access_scope(row, rows, self.border)
            decision = self.decide_cached(tx, 'read', scope)
            if purpose == 'export':
                grant(tx, self.hashed, 'administer', scope)
            deadline = decision['expires_ms']
        return row, decision, scope, deadline

    def decide_cached(self, tx, action, scope):
        """One policy evaluation per distinct scope within a request (spec 209 T038, BDR-14).
        A listing re-checks the policy revision at release, so a cached result never outlives it."""
        cache = self.__dict__.setdefault('decisions', {})
        key = (action, encode(scope))
        if key not in cache:
            cache[key] = tx.decision(self.hashed, action, scope)
        found(cache[key]['allowed'])
        return cache[key]

    def projection(self, tx, row, scope, rows, revision):
        cache = self.__dict__.setdefault('decisions', {})
        key = ('administer', encode(scope))
        if key not in cache:
            cache[key] = tx.decision(self.hashed, 'administer', scope)
        can_export = row['state'] == 'approved' and cache[key]['allowed']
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

    def listing(self, wanted=None):
        """`list`, `inbox` or (with `wanted`, id -> digest) `inspect_many`."""
        purpose = 'list' if wanted is not None else self.req['op']

        def row_purpose(row):
            # Spec 210 T026: the HUD re-checks its reviewer inbox with inspect_many, so a pending
            # row is judged by the reviewer gate (as in `inbox`) and a published row by `read`.
            return 'inbox' if wanted is not None and row['state'] == 'pending' else purpose

        def snapshot(tx):
            policy, expiry = tx.query_lifetime(self.hashed)
            return (self.directory(tx), policy, tx.identity_revision()), expiry

        stamp, deadline = self.tx(snapshot)
        entries = []
        ids = list(wanted) if wanted is not None else self.ids(stamp[0])
        ident_of = {item(ident): ident for ident in ids} if wanted is not None else {}
        # Stay inside HA's bounded snapshot, even for a federated caller with provider joins.
        # Classify an inventory profile only after permission on its original scope is established.
        step = 8 if hasattr(self.local, 'manifest') else 64
        for offset in range(0, len(ids), step):
            keys = [item(ident) for ident in ids[offset : offset + step]]

            def select(tx):
                eligible = {}
                for key in keys:
                    row = tx.get(key)
                    if row is None:
                        continue
                    kind = row_purpose(row)
                    if (row['state'] != 'pending') if kind == 'inbox' else row['state'] not in ('approved', 'superseded'):
                        continue
                    if wanted is not None and wanted[row['id']] != row['digest']:
                        continue
                    try:
                        scope = access_scope(row, row['inventory'], self.border)
                        if kind == 'inbox':
                            grant(tx, self.hashed, 'approve', scope)
                        else:
                            self.decide_cached(tx, 'read', scope)
                        if kind == 'inbox':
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
                        current = tx.get(key)
                        row, decision, scope, expiry = self.authorized_row(
                            tx, key, rows, row_purpose(current) if current else purpose)
                        if wanted is not None and row['state'] == 'pending':
                            # Spec 210 T026: as spec 208's per-row inspect did, showing a pending row to its
                            # reviewer records the inspection receipt that `decide` requires.
                            self.record_inspection(tx, row, decision, scope, expiry)
                    except ProtectedError as exc:
                        if exc.status in (401, 403, 404):
                            continue
                        raise
                    visible.append((self.projection(tx, row, scope, rows, revision), expiry))
                return visible

            if purpose == 'inbox' or wanted is not None:
                # Each pending author has separate account/session joins, including provider logout state
                # (inspect_many may hold pending rows: at most MANY keys, one transaction each).
                visible = [
                    entry
                    for key in profiles
                    for entry in self.tx(lambda tx: authorized(tx, [key]),
                                         keys=[key, *([inspection(ident_of[key])] if wanted is not None else [])],
                                         origin=key)
                ]
            else:
                visible = self.tx(lambda tx: authorized(tx, profiles), keys=profiles) if profiles else []
            for projection, expiry in visible:
                entries.append(projection)
                deadline = min(deadline, expiry)

        def release(tx):
            require(stamp == snapshot(tx)[0] and tx.now < deadline, 'knowledge_listing_changed', 409)
            if wanted is not None:
                return {'entries': entries, 'unavailable': len(wanted) - len(entries)}
            return {'entries': entries}

        return self.tx(release)

    def purged(self):
        """Digests of entries expired or deleted after `after` (7-day window, oldest first)."""
        after = self.req['after']

        def read(tx):
            feed = [{'digest': e['digest'], 'at': e['at']} for e in (tx.get(PURGED) or []) if e['at'] > after]
            page = feed[:PURGE_PAGE]
            # Never split entries sharing a timestamp: the caller resumes after the last `at`.
            page += [e for e in feed[PURGE_PAGE:] if page and e['at'] == page[-1]['at']]
            return {'purged': page, 'now': tx.now if len(page) == len(feed) else page[-1]['at']}

        return self.tx(read, keys=[PURGED])

    def delete(self):
        """Administrator removal of one entry (any state), with a named audit event."""
        req = self.req
        key = item(req['id'])
        planned, shards = self.planned(key)

        def remove(tx):
            row = tx.get(key)
            found(row and row['digest'] == req['digest'])
            catalog = self.directory(tx)
            require(catalog == planned, 'team_knowledge_busy', 409)
            _, decision, scope, _ = self.authorized_row(tx, key, row['inventory'], 'delete')
            record_event(tx, decision['subject'], row, scope, 'deleted')
            remove_entry(tx, catalog, row, 'deleted')
            return {'id': row['id'], 'deleted': True}

        return self.tx(remove, keys=[key, inspection(req['id']), PURGED, *shards])

    def record_inspection(self, tx, row, decision, scope, deadline):
        """The reviewer's receipt that `decide` requires: this session saw this digest under this policy."""
        seen = inspection(row['id'])
        inspections = {
            session: receipt
            for session, receipt in (tx.get(seen) or {}).items()
            if receipt['expires'] > tx.now
        }
        require(self.hashed in inspections or len(inspections) < 32, 'knowledge_review_capacity', 429)
        inspections[self.hashed] = {
            'digest': row['digest'],
            'scope': sha256(scope),
            'revision': decision['revision'],
            'consent_revision': row.get('consent_revision', 1),
            'expires': min(tx.now + 300_000, deadline),
        }
        tx.put(seen, inspections)

    def detail(self):
        req, purpose = self.req, self.req['op']
        if purpose == 'verify':
            subject = self.subject()
            self.tx(lambda tx: admit_verify(tx, subject, item(req['id'])), keys=[rate_key(subject)])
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
                # BDR-28: staleness belongs to this verification (audited below), not to a flag on the
                # shared row that one caller's view could flip for everyone. A legacy flag clears on success.
                current_stale = stale or (bool(row.get('stale')) and not verified)
                if verified:
                    # D-4: a successful verify keeps an approved entry from expiring.
                    tx.put(key, dict({k: v for k, v in row.items() if k != 'stale'}, verified_at=tx.now))
                reason = (
                    'verified'
                    if verified
                    else 'environment_changed'
                    if stale
                    else 'condition_unobserved'
                    if observed
                    else 'historical_only'
                )
                record_event(tx, decision['subject'], row, scope,
                             'verified' if verified else 'verification_stale' if current_stale
                             else 'verification_unconfirmed')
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
                    self.record_inspection(tx, row, decision, scope, deadline)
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
                tx.put(previous, dict(prior, state='superseded', superseded_at=tx.now))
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
            if row.get('counted'):
                catalog = adjust(catalog, row['author'], pending=-1, active=0 if terminal == 'approved' else -1)
            if previous and terminal == 'approved' and prior.get('counted'):
                catalog = adjust(catalog, prior['author'], active=-1)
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
    if op == 'inspect_many':
        items = req['items']
        require(isinstance(items, list) and 1 <= len(items) <= MANY, 'invalid_team_request')
        for entry in items:
            exact(entry, 'id digest')
            uuid_field(entry['id'])
            digest_field(entry['digest'])
        require(len({entry['id'] for entry in items}) == len(items), 'invalid_team_request')
    if op == 'purged':
        require(type(req['after']) is int and req['after'] >= 0, 'invalid_team_request')
    require(service.owner.local.resource_enabled(), 'resource_authority_required', 403)
    operation = Request(service, cookie, req)
    if op in ('preview', 'confirm'):
        return operation.submit()
    if op in ('list', 'inbox'):
        return operation.listing()
    if op == 'inspect_many':
        return operation.listing({entry['id']: entry['digest'] for entry in req['items']})
    if op == 'purged':
        return operation.purged()
    if op == 'delete':
        return operation.delete()
    return operation.detail()


# ---- D-4 expiry (spec 209 T038), run by the retention sweeper as the `knowledge` store ---------

class _SystemView:
    """get/put/delete over a standalone identity database, or over an HA snapshot's values."""

    def __init__(self, now, get, put, delete):
        self.now, self.get, self.put, self.delete = now, get, put, delete


def expire_local(owner, cutoff_ms, limit):
    """Remove expired entries from a standalone Border. Returns the number removed."""
    now = owner.now()
    days_ms = now - cutoff_ms
    with owner.locked() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='named_review_data'").fetchone():
            return 0
        db.execute('BEGIN IMMEDIATE')
        try:
            def get(key):
                row = db.execute('SELECT value FROM named_review_data WHERE key=?', (key,)).fetchone()
                return decode(row[0]) if row else None
            view = _SystemView(now, get,
                               lambda key, value: db.execute('INSERT OR REPLACE INTO named_review_data VALUES(?,?)',
                                                             (key, encode(value))),
                               lambda key: db.execute('DELETE FROM named_review_data WHERE key=?', (key,)))
            catalog = get(INDEX)
            removed = 0
            if catalog is not None:
                prefix = ROOT + 'items/'
                rows = [decode(v) for (v,) in db.execute(
                    'SELECT value FROM named_review_data WHERE key >= ? AND key < ?', (prefix, prefix + '￿'))]
                # Spec 210 T043: move legacy inline scopes to shared scope documents.
                for row in rows:
                    migrate_scope(view, item(row['id']))
                scoped = ScopedTx(view)
                for row in rows:
                    if removed >= limit:
                        break
                    when = expires_at(row, days_ms)
                    if when is not None and when <= now:
                        catalog = remove_entry(scoped, catalog, row, 'expired')
                        owner.local.event(db, 'team_knowledge_expired', 'retention', row['id'], row['digest'])
                        removed += 1
            db.execute('COMMIT')
            return removed
        except BaseException:
            db.execute('ROLLBACK')
            raise


def expire_group(group, cutoff_ms, limit):
    """Remove expired entries from an HA group, one guarded transaction each (leader only)."""
    from .ha.config import DELETE
    from .ha.retention import _pages
    authority = group.authority
    now = group.now()
    days_ms = now - cutoff_ms
    removed = 0
    migrate_group(group)
    for keys in _pages(authority, ROOT + 'items/'):
        for start in range(0, len(keys), 28):
            rows = authority.snapshot(keys[start:start + 28])
            for key in keys[start:start + 28]:
                row = rows[key][0]
                if removed >= limit:
                    return removed
                when = expires_at(row, days_ms) if isinstance(row, dict) else None
                if when is None or when > now:
                    continue
                planned = authority.snapshot([INDEX, key])
                catalog = planned[INDEX][0]
                if catalog is None:
                    return removed
                touched = [INDEX, key, inspection(row['id']), PURGED, *membership_keys(catalog, planned[key][0]),
                           *stored_refs(planned[key][0])]

                def work(values, catalog=catalog, key=key):
                    current = values[key]
                    if values[INDEX] != catalog or not isinstance(current, dict):
                        return {}, 0, None
                    writes = {}

                    def get(k):
                        if k in writes:
                            return None if writes[k] is DELETE else writes[k]
                        return values[k]
                    view = ScopedTx(_SystemView(group.now(), get, writes.__setitem__, lambda k: writes.__setitem__(k, DELETE)))
                    if stored_refs(current) != stored_refs(planned[key][0]):
                        return {}, 0, None
                    remove_entry(view, catalog, current, 'expired')
                    return writes, 1, ('team_knowledge_expired', 'retention', current['id'], current['digest'])
                removed += group._run(touched, work, audit=True) or 0
    return removed


def migrate_group(group, limit=256):
    """Spec 210 T043: move legacy inline entries of an HA group to shared scope documents,
    one guarded transaction per entry. Returns the number migrated."""
    from .ha.config import DELETE
    from .ha.retention import _pages
    authority = group.authority
    moved = 0
    for keys in _pages(authority, ROOT + 'items/'):
        for start in range(0, len(keys), 28):
            rows = authority.snapshot(keys[start:start + 28])
            for key in keys[start:start + 28]:
                row = rows[key][0]
                touched = legacy_scope_keys(row)
                if not touched or moved >= limit:
                    continue

                def work(values, key=key, expected=row):
                    if values[key] != expected:
                        return {}, 0, None
                    writes = {}

                    def get(k):
                        if k in writes:
                            return None if writes[k] is DELETE else writes[k]
                        return values[k]
                    view = _SystemView(group.now(), get, writes.__setitem__, lambda k: writes.__setitem__(k, DELETE))
                    return writes, int(migrate_scope(view, key)), None
                moved += group._run([key, *touched], work) or 0
    return moved
