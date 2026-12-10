"""Spec 209 T035: GAIT segments, the checkpoint chain, the index, export, prune and the audit floor."""
import json
import os
import stat
import subprocess

import pytest

from bgp.federation import gait, gait_segments as segments, named_retention
from bgp.federation.protected_contract import ProtectedError
from test_named_reviews_206 import decide, flush, setup  # noqa: F401 - pytest fixture


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(segments, 'ROTATE_EVENTS', 3)


def emit_n(directory, count, start=0):
    return [gait.emit('test_event', actor='tester', subject=f'subject-{i}', gait_dir=directory)
            for i in range(start, start + count)]


def commits(directory):
    return int(subprocess.check_output(['git', '-C', str(directory), 'rev-list', '--count', 'HEAD'], text=True))


def test_rotation_seals_segment_zero_with_one_commit_and_chains_checkpoints(tmp_path, small):
    d = tmp_path / 'gait'
    shas = emit_n(d, 3)
    assert all(shas) and segments.retained(d) == [0]
    before = commits(d)
    emit_n(d, 5, start=3)
    # Event 4 sealed segment 0, event 7 sealed segment 1.
    assert segments.retained(d) == [0, 1, 2] and segments.active(d) == 2
    assert commits(d) == before + 1   # segment 0 history is appended to, never rewritten
    assert (d / '.gitignore').read_text() == segments.GITIGNORE
    assert len((d / gait.TRAIL_FILE).read_text().splitlines()) == 3
    chain = segments.checkpoints(d)
    assert [c['segment'] for c in chain] == [0, 1] and [c['count'] for c in chain] == [3, 3]
    assert chain[0]['prev_checkpoint_sha256'] == segments.ZERO
    segments.verify_chain(d)
    carried = json.loads((segments.segment_dir(d, 1) / segments.CHECKPOINT_FILE).read_text())
    assert carried == chain[0]
    for path in (d / segments.CHECKPOINTS, d / segments.INDEX):
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    # Reads span every segment.
    assert [r['subject'] for _, r in gait.iter_records(d)] == [f'subject-{i}' for i in range(8)]
    assert [r['subject'] for r in gait.recent(4, d)] == ['subject-7', 'subject-6', 'subject-5', 'subject-4']
    hit = gait.lookup('subject-4', d)
    assert len(hit) == 1 and hit[0]['segment'] == 1 and hit[0]['record']['subject'] == 'subject-4'
    assert segments.trail_at(d, hit[0]['commit']).splitlines()[-1] == json.dumps(hit[0]['record']).encode()


def test_tampered_checkpoint_chain_is_detected(tmp_path, small):
    d = tmp_path / 'gait'
    emit_n(d, 8)
    lines = (d / segments.CHECKPOINTS).read_text().splitlines()
    first = json.loads(lines[0])
    first['count'] = 99
    (d / segments.CHECKPOINTS).write_text('\n'.join([json.dumps(first, sort_keys=True, separators=(',', ':')), lines[1]]) + '\n')
    with pytest.raises(ValueError, match='chain broken'):
        segments.verify_chain(d)


def test_index_is_rebuilt_from_git_when_lost(tmp_path, small):
    d = tmp_path / 'gait'
    emit_n(d, 7)
    (d / segments.INDEX).unlink()
    assert gait.lookup('subject-5', d)[0]['segment'] == 1
    assert gait.lookup('subject-1', d)[0]['segment'] == 0


