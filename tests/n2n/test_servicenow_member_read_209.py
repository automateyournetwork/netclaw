"""Spec 209 FR-023 / A-07 / SC-007: the ServiceNow change-record read happens at the member.

The Border's named-servicenow.json names only the origin. The member reads the change record with
its own token and signs it (netclaw.named.change-control.v1) into the permit request; the Border
verifies the member's signature, binds it to the exact permit request, its own origin and a fresh
read time, then applies the unchanged change-window admission to it. The end-to-end standalone and
group flows run in test_named_change_wire_206.py and test_named_ha_change_206.py with a Border state
directory that holds no ServiceNow token.
"""

import uuid
from pathlib import Path

import pytest
from bgp.federation import certs, named_change
from bgp.federation import named_change_wire as wire
from bgp.federation import named_integration_read as nir
from bgp.federation import protected_contract as c
from bgp.federation.protected_owner import write_private

ORIGIN = 'https://itsm.example.net'
NOW = 1_800_000_000_000
CONTROL = {'mode': 'production', 'number': 'CHG1234', 'change_type': 'normal', 'ci_ids': ['a' * 32],
           'approval': 'approved', 'state': '-1', 'from_ms': NOW - 60_000, 'until_ms': NOW + 600_000}


def save(path, data):
    write_private(path, c.encode(data))


@pytest.fixture
def border(tmp_path):
    state = tmp_path / 'border'
    state.mkdir(mode=0o700)
    save(state / 'named-servicenow.json', {'origin': ORIGIN})
    cert, key = certs.create_self_signed('member')
    packet = {'operation_id': str(uuid.uuid4()), 'digest': 'd' * 64,
              'member': {'member_id': 'risk/member', 'key_id': c.key_id(cert)}}
    request = {'operation_id': packet['operation_id'], 'assertion_sha256': 'e' * 64, 'stage': 'claim',
               'challenge': str(uuid.uuid4()), 'observation': {}}

    def signed(key=key, **changes):
        payload = {'operation_id': packet['operation_id'], 'digest': packet['digest'],
                   'assertion_sha256': request['assertion_sha256'], 'stage': request['stage'],
                   'challenge': request['challenge'], 'origin': ORIGIN, 'ca_roots_sha256': 'f' * 64,
                   'control': dict(CONTROL), 'observed_ms': NOW}
        payload.update(changes)
        return c.sign(wire.CONTROL, payload, key)
    return state, cert, packet, request, signed


def test_border_admits_on_the_member_signed_change_record(border):
    state, cert, packet, request, signed = border
    control = wire.verified_control(state, dict(request, control=signed()), packet, cert, NOW + 1_000)
    assert control == CONTROL


@pytest.mark.parametrize('field,value', [('challenge', str(uuid.uuid4())), ('stage', 'send'),
                                         ('assertion_sha256', '0' * 64), ('digest', '1' * 64),
                                         ('operation_id', str(uuid.uuid4()))])
def test_a_control_for_another_request_is_refused(border, field, value):
    state, cert, packet, request, signed = border
    with pytest.raises(c.ProtectedError, match='change_control_mismatch'):
        wire.verified_control(state, dict(request, control=signed(**{field: value})), packet, cert, NOW)


def test_a_control_signed_by_another_machine_is_refused(border):
    state, cert, packet, request, signed = border
    other_cert, other_key = certs.create_self_signed('other')
    with pytest.raises(c.ProtectedError):
        wire.verified_control(state, dict(request, control=signed(key=other_key)), packet, cert, NOW)
    with pytest.raises(c.ProtectedError, match='change_control_mismatch'):   # the member binding's key only
        wire.verified_control(state, dict(request, control=signed(key=other_key)), packet, other_cert, NOW)


def test_a_control_read_from_another_servicenow_or_long_ago_is_refused(border):
    state, cert, packet, request, signed = border
    with pytest.raises(c.ProtectedError, match='change_control_origin'):
        wire.verified_control(state, dict(request, control=signed(origin='https://other.example.net')),
                              packet, cert, NOW)
    with pytest.raises(c.ProtectedError, match='change_control_stale'):
        wire.verified_control(state, dict(request, control=signed()), packet, cert, NOW + wire.CONTROL_SKEW + 1)


def test_change_window_admission_is_unchanged_on_the_signed_control(border, monkeypatch):
    """The Border applies the same fail-closed checks to the member's read as it did to its own."""
    state, cert, packet, request, signed = border
    for change, code in [({'approval': 'requested'}, 'named_change_unapproved'),
                         ({'state': 'scheduled'}, 'named_change_unapproved'),
                         ({'until_ms': NOW - 1}, 'named_change_unapproved')]:
        control = wire.verified_control(state, dict(request, control=signed(control=dict(CONTROL, **change))),
                                        packet, cert, NOW)

        class Authority:
            def named_catalog_ref(self, rid):
                return {'session_hash': 's', 'plan_id': 'p', 'client_nonce': 'n'}

            def catalog_plan_hash(self, *a, **k):
                return ({'member': 'risk/member', 'operation_id': 'rid', 'expires_ms': NOW + 900_000,
                         'change_ref': {k: CONTROL[k] for k in ('mode', 'number', 'change_type', 'ci_ids')},
                         'baseline_sha256': 'b' * 64, 'rollback_sha256': 'r' * 64}, 'intent')
        monkeypatch.setattr(named_change, 'frozen', lambda plan: plan)
        with pytest.raises(c.ProtectedError, match=code):
            named_change._observed_plan(Authority(), 'rid', 'risk/member', lambda ref, control=control: control,
                                        lambda plan: {'baseline_sha256': 'b' * 64, 'rollback_sha256': 'r' * 64},
                                        lambda: NOW)


@pytest.mark.parametrize('secret', ['token_file', 'ca_file', 'credential_file'])
def test_border_refuses_a_servicenow_credential(tmp_path, secret):
    state = tmp_path / 'border'
    state.mkdir(mode=0o700)
    save(state / 'named-servicenow.json', {'origin': ORIGIN, secret: str(tmp_path / 'x')})
    assert nir.border_secrets(state) == [f'named-servicenow.json:{secret}']
    with pytest.raises(c.ProtectedError, match='integration_secret_on_border'):
        nir.refuse_border_secrets(state)
    with pytest.raises(c.ProtectedError, match='integration_secret_on_border'):
        wire.border_servicenow(state)


def test_border_servicenow_form_is_exactly_the_origin(tmp_path):
    state = tmp_path / 'border'
    state.mkdir(mode=0o700)
    save(state / 'named-servicenow.json', {'origin': ORIGIN})
    assert nir.border_secrets(state) == [] and wire.border_servicenow(state) == ORIGIN
    (state / 'named-servicenow.json').unlink()
    save(state / 'named-servicenow.json', {'origin': ORIGIN, 'instance': 'x'})
    with pytest.raises(c.ProtectedError):
        wire.border_servicenow(state)


def test_the_border_code_path_never_reads_servicenow():
    """SC-007: no Border-side caller of the token-holding reader remains."""
    root = Path(wire.__file__).parent
    for name in ('named_change_wire.py', 'ha/named_change.py'):
        text = (root / name).read_text()
        border_part = text.split('async def member_apply')[0] if name == 'named_change_wire.py' else text
        assert 'read_current_cr(' not in border_part, name
