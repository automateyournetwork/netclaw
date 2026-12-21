"""Standalone and HA bindings for the shared named review transactions."""
from copy import copy
import re

from . import named_reviews as reviews, policy_management, resource_policy
from .protected_contract import ProtectedError, decode, encode, exact, require, sha256, uuid_field
from .ha.config import DELETE


def query_lifetime(policy, now, session_expiry):
    ends = [t for r in policy['bindings'] for t in (r['from_ms'], r['until_ms']) if now < t]
    return policy['revision'], min([session_expiry, *ends])


ATTESTATIONS = reviews.PREFIX + 'attestations'
ATTEST_WINDOW_MS, ATTEST_ALERT_AFTER = 86400000, 3


def attestation_event(tx, manager, subject):
    """Spec 209 FR-031 (BDR-07): the attestation that takes one manager past 3 in 24 h is recorded
    as person_attestation_alert (it still records the attestation), which the SIEM forwarders carry."""
    now = tx.now
    window = {who: [t for t in times if now - t < ATTEST_WINDOW_MS]
              for who, times in (tx.get(ATTESTATIONS) or {}).items()}
    times = window.get(manager, []) + [now]
    window = {who: ts for who, ts in dict(window, **{manager: times[-64:]}).items() if ts}
    tx.put(ATTESTATIONS, window)
    if len(times) > ATTEST_ALERT_AFTER:
        return ('person_attestation_alert', manager, subject, str(len(times)))
    return ('named_person_attested', manager, subject, '')


def attest(existing, audience, person_id):
    uuid_field(person_id)
    value = sha256(['netclaw.named-person.v1', audience, person_id])
    require(existing in (None, value), 'person_binding_immutable', 409)
    return value


class LocalView:
    def __init__(self, accounts, db):
        self.accounts, self.db = accounts, db
        self.now = accounts.authority.now()
        self.audience = [accounts.authority.installation_id, accounts.authority._meta(db)['generation']]
        self.event = None

    def get(self, key):
        row = self.db.execute('SELECT value FROM named_review_data WHERE key=?', (key,)).fetchone()
        return decode(row[0]) if row else None

    def put(self, key, value):
        self.db.execute('INSERT OR REPLACE INTO named_review_data VALUES(?,?)', (key,encode(value)))

    def delete(self, key):
        self.db.execute('DELETE FROM named_review_data WHERE key=?', (key,))

    def subject(self, hashed):
        session, _, _, _ = self.accounts._resource_context(self.db, hashed)
        return session['principal']['subject']

    def person(self, hashed):
        row = self.db.execute('SELECT person FROM named_person WHERE subject=? AND active=1',
                              (self.subject(hashed),)).fetchone()
        return row[0] if row else None

    def certifier(self, hashed):
        row = self.db.execute('SELECT attestor,attestor_person FROM named_person WHERE subject=? AND active=1',
                              (self.subject(hashed),)).fetchone()
        return tuple(row) if row else (None,None)

    def decision(self, hashed, action, resources):
        return self.accounts.resource_decision_db(self.db, hashed, action, resources)

    def consent_authority(self, hashed):
        session, _, registration, _ = self.accounts._resource_context(self.db, hashed)
        return {'subject':session['principal']['subject']} if registration is None else None

    def consent_decision(self, row, resources):
        subject = row['author']
        account = self.db.execute('SELECT p.person,p.attestor,p.attestor_person FROM named_person p '
                     'JOIN local_account a USING(subject) WHERE p.subject=? AND p.active=1 AND a.disabled=0',
                     (subject,)).fetchone()
        enabled = self.db.execute('SELECT allow_login FROM local_policy WHERE id=1').fetchone()
        require(enabled and enabled[0] and account and account[0] == row['request_person'] and
                list(account[1:]) == row['request_attestor'] and row['consent'] == {'subject':subject},
                'requester_changed',403)
        return resource_policy.decision(policy_management.read_local(self.db), subject, None, {}, 'prepare',
                                       resources, self.now, resource_policy.MAX_REVISION)

    def approver_rules(self, hashed):
        session, policy, registration, evidence = self.accounts._resource_context(self.db, hashed)
        return resource_policy.session_permissions(policy, session['principal']['subject'], registration, evidence, self.now)

    def identity_revision(self):
        return self.db.execute('SELECT COALESCE(MAX(seq),0) FROM identity_event').fetchone()[0]

    def capabilities(self, hashed):
        session, policy, registration, evidence = self.accounts._resource_context(self.db, hashed)
        return resource_policy.capabilities(policy, session['principal'], registration, evidence, self.now)['actions']

    def query_lifetime(self, hashed):
        session, policy, _, _ = self.accounts._resource_context(self.db, hashed)
        return query_lifetime(policy, self.now, session['expires_ms'])

    def check_catalog(self, catalog_ref, plan):
        from . import resource_catalog
        document = resource_catalog.read_local(self.db)
        require(resource_catalog.matches_current(document, catalog_ref['plan_id'], plan),
                'review_catalog_changed', 409)
        template = document['plans'][catalog_ref['plan_id']]
        if 'baseline_tenant' in template:
            resource_catalog.validate_template(template)
            require(all(plan.get(k)==template.get(k) for k in ('member','tool','command_template','description_change',
                        'baseline_sha256','rollback_sha256','change_ref','expires_ms')), 'review_catalog_changed', 409)
            return template['baseline_tenant']


