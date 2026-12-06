import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/cloud/resource_review.dart';

void main() {
  final row = <String, dynamic>{
    'review_id': 'reference',
    'revision': 1,
    'digest': 'a' * 64,
    'requester': 'user-a',
    'action': 'execute',
    'targets': ['site/device-1'],
    'summary': 'exact operation',
    'change_ref': 'CHG1',
    'expires_ms': 300,
    'state': 'pending',
    'confirmation': 'private-confirmation',
  };
  for (final stage in [
    'approved',
    'cancel',
    'self',
    'revoked',
    'changed',
    'expired',
    'lost_reply',
  ]) {
    test('Mobile named review $stage', () async {
      final reviewed = reviewDetails(row, 'reference'), actions = <String>[];
      expect(reviewed.containsKey('confirmation'), isFalse);
      var claimed = false;
      Future<Json?> attempt() => confirmNamedDecision(
        subject: stage == 'self' ? 'user-a' : 'user-b',
        reviewed: reviewed,
        decision: 'approve',
        authenticate: () async => stage == 'cancel' ? null : 'passcode',
        now: () =>
            DateTime.fromMillisecondsSinceEpoch(stage == 'expired' ? 301 : 100),
        call: (body) async {
          actions.add(body['action']);
          if (body['action'] == 'capabilities') {
            return {
              'schema': 1,
              'actions': stage == 'revoked' ? [] : ['decide'],
            };
          }
          if (body['action'] == 'review') {
            return {...row, 'revision': stage == 'changed' ? 2 : 1};
          }
          expect(claimed, isTrue);
          expect(body['confirmation'], row['confirmation']);
          expect(body['confirmation_method'], 'passcode'); // spec 209 FR-034
          if (stage == 'lost_reply') throw StateError('Unknown');
          return {'state': 'approved'};
        },
        markSent: (id, revision) async {
          if (claimed) throw StateError('Already sent');
          claimed = true;
        },
      );
      if (stage == 'approved') {
        expect((await attempt())?['state'], 'approved');
      } else if (stage == 'cancel') {
        expect(await attempt(), isNull);
        expect(actions, isEmpty);
      } else {
        await expectLater(attempt(), throwsA(anything));
        if (stage == 'lost_reply') {
          await expectLater(attempt(), throwsA(anything));
        }
      }
      expect(
        actions.where((a) => a == 'decide').length,
        ['approved', 'lost_reply'].contains(stage) ? 1 : 0,
      );
    });
  }

  test(
    'Mobile approved execution requires current exact intent and biometric, then fences uncertainty',
    () async {
      final approved = reviewDetails({
        ...row,
        'state': 'approved',
      }, 'reference');
      var calls = 0, sent = false;
      Future<Json?> attempt(
        bool localMatch, {
        String subject = 'user-a',
        bool changed = false,
      }) => confirmNamedExecution(
        subject: subject,
        reviewed: approved,
        authenticate: () async => localMatch,
        now: () => DateTime.fromMillisecondsSinceEpoch(100),
        call: (request) async {
          switch (request['action']) {
            case 'capabilities':
              return {
                'schema': 1,
                'actions': ['execute'],
              };
            case 'status':
              return {...approved, if (changed) 'summary': 'Changed'};
            default:
              expect(request, {
                'action': 'execute',
                'review_id': 'reference',
                'digest': row['digest'],
                'revision': 1,
              });
              expect(sent, isTrue);
              calls++;
              throw StateError('Lost reply');
          }
        },
        markSent: (id) async {
          if (sent) throw StateError('Original status only');
          sent = true;
        },
      );
      expect(await attempt(false), isNull);
      await expectLater(attempt(true, subject: 'user-b'), throwsA(anything));
      await expectLater(attempt(true, changed: true), throwsA(anything));
      expect(sent, isFalse);
      await expectLater(attempt(true), throwsA(anything));
      await expectLater(attempt(true), throwsA(anything));
      expect(calls, 1);
      expect(
        executionStatus({
          'review_id': 'reference',
          'state': 'unknown',
          'raw': 'secret',
        }, 'reference'),
        {'review_id': 'reference', 'state': 'unknown'},
      );
    },
  );
}
