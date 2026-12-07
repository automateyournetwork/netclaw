"""Spec 209 T057/T058: matrix.py enforces the canonical cell list, receipts and sanitization."""
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SPEC = REPO / 'specs/209-r20a-audit-enterprise-gaps'
_spec = importlib.util.spec_from_file_location('r20a_matrix', REPO / 'labs/cloud/r20a/matrix.py')
matrix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(matrix)


@pytest.fixture
def spec(tmp_path):
    (tmp_path / 'contracts').mkdir()
    shutil.copy(SPEC / 'contracts/matrix-cell.md', tmp_path / 'contracts/matrix-cell.md')
    (tmp_path / 'receipts').mkdir()
    return tmp_path


def live_cells():
    return [c for c, p in matrix.canonical(SPEC / 'contracts/matrix-cell.md').items() if p['planned'] == 'live']


def unqualify_all(spec, but=()):
    reasons = {c: 'no run yet: credentials not staged' for c in live_cells() if c not in but}
    (spec / 'receipts/unqualified.json').write_text(json.dumps(reasons))


def receipt(cell, **over):
    topology, identity, authz = cell.split('/')
    plan = matrix.canonical(SPEC / 'contracts/matrix-cell.md')[cell]
    cases = list(matrix.CASES) + (['revocation'] if plan['revocation'] else [])
    data = {'cell': cell, 'topology': topology, 'identity': identity, 'authz': authz, 'status': 'live',
            'run_id': 'r20a-test-run', 'at': '2026-12-07T10:00:00Z',
            'observations': [{'case': c, 'at': '2026-12-07T10:00:01Z', 'status': 'pass', 'elapsed_ms': 1200}
                             for c in cases],
            'border': 'native protected Border; sandboxed stack qualified separately',
            'ingress': 'loopback' if topology in matrix.LOCAL else 'gcp-passthrough-nlb',
            'private_archive': '~/.local/share/netclaw/r20a-test-run/' + matrix.receipt_name(cell),
            'sha256': 'ab' * 32}
    data.update(over)
    return data


def write(spec, data):
    (spec / 'receipts' / matrix.receipt_name(data['cell'])).write_text(json.dumps(data))


def test_the_canonical_table_has_every_cell_once_and_meets_sc004():
    cells = matrix.canonical(SPEC / 'contracts/matrix-cell.md')
    assert len(cells) == 90
    live = [c for c, p in cells.items() if p['planned'] == 'live']
    cloud = ('T3a', 'T3b', 'T3c', 'T4a', 'T4b', 'T4c', 'T5')
    for identity in ('keycloak', 'entra', 'google', 'github', 'apple'):
        assert any(c.split('/')[0] in cloud and c.split('/')[1] == identity for c in live), identity
    for topology in ('T3a', 'T3b', 'T3c'):
        assert any(c.startswith(topology + '/') and '/local/' not in c for c in live), topology
    for topology in ('T4a', 'T4b', 'T4c', 'T5'):
        assert any(c.startswith(topology + '/') and cells[c]['revocation'] for c in live), topology
    assert all(p['planned'] == 'deferred' for c, p in cells.items() if c.startswith('T4d/'))


def test_live_planned_cells_need_a_receipt_or_an_unqualified_reason(spec):
    with pytest.raises(matrix.MatrixError, match='planned live with no receipt'):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')
    unqualify_all(spec)
    rows = matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')
    assert {r['status'] for r in rows} == {'unqualified', 'fixture', 'deferred'}
    assert matrix.main(['--spec', str(spec)]) == 0
    index = json.loads((spec / 'receipts/receipt-index.json').read_text())
    assert len(index['cells']) == 90 and (spec / 'matrix.md').read_text().count('| `T') == 90


