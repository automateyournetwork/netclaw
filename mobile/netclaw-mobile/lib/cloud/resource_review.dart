import 'dart:convert';
import 'owner_client.dart';

List<String> resourceActions(Json value) {
  final rows = value['actions'];
  if (value['schema'] != 1 ||
      rows is! List ||
      rows.length > 64 ||
      rows.any((a) => a is! String)) {
    throw const CloudOwnerError('invalid_response');
  }
  return rows.cast<String>();
}

Json reviewDetails(Json row, String expected) {
  final targets = row['targets'];
  if (row['review_id'] != expected ||
      row['revision'] is! int ||
      row['revision'] < 0 ||
      row['requester'] is! String ||
      row['action'] is! String ||
      targets is! List ||
      targets.isEmpty ||
      targets.length > 128 ||
      targets.any((t) => t is! String || t.isEmpty || t.length > 255) ||
      row['digest'] is! String ||
      !RegExp(r'^[a-f0-9]{64}$').hasMatch(row['digest']) ||
      row['summary'] is! String ||
      row['summary'].length > 8192 ||
      row['expires_ms'] is! int ||
      row['state'] is! String ||
      row['change_ref'] != null && row['change_ref'] is! String) {
    throw const CloudOwnerError('invalid_response');
  }
  return {
    for (final k in [
      'review_id',
      'revision',
      'digest',
      'requester',
      'action',
      'targets',
      'summary',
      'change_ref',
      'expires_ms',
      'state',
    ])
      k: row[k],
  };
}

Future<Json?> confirmNamedDecision({
  required String subject,
  required Json reviewed,
  required String decision,
  required Future<String?> Function() authenticate,
  required Future<Json> Function(Json) call,
  required Future<void> Function(String, int) markSent,
  required DateTime Function() now,
}) async {
  if (subject == reviewed['requester'] ||
      !['approve', 'reject'].contains(decision)) {
    throw const CloudOwnerError('request_refused');
  }
  final method = await authenticate();
  if (method == null) return null;
  if (!resourceActions(
    await call({'action': 'capabilities'}),
  ).contains('decide')) {
    throw const CloudOwnerError('request_refused');
  }
  final id = reviewed['review_id'] as String;
  final fresh = await call({'action': 'review', 'review_id': id});
  if (jsonEncode(reviewDetails(fresh, id)) != jsonEncode(reviewed) ||
      fresh['state'] != 'pending' ||
      fresh['expires_ms'] <= now().millisecondsSinceEpoch ||
      fresh['confirmation'] is! String ||
      fresh['confirmation'].isEmpty ||
      fresh['confirmation'].length > 2048) {
    throw const CloudOwnerError('review_changed');
  }
  await markSent(id, fresh['revision']);
  return call({
    'action': 'decide',
    'review_id': id,
    'revision': fresh['revision'],
    'digest': fresh['digest'],
    'confirmation': fresh['confirmation'],
    'decision': decision,
    'confirmation_method': method,
  });
}

Json executionStatus(Json value, String id) {
  final evidence = value['evidence_sha256'];
  if (value['review_id'] != id ||
      ![
        'dispatch_pending',
        'refused',
        'unknown',
        'verified_failure',
        'verified_success',
      ].contains(value['state']) ||
      (evidence != null &&
          (evidence is! String ||
              !RegExp(r'^[a-f0-9]{64}$').hasMatch(evidence)))) {
    throw const CloudOwnerError('invalid_response');
  }
  return {
    'review_id': id,
    'state': value['state'],
    'evidence_sha256': ?evidence,
  };
}

Future<Json?> confirmNamedExecution({
  required String subject,
  required Json reviewed,
  required Future<bool> Function() authenticate,
  required Future<Json> Function(Json) call,
  required Future<void> Function(String) markSent,
  required DateTime Function() now,
}) async {
  if (subject != reviewed['requester'] ||
      reviewed['state'] != 'approved' ||
      reviewed['action'] != 'execute') {
    throw const CloudOwnerError('request_refused');
  }
  if (!await authenticate()) return null;
  if (!resourceActions(
    await call({'action': 'capabilities'}),
  ).contains('execute')) {
    throw const CloudOwnerError('request_refused');
  }
  final id = reviewed['review_id'] as String;
  final fresh = reviewDetails(
    await call({'action': 'status', 'review_id': id}),
    id,
  );
  if (jsonEncode(fresh) != jsonEncode(reviewed) ||
      fresh['expires_ms'] <= now().millisecondsSinceEpoch) {
    throw const CloudOwnerError('review_changed');
  }
  await markSent(id);
  return executionStatus(
    await call({
      'action': 'execute',
      'review_id': id,
      'revision': fresh['revision'],
      'digest': fresh['digest'],
    }),
    id,
  );
}
