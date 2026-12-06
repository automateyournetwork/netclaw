import 'dart:convert';
import 'dart:io';

import 'package:app_links/app_links.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/ncfed/device_deep_link.dart';
import 'package:netclaw_mobile/screens/cloud_owner_screen.dart';
import 'package:path_provider/path_provider.dart';

class _ObservationTransport extends HttpsOwnerTransport {
  int decisionRequests = 0;
  @override
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  ) {
    if (uri.path == '/api/hud/operator/access' && body?['action'] == 'decide') {
      decisionRequests++;
    }
    return super.send(uri, method, headers, body);
  }
}

/// Run against a fresh, isolated Border and simulator. The operator provisions an
/// assigned review and supplies credentials in Documents/r17-input.json after
/// launch. A simulator biometric match (or enrolled physical biometric) confirms
/// the exact review. The app records only the observed outcome.
void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'independent named reviewer sees and confirms an exact change',
    (t) async {
      final dir = await getApplicationDocumentsDirectory();
      final input = File('${dir.path}/r17-input.json');
      await File('${dir.path}/r17-ready').writeAsString('ready');
      final deadline = DateTime.now().add(const Duration(minutes: 3));
      while (!await input.exists()) {
        if (DateTime.now().isAfter(deadline)) {
          throw StateError('Qualification input unavailable');
        }
        await Future<void>.delayed(const Duration(milliseconds: 250));
      }
      final config = jsonDecode(await input.readAsString()) as Json;
      await input.delete();
      SecurityContext.defaultContext.setTrustedCertificatesBytes(
        utf8.encode(config['ca']),
      );
      final observed = _ObservationTransport();
      final client = CloudOwnerClient(
        CloudProfile(config['origin'], config['installation']),
        transport: observed,
      );
      await client.initialize();
      await client.login(config['password'], username: config['username']);
      expect(client.resourceAccess, isTrue);
      final subject = client.principal!['subject'] as String;
      final id = config['review_id'] as String;
      await t.pumpWidget(
        MaterialApp(home: CloudOwnerScreen(initialClient: client)),
      );
      Future<void> wait(Finder f) async {
        final end = DateTime.now().add(const Duration(seconds: 60));
        while (f.evaluate().isEmpty) {
          if (DateTime.now().isAfter(end)) {
            throw StateError(
              'Expected resource access control was unavailable',
            );
          }
          await t.pump(const Duration(milliseconds: 150));
        }
      }

      Future<void> hit(Finder f) async {
        await wait(f);
        await t.ensureVisible(f.first);
        await t.tap(f.first);
        await t.pump(const Duration(milliseconds: 400));
      }

      await hit(find.text('Resource access'));
      await hit(find.text('Assigned reviews'));
      final revision = config['revision'] ?? 1;
      await hit(find.text('$id · revision $revision'));
      if (config['cancel_and_check_links'] == true) {
        final links = <String>[];
        final subscription = AppLinks().uriLinkStream.listen(
          (uri) => links.add(uri.toString()),
        );
        try {
          await hit(find.text('Approve revision $revision'));
          await File('${dir.path}/r17-review-visible').writeAsString('ready');
          final restored = File('${dir.path}/r17-resumed');
          final end = DateTime.now().add(const Duration(seconds: 45));
          while (!await restored.exists() && DateTime.now().isBefore(end)) {
            await t.pump(const Duration(milliseconds: 200));
          }
          expect(await restored.exists(), isTrue);
          final requester = CloudOwnerClient(
            CloudProfile(config['origin'], config['installation']),
            transport: observed,
          );
          await requester.initialize();
          await requester.login(
            config['requester_password'],
            username: config['requester_name'],
          );
          final original = await requester.resourceCall(
            requester.principal!['subject'],
            {'action': 'status', 'review_id': id},
          );
          expect(original['state'], 'pending');
          expect(observed.decisionRequests, 0);
          await File('${dir.path}/r17-cancel.json').writeAsString(
            jsonEncode({
              'osInterruptedReview': true,
              'originalStatus': original['state'],
              'decisionRequests': observed.decisionRequests,
              'observedLinks': links.length,
            }),
          );
          await Future<void>.delayed(const Duration(seconds: 2));
          if (config['require_os_links'] == true) {
            expect(links, [
              'netclaw://approvals/substitute?decision=approve',
              'netclaw://approvals',
            ]);
            expect(links.map(isApprovalsDeepLink), [false, true]);
          }
          await File('${dir.path}/r17-result.json').writeAsString(
            jsonEncode({
              'osInterruptedReview': true,
              'incomingOSLinks': links.length,
              'reviewSubstitutionRejected':
                  links.length == 2 &&
                  !isApprovalsDeepLink(links[0]) &&
                  isApprovalsDeepLink(links[1]),
              'originalStatus': original['state'],
              'decisionRequests': observed.decisionRequests,
            }),
          );
          await Future<void>.delayed(const Duration(seconds: 2));
          return;
        } finally {
          await subscription.cancel();
        }
      }
      await File('${dir.path}/r17-review-visible').writeAsString('ready');
      await hit(find.text('Approve revision $revision'));
      if (config['revoke_at_confirmation'] == true) {
        final end = DateTime.now().add(const Duration(seconds: 60));
        while (client.authenticated && DateTime.now().isBefore(end)) {
          await t.pump(const Duration(milliseconds: 200));
        }
        expect(client.authenticated, isFalse);
        expect(observed.decisionRequests, 0);
        await File('${dir.path}/r17-result.json').writeAsString(
          jsonEncode({
            'nativeInbox': true,
            'accountRevokedDuringConfirmation': true,
            'decisionRequests': observed.decisionRequests,
          }),
        );
        await Future<void>.delayed(const Duration(seconds: 2));
        return;
      }
      await wait(find.textContaining('"state": "approved"'));
      final original = await client.resourceCall(subject, {
        'action': 'status',
        'review_id': id,
      });
      expect(original['state'], 'approved');
      expect(observed.decisionRequests, 1);
      expect(original['requester'], isNot(subject));
      await File('${dir.path}/r17-result.json').writeAsString(
        jsonEncode({
          'independentReviewer': true,
          'nativeInbox': true,
          'localConfirmation': true,
          'originalStatus': original['state'],
        }),
      );
      await client.logout();
      await Future<void>.delayed(const Duration(seconds: 2));
    },
    timeout: const Timeout(Duration(minutes: 6)),
  );
}