def test_a_passing_receipt_makes_the_cell_live(spec):
    cell = 'T4a/keycloak/oidc-groups'
    unqualify_all(spec, but=[cell])
    write(spec, receipt(cell))
    rows = {r['cell']: r for r in matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')}
    assert rows[cell]['status'] == 'live' and rows[cell]['ingress'] == 'gcp-passthrough-nlb'


def test_an_aws_cell_without_a_load_balancer_records_direct_instance_ingress(spec):
    # W1 2026-12-07: the AWS account refused CreateLoadBalancer; the cell is live, the LB is not claimed.
    cell = 'T3c/keycloak/oidc-groups'
    unqualify_all(spec, but=[cell])
    write(spec, receipt(cell, ingress='aws-instance-direct'))
    rows = {r['cell']: r for r in matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')}
    assert rows[cell]['status'] == 'live' and rows[cell]['ingress'] == 'aws-instance-direct'


@pytest.mark.parametrize('change, error', [
    ({'observations': [{'case': c, 'status': 'pass', 'elapsed_ms': 1} for c in matrix.CASES]}, 'scheduled cases missing'),
    ({'ingress': 'loopback'}, 'load balancer'),
    ({'status': 'fixture'}, 'only a live receipt'),
    ({'run_id': 'r10-old'}, 'only a live receipt'),
    ({'private_archive': '/tmp/receipt'}, 'private archive'),
    ({'sha256': ''}, 'sha256'),
    ({'extra': 1}, 'schema'),
])
def test_a_malformed_receipt_is_refused(spec, change, error):
    cell = 'T4a/keycloak/oidc-groups'
    unqualify_all(spec, but=[cell])
    write(spec, receipt(cell, **change))
    with pytest.raises(matrix.MatrixError, match=error):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')


def test_a_failed_case_is_reported_never_hidden(spec):
    cell = 'T4a/keycloak/oidc-groups'
    unqualify_all(spec, but=[cell])
    data = receipt(cell)
    data['observations'][-1].update(status='pass', elapsed_ms=331_000)
    write(spec, data)
    with pytest.raises(matrix.MatrixError, match='330 s bound'):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')
    data['observations'][1]['status'] = 'fail'
    write(spec, data)
    with pytest.raises(matrix.MatrixError, match='failed cases'):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')
    # Marking it unqualified instead is refused while the receipt exists.
    reasons = json.loads((spec / 'receipts/unqualified.json').read_text())
    reasons[cell] = 'hiding a failure behind a reason'
    (spec / 'receipts/unqualified.json').write_text(json.dumps(reasons))
    with pytest.raises(matrix.MatrixError):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')


def test_receipts_for_unknown_or_non_live_cells_are_refused(spec):
    unqualify_all(spec)
    write(spec, receipt('T3c/google/google-groups'))   # planned fixture
    with pytest.raises(matrix.MatrixError, match='planned as fixture'):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')
    (spec / 'receipts' / matrix.receipt_name('T3c/google/google-groups')).unlink()
    (spec / 'receipts/T9__x__y.json').write_text(json.dumps({'cell': 'T9/x/y'}))
    with pytest.raises(matrix.MatrixError, match='not a canonical cell'):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')


@pytest.mark.parametrize('leak', [
    '3fe9f012-f96c-4d0d-9a3b-b82db73b6644', 'someone@example.com', 'eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjMifQ.sig',
    'account 123456789012', 'ghp_abcdefghijklmnop',
])
def test_unsanitized_receipts_are_refused(spec, leak):
    cell = 'T1/keycloak/oidc-groups'
    unqualify_all(spec, but=[cell])
    write(spec, receipt(cell, border='native protected Border ' + leak))
    with pytest.raises(matrix.MatrixError, match='unsanitized'):
        matrix.build(spec / 'contracts/matrix-cell.md', spec / 'receipts')


def test_placeholders_and_digests_are_not_leaks():
    assert matrix.leaks('<dev-tenant-id> sha ' + 'a1' * 6 + '123456789012' + 'b' * 40) == []
    assert matrix.leaks('private value', extra=['private value']) == ['private-denylist']


def test_fixture_rows_need_a_test_reference(spec):
    path = spec / 'contracts/matrix-cell.md'
    text = path.read_text()
    path.write_text(text.replace('topology path is live-proven with Keycloak. Test:', 'no test', 1))
    with pytest.raises(matrix.MatrixError, match='without a test reference'):
        matrix.canonical(path)