def local_run(accounts, hashed, command, args, work):
    from .local_accounts import transaction
    with accounts.authority.locked() as db, transaction(db):
        require(accounts.enabled(db), 'named_authority_required', 403)
        db.execute('CREATE TABLE IF NOT EXISTS named_review_data(key TEXT PRIMARY KEY,value BLOB NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS named_person(subject TEXT PRIMARY KEY,person TEXT NOT NULL,active INTEGER NOT NULL,attestor TEXT,attestor_person TEXT)')
        columns = {r['name'] for r in db.execute('PRAGMA table_info(named_person)')}
        if 'attestor' not in columns:
            db.execute('ALTER TABLE named_person ADD COLUMN attestor TEXT')
            db.execute('ALTER TABLE named_person ADD COLUMN attestor_person TEXT')
            db.execute('UPDATE named_person SET active=0')
        view = LocalView(accounts, db)
        result = run_with_audit(view, hashed, command, args, work)
        if view.event:
            accounts.event(db, *view.event)
    if isinstance(result, ProtectedError):
        raise result
    return result


def local_attest(accounts, cookie, name, person_id):
    from .local_accounts import digest, login_name
    hashed = digest(cookie)
    def change(tx):
        session, policy, _, _ = accounts._resource_context(tx.db, hashed)
        manager = session['principal']['subject']
        require(policy and session['principal']['roles'] == ['owner'] and manager in policy['managers']
                and manager not in policy['suspended'], 'policy_manager_required', 403)
        row = tx.db.execute('SELECT subject FROM local_account WHERE name=? AND disabled=0',
                            (login_name(name),)).fetchone()
        require(row, 'unknown_account', 404)
        subject = row[0]
        old = tx.db.execute('SELECT person FROM named_person WHERE subject=?', (subject,)).fetchone()
        person = attest(old[0] if old else None, tx.audience, person_id)
        manager_person = tx.person(hashed)
        require(manager != subject and manager_person != person, 'independent_attestor_required',403)
        tx.db.execute('INSERT OR REPLACE INTO named_person VALUES(?,?,1,?,?)', (subject, person, manager, manager_person))
        tx.event = attestation_event(tx, manager, subject)
        return {'attested': True}
    return local_run(accounts, hashed, 'attest', {}, change)