def test_export_then_prune_keeps_segment_zero_active_and_checkpoints(tmp_path, small):
    d, state = tmp_path / 'gait', tmp_path / 'state'
    state.mkdir(mode=0o700)
    emit_n(d, 11)                       # sealed 0, 1, 2; active 3
    assert segments.prune_sealed(d, 2**62) == 0   # nothing is pruned before a verified export
    assert not (state / segments.WATERMARK_FILE).exists()
    archive = tmp_path / 'archive'
    assert segments.export_sealed(d, archive, state) == 3
    assert stat.S_IMODE(os.stat(archive).st_mode) == 0o700
    for n in range(3):
        bundle = archive / f'gait-segment-{n:06d}.bundle'
        assert stat.S_IMODE(os.stat(bundle).st_mode) == 0o600
    mark = json.loads((state / segments.WATERMARK_FILE).read_text())
    chain = segments.checkpoints(d)
    assert mark == {'schemaVersion': 1, 'exported_through_ms': chain[2]['last_at'], 'segment': 2, 'verified': True}
    assert segments.export_sealed(d, archive, state) == 0   # idempotent
    assert segments.prune_sealed(d, 2**62) == 2              # segments 1 and 2
    assert segments.retained(d) == [0, 3]
    assert len(segments.checkpoints(d)) == 3
    assert gait.lookup('subject-4', d) == [] and gait.lookup('subject-1', d)
    assert [r['subject'] for r in gait.recent(3, d)] == ['subject-10', 'subject-9', 'subject-2']
    # A bundle restores the exact segment the checkpoint describes.
    restored = tmp_path / 'restored'
    subprocess.run(['git', 'clone', '-q', str(archive / 'gait-segment-000001.bundle'), str(restored)], check=True)
    data = (restored / gait.TRAIL_FILE).read_bytes()
    import hashlib
    assert hashlib.sha256(data).hexdigest() == chain[1]['sha256']


def test_prune_respects_cutoff_and_watermark(tmp_path, small):
    d, state = tmp_path / 'gait', tmp_path / 'state'
    state.mkdir(mode=0o700)
    emit_n(d, 8)
    segments.export_sealed(d, tmp_path / 'archive', state)
    assert segments.prune_sealed(d, 0) == 0                  # nothing older than the cutoff
    emit_n(d, 3, start=8)                                     # seals segment 2, not exported
    assert segments.prune_sealed(d, 2**62) == 1              # only segment 1 (2 is above the watermark)
    assert segments.retained(d) == [0, 2, 3]


def test_unsafe_archive_and_existing_bundle_are_refused(tmp_path, small):
    d, state = tmp_path / 'gait', tmp_path / 'state'
    state.mkdir(mode=0o700)
    emit_n(d, 4)
    loose = tmp_path / 'loose'
    loose.mkdir(mode=0o755)
    os.chmod(loose, 0o755)
    with pytest.raises(ValueError, match='unsafe audit archive'):
        segments.export_sealed(d, loose, state)
    archive = tmp_path / 'archive'
    archive.mkdir(mode=0o700)
    (archive / 'gait-segment-000000.bundle').write_text('existing')
    with pytest.raises(ValueError, match='already exists'):
        segments.export_sealed(d, archive, state)
    assert (archive / 'gait-segment-000000.bundle').read_text() == 'existing'
    assert not (state / segments.WATERMARK_FILE).exists()


def test_audit_sweep_does_nothing_when_export_is_off(tmp_path, small):
    from bgp.federation.retention import Policy
    d, state = tmp_path / 'gait', tmp_path / 'state'
    state.mkdir(mode=0o700)
    emit_n(d, 8)
    off = Policy({'audit': 90}, 'none', None, 'file')
    assert segments.audit_sweep(d, state, off, 2**62) == 0 and segments.retained(d) == [0, 1, 2]
    on = Policy({'audit': 90}, 'directory', tmp_path / 'archive', 'file')
    assert segments.audit_sweep(d, state, on, 2**62) == 1 and segments.retained(d) == [0, 2]


def run_review(a, b, admin, u, plan, home, outcome='verified_success'):
    rid = plan['operation_id']
    row = a.named_prepare(u['engineer'], plan)
    opened = b.named_review(u['reviewer'], {'action': 'review', 'review_id': rid})
    decide(b, u['reviewer'], opened)
    flush(a, admin, home)
    a.named_claim(rid, row['digest'], rid, 0, 'member', current_plan=plan)
    flush(a, admin, home)
    a.named_effect_state(rid, row['digest'], 'member', 'possibly_sent', 'a' * 64)
    a.named_effect_state(rid, row['digest'], 'member', outcome, 'b' * 64)
    flush(a, admin, home)
    return rid


