"""Spec 209 FR-003 / A-05: HA records binding an enrolled phone to a named account.

`identity/device-bindings/<sha256(member_id)>` holds
`{account, subject, member_id, key_fingerprint, enrollment_generation, account_epoch, bound_ms}`.
`identity/device-tickets/<sha256(ticket)>` holds a single-use 60-second ticket.
The account record lists its live bindings (`devices`) and pending tickets
(`device_tickets`), which bounds both without a key scan. A binding follows the
account's epoch, so disabling the account, revoking its sessions or resetting
its password ends the phone's authority as well.
"""
import secrets

from ..device_binding import MAX_DEVICES, MAX_PENDING_TICKETS, TICKET_MS, member_field, member_key, ticket_hash
from ..local_accounts import digest
from ..protected_contract import ProtectedError
from ..sso_identity import admitted_recently
from .config import DELETE, HAError, check

BINDINGS = 'identity/device-bindings/'
TICKETS = 'identity/device-tickets/'


def _bucket(hashed):
    return 'identity/sessions/' + hashed[:2]


class GroupDeviceBindingMethods:
    """Mixed into `GroupIdentity`; relies on its `_run`, `_active` and `_session_join`."""

    def device_bind_ticket(self, cookie):
        hashed = digest(cookie)
        bucket = _bucket(hashed)
        ticket = secrets.token_urlsafe(32)
        key = TICKETS + ticket_hash(ticket)

        def joins(rows):
            keys = self._session_join(rows, bucket, hashed)
            account = rows.get(keys[0]) if keys else None
            return keys + [TICKETS + h for h in ((account or {}).get('device_tickets') or {})]

        def issue(rows):
            account, record = self._active(rows, bucket, hashed)
            now = self.now()
            tickets = dict(account.get('device_tickets') or {})
            writes = {}
            for spent in [h for h, expires in tickets.items() if expires <= now or rows.get(TICKETS + h) is None]:
                tickets.pop(spent)
                if rows.get(TICKETS + spent) is not None:
                    writes[TICKETS + spent] = DELETE
            if len(tickets) >= MAX_PENDING_TICKETS:
                if writes:
                    writes[record['account']] = dict(account, device_tickets=tickets)
                return writes, HAError('device_ticket_capacity', 429), None
            tickets[key[len(TICKETS):]] = now + TICKET_MS
            writes[key] = {'account': record['account'], 'epoch': account['epoch'], 'session': hashed,
                           'expires': now + TICKET_MS}
            writes[record['account']] = dict(account, device_tickets=tickets)
            subject = account['principal']['subject']
            return writes, {'ticket': ticket, 'expires_ms': now + TICKET_MS}, ('device_bind_ticket', subject, '', '')
        return self._run([bucket, key], issue, joins=joins, audit=True)

    def bind_device(self, ticket, member_id, fingerprint, generation):
        member_field(member_id, fingerprint, generation)
        key = TICKETS + ticket_hash(ticket)
        binding_key = BINDINGS + member_key(member_id)

        def joins(rows):
            found = rows.get(key)
            if not found:
                return []
            bucket = _bucket(found['session'])
            # The session bucket is observed first; its account and provider joins follow.
            return [bucket, *(self._session_join(rows, bucket, found['session']) if bucket in rows else [])]

        def bind(rows):
            found, now = rows.get(key), self.now()
            target = member_key(member_id)
            if not found:
                return {}, HAError('invalid_device_ticket', 403), ('device_bind_refused', 'unknown', '', target)
            writes = {key: DELETE}
            refused = None
            try:
                check(now < found['expires'], 'invalid_device_ticket', 403)
                account, record = self._active(rows, _bucket(found['session']), found['session'])
                check(record['account'] == found['account'] and account['epoch'] == found['epoch'],
                      'invalid_device_ticket', 403)
            except ProtectedError:
                refused = HAError('invalid_device_ticket', 403)
            owner = rows.get(found['account'])
            tickets = {h: e for h, e in ((owner or {}).get('device_tickets') or {}).items() if h != key[len(TICKETS):]}
            if owner is not None:
                writes[found['account']] = dict(owner, device_tickets=tickets)
            subject = owner['principal']['subject'] if owner else 'unknown'
            if refused is None:
                current = rows.get(binding_key)
                devices = list(owner.get('devices') or [])
                if current and current['subject'] != subject:
                    refused = HAError('device_already_bound', 409)
                elif binding_key not in devices and len(devices) >= MAX_DEVICES:
                    refused = HAError('device_binding_capacity', 409)
            if refused is not None:
                return writes, refused, ('device_bind_refused', subject, '', target)
            writes[binding_key] = {'account': found['account'], 'subject': subject, 'member_id': member_id,
                                   'key_fingerprint': fingerprint, 'enrollment_generation': generation,
                                   'account_epoch': owner['epoch'], 'bound_ms': now}
            if binding_key not in devices:
                devices.append(binding_key)
            writes[found['account']] = dict(owner, device_tickets=tickets, devices=devices)
            result = {'subject': subject, 'display_name': owner['principal']['display_name'], 'bound_ms': now}
            return writes, result, ('device_bound', subject, '', target)
        return self._run([key, binding_key], bind, joins=joins, audit=True)

    def device_principal(self, member_id, fingerprint, generation):
        """The bound account's live principal, or `device_unbound` (HA is always named here)."""
        member_field(member_id, fingerprint, generation)
        binding_key = BINDINGS + member_key(member_id)

        def joins(rows):
            found = rows.get(binding_key)
            return [found['account']] if found else []

        def read(rows):
            found = rows.get(binding_key)
            check(found and found['key_fingerprint'] == fingerprint and found['enrollment_generation'] == generation,
                  'device_unbound', 403)
            account = rows.get(found['account'])
            check(account and not account['disabled'] and account['epoch'] == found['account_epoch'],
                  'device_unbound', 403)
            if account.get('sso_links'):
                # Spec 209 D-9 3a: a phone on a provider-linked account needs an admission within 8 h.
                state = account.get('sso_state') or {}
                check(admitted_recently(state.get('last_admitted_ms'), state.get('refused_ms'), self.now()),
                      'device_reauth_required', 403)
            return {}, dict(account['principal'], roles=list(account['principal']['roles'])), None
        return self._run([binding_key], read, joins=joins)

    def device_list(self, cookie):
        hashed = digest(cookie)
        bucket = _bucket(hashed)

        def joins(rows):
            keys = self._session_join(rows, bucket, hashed)
            account = rows.get(keys[0]) if keys else None
            return keys + list((account or {}).get('devices') or [])

        def read(rows):
            account, _record = self._active(rows, bucket, hashed)
            found = [rows.get(k) for k in account.get('devices') or []]
            return {}, {'devices': sorted(({'member_id': b['member_id'], 'bound_ms': b['bound_ms']}
                                           for b in found if b and b['account_epoch'] == account['epoch']),
                                          key=lambda d: d['bound_ms'])}, None
        return self._run([bucket], read, joins=joins)

    def unbind_device(self, member_id, fingerprint, generation):
        """Spec 209 CLI-04: the proven phone ends its own binding. Idempotent."""
        member_field(member_id, fingerprint, generation)
        binding_key = BINDINGS + member_key(member_id)

        def joins(rows):
            found = rows.get(binding_key)
            return [found['account']] if found else []

        def unbind(rows):
            found = rows.get(binding_key)
            if not (found and found['key_fingerprint'] == fingerprint
                    and found['enrollment_generation'] == generation):
                return {}, {'revoked': False}, None
            writes = {binding_key: DELETE}
            owner = rows.get(found['account'])
            if owner is not None:
                writes[found['account']] = dict(owner, devices=[k for k in owner.get('devices') or [] if k != binding_key])
            return writes, {'revoked': True}, ('device_revoked', found['subject'], 'by_device', member_key(member_id))
        return self._run([binding_key], unbind, joins=joins, audit=True)

    def device_revoke(self, cookie, member_id):
        check(isinstance(member_id, str) and 0 < len(member_id) <= 128, 'invalid_device_binding')
        hashed = digest(cookie)
        bucket = _bucket(hashed)
        binding_key = BINDINGS + member_key(member_id)

        def joins(rows):
            found = rows.get(binding_key)
            return self._session_join(rows, bucket, hashed) + ([found['account']] if found else [])

        def revoke(rows):
            account, _record = self._active(rows, bucket, hashed)
            found = rows.get(binding_key)
            check(found is not None, 'unknown_device', 404)
            caller = account['principal']
            check(found['subject'] == caller['subject'] or caller['roles'] == ['owner'], 'administrator_required', 403)
            writes = {binding_key: DELETE}
            owner = rows.get(found['account'])
            if owner is not None:
                writes[found['account']] = dict(owner, devices=[k for k in owner.get('devices') or [] if k != binding_key])
            return writes, {'revoked': True}, ('device_revoked', caller['subject'], '', member_key(member_id))
        return self._run([bucket, binding_key], revoke, joins=joins, audit=True)