class GroupView:
    def __init__(self, group, rows, hashed):
        self.group, self.rows, self.hashed = group, rows, hashed
        self.audience = group.manifest.audience
        self.now = group.now()
        self.writes = {}
        self.event = None

    def get(self, key):
        if key in self.writes:
            return None if self.writes[key] is DELETE else self.writes[key]
        return self.rows[key]

    def put(self, key, value):
        self.writes[key] = value

    def delete(self, key):
        """Remove `key` in this transaction (spec 209 A-09); it must be in the snapshot."""
        self.writes[key] = DELETE

    def session(self, hashed):
        from .ha.identity import _bucket
        bucket = _bucket('sessions', hashed)
        record = (self.rows[bucket] or {}).get(hashed) or {}
        group = self.group
        # A saved private password-session reference is valid only against its
        # issuing installation. The calling human must use the current ingress.
        if hashed != self.hashed and 'installation' in record:
            group = copy(group)
            group.installation_id = record['installation']
        return group, bucket

    def subject(self, hashed):
        group, bucket = self.session(hashed)
        return group._resource_context(self.rows, bucket, hashed)[0]['subject']

    def person(self, hashed):
        group, bucket = self.session(hashed)
        account, _ = group._active(self.rows, bucket, hashed)
        if account.get('person_epoch') == account['epoch']:
            return account.get('named_person')
        return None

    def certifier(self, hashed):
        group, bucket = self.session(hashed)
        account, _ = group._active(self.rows, bucket, hashed)
        return account.get('person_attestor'), account.get('attestor_person')

    def decision(self, hashed, action, resources):
        group, bucket = self.session(hashed)
        return group.resource_decision_rows(self.rows, bucket, hashed, action, resources)

    def consent_authority(self, hashed):
        group, bucket = self.session(hashed)
        account, session = group._active(self.rows, bucket, hashed)
        return None if 'sso_binding' in session else {'account':session['account'],'epoch':account['epoch'],
                                                        'policy_epoch':session['policy_epoch']}

    def consent_decision(self, row, resources):
        anchor = row['consent']
        account = self.rows[anchor['account']]
        mode = self.group._policy(self.rows)
        require(mode['allow'] and mode['epoch'] == anchor['policy_epoch'] and account and not account['disabled'] and
                account['principal']['subject'] == row['author'] and account['epoch'] == account.get('person_epoch') == anchor['epoch']
                and account.get('named_person') == row['request_person'] and
                [account.get('person_attestor'),account.get('attestor_person')] == row['request_attestor'],
                'requester_changed',403)
        return resource_policy.decision(self.rows[policy_management.KEY], row['author'], None, {}, 'prepare',
                                       resources, self.now, resource_policy.MAX_REVISION)

    def approver_rules(self, hashed):
        group, bucket = self.session(hashed)
        principal, _, policy, registration, evidence = group._resource_context(self.rows, bucket, hashed)
        return resource_policy.session_permissions(policy, principal['subject'], registration, evidence, self.now)

    def identity_revision(self):
        from .ha.identity import _head
        return _head(self.rows)['last']

    def capabilities(self, hashed):
        group, bucket = self.session(hashed)
        principal, _, policy, registration, evidence = group._resource_context(self.rows, bucket, hashed)
        return resource_policy.capabilities(policy, principal, registration, evidence, self.now)['actions']

    def query_lifetime(self, hashed):
        group, bucket = self.session(hashed)
        _, session, policy, _, _ = group._resource_context(self.rows, bucket, hashed)
        return query_lifetime(policy, self.now, session['expires'])

    def check_catalog(self, catalog_ref, plan):
        from . import resource_catalog
        document = self.rows[resource_catalog.KEY]
        require(resource_catalog.matches_current(document, catalog_ref['plan_id'], plan),
                'review_catalog_changed', 409)
        require('baseline_tenant' not in document['plans'][catalog_ref['plan_id']], 'baseline_unavailable', 403)


def group_attest(group, cookie, name, person_id):
    from .local_accounts import digest
    from .ha.identity import _account
    hashed, target_key = digest(cookie), _account(name)
    def change(tx):
        view, bucket = tx.session(hashed)
        principal, _, policy, _, _ = view._resource_context(tx.rows, bucket, hashed)
        manager = principal['subject']
        require(policy and principal['roles'] == ['owner'] and manager in policy['managers']
                and manager not in policy['suspended'], 'policy_manager_required', 403)
        account = tx.get(target_key)
        require(account and not account['disabled'], 'unknown_account', 404)
        person = attest(account.get('named_person'), tx.audience, person_id)
        manager_person = tx.person(hashed)
        require(manager != account['principal']['subject'] and manager_person != person, 'independent_attestor_required',403)
        tx.put(target_key, dict(account, named_person=person, person_epoch=account['epoch'],
                                person_attestor=manager, attestor_person=manager_person))
        tx.event = attestation_event(tx, manager, account['principal']['subject'])
        return {'attested':True}
    return group_run(group, hashed, 'attest', {'target_key':target_key}, change)


def run_with_audit(tx, hashed, command, args, work):
    try:
        return work(tx)
    except ProtectedError as exc:
        if command == 'audit-page' and exc.code == 'resource_denied':
            reviews.append_event(tx, 'audit_refused', None, tx.subject(hashed), reason='resource_denied')
            return exc
        # Invalid or foreign references never create a public record. For a
        # known review, preserve a scoped refusal without exposing identity material.
        if command not in ('review','decide','status','claim','effect') or not args.get('review_id'):
            raise
        row = tx.get(reviews.item(args['review_id']))
        if not row:
            raise
        try:
            actor = tx.subject(hashed) if hashed else row['requester']
        except ProtectedError:
            raise exc
        reviews.append_event(tx, 'refused', row, actor, reason=exc.code)
        return exc