def test_named_head_bridges_pruned_segments_and_reports_pruned_anchor(setup, monkeypatch, tmp_path):  # noqa: F811
    from bgp.federation.audit import named_checkpoint, verify_named_checkpoint
    from bgp.federation.certs import create_self_signed
    monkeypatch.setattr(segments, 'ROTATE_EVENTS', 4)
    a, b, admin, u, plan, _grants, home, _now = setup
    d = home / 'n2n/gait'
    audience = a.manifest.audience if hasattr(a, 'manifest') else [a.authority.installation_id, 1]
    cert, key = create_self_signed('independent-audit-witness')
    run_review(a, b, admin, u, plan, home)
    early = named_checkpoint(d, audience, key.encode())
    for _ in range(3):
        run_review(a, b, admin, u, dict(plan, operation_id=str(__import__('uuid').uuid4())), home)
    late = named_checkpoint(d, audience, key.encode())
    assert len(segments.retained(d)) > 3
    state = tmp_path / 'export-state'
    state.mkdir(mode=0o700)
    segments.export_sealed(d, tmp_path / 'archive', state)
    assert segments.prune_sealed(d, 2**62) >= 2
    # The head is unchanged; it is verified across the gap through the checkpoint chain.
    assert gait.named_head(d, audience) == late['head']
    assert verify_named_checkpoint(d, audience, late, cert.encode()) == late['head']
    if early['head']['sequence'] > 1:
        with pytest.raises(ProtectedError, match='named_audit_checkpoint_pruned'):
            verify_named_checkpoint(d, audience, early, cert.encode())


def test_named_floor_prunes_delivered_pages_but_keeps_live_receipts(setup):  # noqa: F811
    a, b, admin, u, plan, _grants, home, now = setup
    group = hasattr(a, 'manifest')
    run_review(a, b, admin, u, plan, home)
    run_review(a, b, admin, u, dict(plan, operation_id=str(__import__('uuid').uuid4())), home)
    # A third review stays approved: its decision receipt must survive the sweep.
    live = dict(plan, operation_id=str(__import__('uuid').uuid4()))
    row = a.named_prepare(u['engineer'], live)
    decide(b, u['reviewer'], b.named_review(u['reviewer'], {'action': 'review', 'review_id': live['operation_id']}))
    flush(a, admin, home)
    later = now + 1          # events at `now` are older; the live plan (now + 300 s) is not expired

    from bgp.federation import named_reviews as reviews
    from bgp.federation.protected_contract import decode

    def sweep(cutoff, limit=500):
        if group:
            return named_retention.group_floor(a.authority, cutoff, limit, now)
        return named_retention.local_sweep(a.authority, cutoff, limit, now)

    def floor():
        if group:
            return a.authority.store.read(reviews.AUDIT_FLOOR)[0]
        with a.authority.locked() as db:
            found = db.execute('SELECT value FROM named_review_data WHERE key=?', (reviews.AUDIT_FLOOR,)).fetchone()
        return decode(found[0]) if found else None
    assert sweep(now - 1) == 0            # nothing is older than the cutoff yet
    assert sweep(later) > 0
    mark = floor()
    assert mark['sequence'] % reviews.PAGE == 0 and mark['sequence'] > 0
    # The claim for the live review still finds its decision receipt.
    a.named_claim(live['operation_id'], row['digest'], live['operation_id'], 0, 'member', current_plan=live)
    # The audit listing still verifies down to the floor.
    page = a.named_review(u['auditor'], {'action': 'audit', 'from_ms': now - 100, 'to_ms': now + 100, 'limit': 32})
    assert page['events']
