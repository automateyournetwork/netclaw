import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/ncfed/pending_approval_store.dart';

/// Spec 211 / F-066: one half-written line must not drop every queued approval.
void main() {
  test('a truncated line is skipped and the intact approvals still drain', () async {
    final dir = await Directory.systemTemp.createTemp('ncfed_pending_approval_211_');
    addTearDown(() => dir.delete(recursive: true));

    final store = PendingApprovalStore(dir);
    await store.append({'approval_id': 1});
    await store.append({'approval_id': 2});
    // Simulate an append interrupted mid-write.
    await File('${dir.path}/ncfed_pending_approvals.jsonl')
        .writeAsString('{"approval_id": 3, "targ', mode: FileMode.append, flush: true);

    final drained = await store.loadAndClear();
    expect(drained.map((p) => p['approval_id']), [1, 2]);
    expect(await store.loadAndClear(), isEmpty);
  });

  test('a line that is valid JSON but not an object is skipped, not thrown', () async {
    final dir = await Directory.systemTemp.createTemp('ncfed_pending_approval_211_');
    addTearDown(() => dir.delete(recursive: true));

    final store = PendingApprovalStore(dir);
    await File('${dir.path}/ncfed_pending_approvals.jsonl')
        .writeAsString('[1,2]\n"x"\n', flush: true);
    await store.append({'approval_id': 9});

    final drained = await store.loadAndClear();
    expect(drained.map((p) => p['approval_id']), [9]);
  });
}