def group_run(group, hashed, command, args, work):
    from .ha.identity import _bucket, HEAD
    keys = {policy_management.KEY, HEAD, reviews.PENDING, reviews.AUDIT_HEAD, reviews.SECRET}
    if hashed:
        keys.add(_bucket('sessions', hashed))
    if args.get('review_id'):
        keys.add(reviews.item(args['review_id']))
    if command == 'team-knowledge':
        keys.update(args['team_keys'])
    if args.get('target_key'):
        keys.add(args['target_key'])
    if command == 'audit-page':
        keys.add(reviews.AUDIT_FLOOR)
    if command in ('prepare', 'claim', 'effect'):
        keys.add('identity/resource-catalog')
    if command == 'attest':
        keys.add(ATTESTATIONS)

    def joins(rows):
        head = rows[reviews.AUDIT_HEAD] or {'sequence':0}
        needed = {reviews.audit_page(head['sequence']+1)}
        sessions = {hashed} if hashed else set()
        if command == 'team-knowledge':
            # Spec 210 T043: an entry's shared scope documents join its snapshot.
            from .team_knowledge import stored_refs
            for key in args['team_keys']:
                needed.update(stored_refs(rows.get(key)))
        if command == 'team-knowledge' and args.get('origin_key'):
            entry = rows[args['origin_key']]
            if entry:
                if entry.get('consent'):
                    needed.add(entry['consent']['account'])
                else:
                    sessions.add(entry['request_session'])
        if args.get('executing_session'):
            sessions.add(args['executing_session'])
        if args.get('review_id'):
            row = rows[reviews.item(args['review_id'])]
            if row and command in ('review','decide','claim','effect'):
                sessions.add(row['request_session'])
                if command in ('claim','effect') and row.get('decision_session'):
                    sessions.add(row['decision_session'])
                    needed.add(reviews.PREFIX + 'receipts/' + str(row.get('claim_sequence') if command == 'effect' else row['decision_sequence']))
        for entry in sessions:
            bucket = _bucket('sessions', entry)
            needed.add(bucket)
            if bucket in rows:
                needed.update(group._session_join(rows, bucket, entry))
        if command == 'audit-page':
            seq = head['sequence']
            if args.get('cursor'):
                require(rows[reviews.SECRET] is not None, 'invalid_audit_cursor')
                seq = reviews.open_cursor(GroupView(group, rows, hashed), args['cursor'])['seq']
            if seq:
                needed.add(reviews.audit_page(seq))
        return needed

    def run(rows):
        tx = GroupView(group, rows, hashed)
        result = run_with_audit(tx, hashed, command, args, work)
        return tx.writes, result, tx.event
    result = group._run(keys, run, joins=joins, audit=True)
    if isinstance(result, ProtectedError):
        raise result
    return result


class NamedReviewMethods:
    """Installed only on the two named identity authorities."""

    def named_prepare(self, cookie, plan, *, expected_revision=0, catalog_ref=None):
        from .local_accounts import digest
        hashed = digest(cookie)
        plan = reviews.frozen(plan)
        return self._named_tx(hashed, 'prepare', {'review_id':plan['operation_id']},
                              lambda tx: reviews.prepare(tx, hashed, plan, expected_revision, catalog_ref))

    def named_review(self, cookie, request):
        from .local_accounts import digest
        hashed = digest(cookie)
        require(isinstance(request, dict) and request.get('action') in ('review','decide','status','inbox','audit'),
                'invalid_review_action')
        command = request['action']
        if command != 'audit':
            return self._named_tx(hashed, command, request, lambda tx: reviews.review(tx, hashed, request))
        exact(request, 'action from_ms to_ms limit cursor' if 'cursor' in request else 'action from_ms to_ms limit')
        require('cursor' not in request or isinstance(request['cursor'], str), 'invalid_audit_cursor')
        query = {'action':'audit-page','query':request,'cursor':request.get('cursor'),
                 'remaining':request['limit'],'continued':False}
        results = []
        while True:
            page = self._named_tx(hashed, 'audit-page', query, lambda tx: reviews.review(tx, hashed, query))
            results.extend(page['events'])
            if not page['cursor']:
                return {'events':results, 'cursor':None}
            if len(results) == request['limit']:
                # Advertise a cursor only when another authorized match exists.
                # Foreign records and access events do not change pagination.
                visible_cursor = page['cursor']
                probe = dict(query, cursor=visible_cursor, remaining=1, continued=True)
                while True:
                    more = self._named_tx(hashed, 'audit-page', probe, lambda tx: reviews.review(tx, hashed, probe))
                    if more['events'] or not more['cursor']:
                        return {'events':results, 'cursor':visible_cursor if more['events'] else None}
                    probe['cursor'] = more['cursor']
            query.update(cursor=page['cursor'], remaining=request['limit']-len(results), continued=True)

    def named_diagnostic_event(self, subject, operation_id, resources, tool, arguments_digest, revision, event, evidence=None):
        return self._named_tx(None, 'diagnostic-event', {}, lambda tx: reviews.diagnostic_event(
            tx, subject, operation_id, resources, tool, arguments_digest, revision, event, evidence))

    def named_diagnostic_admit(self, session_hash, packet, assertion_digest, *, workflow_constraints=None):
        """Linearize one operation with policy, account revocation, expiry and the audit append."""
        from .protected_contract import digest_field
        operation_id = packet['operation_id']
        uuid_field(operation_id)
        digest_field(assertion_digest)
        key = reviews.PREFIX + 'diagnostics/' + operation_id
        def admit(tx):
            units, deadline = workflow_constraints or (packet['resources'],packet['expires_ms'])
            current = tx.decision(session_hash, 'diagnose', units)
            current['expires_ms'] = min(current['expires_ms'],deadline)
            require(current['allowed'] and current['subject'] == packet['subject'] and
                    current['revision'] == packet['revision'] and packet['issued_ms'] <= tx.now <
                    min(current['expires_ms'], packet['expires_ms']), 'named_policy_changed',403)
            require(tx.get(key) is None, 'named_claim_spent',409)
            reviews.diagnostic_event(tx, current['subject'], operation_id, packet['resources'],
                    packet['tool_call']['tool'], packet['tool_call']['arguments_sha256'], current['revision'],
                    'admitted', assertion_digest)
            tx.put(key, {'assertion':assertion_digest})
            return current
        return self._named_tx(session_hash, 'diagnostic-admit', {'target_key':key}, admit)

    def named_prepare_status(self, cookie, plan_id, nonce):
        from .local_accounts import digest
        from .resource_catalog import operation_id
        hashed = digest(cookie)
        subject = self._named_tx(hashed, 'subject', {}, lambda tx: tx.subject(hashed))
        return self.named_review(cookie, {'action':'status','review_id':operation_id(subject, plan_id, nonce)})

    def named_catalog_ref(self, review_id, *, expected_digest=None, current_plan=None):
        def lookup(tx):
            row = tx.get(reviews.item(review_id))
            require(row is not None and row['catalog_ref'], 'review_not_found', 404)
            if expected_digest is not None:
                require(row['digest'] == expected_digest and row['state'] == 'approved' and row['plan'] == current_plan,
                        'approved_plan_changed', 409)
            return dict(row['catalog_ref'], subject=row['requester'], session_hash=row['request_session'])
        return self._named_tx(None, 'lookup', {'review_id':review_id}, lookup)

    def named_claim(self, review_id, digest, operation_id, ordinal, member, *, current_plan, executing_session=None):
        plan = reviews.frozen(current_plan)
        return self._named_tx(None, 'claim', {'review_id':review_id, 'executing_session':executing_session},
                              lambda tx: reviews.claim(tx, review_id, digest, operation_id, ordinal, member, plan, executing_session))

    def named_effect_state(self, review_id, digest, member, state, evidence_sha256, *, current_plan=None, executing_session=None):
        """Trusted member transport only. Caller verifies the original result and acknowledgment."""
        return self._named_tx(None, 'effect', {'review_id':review_id, 'executing_session':executing_session},
                              lambda tx: reviews.effect_state(tx, review_id, digest, member, state, evidence_sha256, current_plan, executing_session))

    def named_audit_record(self, sequence, digest):
        require(type(sequence) is int and sequence >= 1)
        reviews.digest_field(digest)
        page = reviews.audit_page(sequence)
        def read(tx):
            events = tx.get(page) or []
            index = (sequence - 1) % reviews.PAGE
            require(index < len(events), 'named_audit_corrupt', 503)
            event = events[index]
            reviews.verify_event(event)
            require(event['sequence'] == sequence and event['hash'] == digest, 'named_audit_corrupt', 503)
            return event
        return self._named_tx(None, 'audit-record', {'target_key':page}, read)

    def named_receipt(self, sequence, digest, gait_commit):
        """Acknowledge only after the installed GAIT driver durably appended this event."""
        reviews.digest_field(digest)
        require(isinstance(gait_commit, str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', gait_commit), 'invalid_gait_receipt')
        require(type(sequence) is int and sequence >= 1)
        key = reviews.PREFIX + 'receipts/' + str(sequence)
        def receipt(tx):
            old = tx.get(key)
            require(old is None or old['hash'] == digest, 'named_audit_corrupt', 503)
            tx.put(key, old or {'hash':digest,'commit':gait_commit})
            return {'confirmed':True}
        return self._named_tx(None, 'receipt', {'target_key':key}, receipt)
