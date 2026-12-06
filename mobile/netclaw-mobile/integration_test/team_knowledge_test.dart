import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:netclaw_mobile/screens/cloud_owner_screen.dart';
import 'package:path_provider/path_provider.dart';

/// Exercise the ordinary named workspace against a private HTTPS Border. A
/// fixture supplies separate author, reviewer and reader credentials.
void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets('three named accounts propose, review, and verify team knowledge', (
    t,
  ) async {
    final dir = await getApplicationDocumentsDirectory();
    final input = File('${dir.path}/r19-input.json');
    await File('${dir.path}/r19-ready').writeAsString('ready');
    final deadline = DateTime.now().add(const Duration(minutes: 3));
    while (!await input.exists()) {
      if (DateTime.now().isAfter(deadline)) {
        throw StateError('Private fixture unavailable');
      }
      await Future<void>.delayed(const Duration(milliseconds: 200));
    }
    final cfg = jsonDecode(await input.readAsString()) as Map<String, dynamic>;
    await input.delete();
    SecurityContext.defaultContext.setTrustedCertificatesBytes(
      utf8.encode(cfg['ca']),
    );
    await t.pumpWidget(const MaterialApp(home: CloudOwnerScreen()));
    await t.pumpAndSettle();
    Finder field(String label) => find.byWidgetPredicate(
      (w) => w is TextField && w.decoration?.labelText == label,
    );
    Future<void> wait(Finder f) async {
      final end = DateTime.now().add(const Duration(seconds: 35));
      while (f.evaluate().isEmpty && DateTime.now().isBefore(end)) {
        await t.pump(const Duration(milliseconds: 100));
        await Future<void>.delayed(const Duration(milliseconds: 100));
      }
      expect(f, findsWidgets);
    }

    Future<void> hit(Finder f) async {
      await wait(f);
      await Scrollable.ensureVisible(f.first.evaluate().first, alignment: 0.4);
      await t.pumpAndSettle();
      await t.tap(f.first);
      await t.pumpAndSettle();
    }

    Future<void> type(Finder f, String value) async {
      await wait(f);
      await t.ensureVisible(f.first);
      await t.enterText(f.first, value);
      await t.pump();
    }

    var lastSignIn = DateTime.fromMillisecondsSinceEpoch(0);
    Future<void> login(String name) async {
      final remaining = lastSignIn
          .add(const Duration(seconds: 15))
          .difference(DateTime.now());
      if (!remaining.isNegative) await Future<void>.delayed(remaining);
      lastSignIn = DateTime.now();
      await type(find.byKey(const ValueKey('cloud-origin')), cfg['origin']);
      await type(
        find.byKey(const ValueKey('cloud-installation')),
        cfg['installation'],
      );
      await hit(find.text('Verify cloud Border'));
      await type(field('Border username'), name);
      await type(find.byKey(const ValueKey('cloud-ticket')), cfg[name]);
      await hit(find.text('Sign in'));
      await hit(find.text('Private workspace'));
      await hit(find.text('Team knowledge'));
    }

    final author = cfg['author'] as String,
        reviewer = cfg['reviewer'] as String,
        reader = cfg['reader'] as String;
    final title =
        'Mobile ISE session recovery ${DateTime.now().millisecondsSinceEpoch}';
    const summary =
        'Recurring campus EAP-TLS authentication failures reported ISE failure 12514 after a trust store change.';
    const remedy =
        'Review the supplicant trust store and restore the intended trust anchor.';
    final steps = <String>[];
    Future<void> mark(String step, {bool complete = false}) async {
      steps.add(step);
      await File('${dir.path}/r19-result.json').writeAsString(
        jsonEncode({
          'client': 'running Flutter CloudOwnerScreen on iOS',
          'steps': steps,
          'complete': complete,
        }),
        flush: true,
      );
    }

    Finder text(String value) => find.text(value);
    Future<void> draft(String name, {bool manual = false}) async {
      await hit(
        text(manual ? 'Choose personal memory' : 'Suggest a personal finding'),
      );
      await wait(
        text(manual ? 'Choose personal memory' : 'Private suggestions'),
      );
      final source = find
          .descendant(
            of: find.byType(ListTile),
            matching: find.textContaining('$author investigated'),
          )
          .first;
      await hit(source);
      await type(field('Title'), name);
      await type(field('Summary'), summary);
      await type(field('Proposed recommendation'), remedy);
      await type(field('Technologies (comma separated)'), 'ISE, RADIUS');
      await type(field('Verification profile'), cfg['profile']);
      await hit(text('Preview for team'));
      await wait(text('Confirm what the team will receive'));
      for (final v in [
        'title · $name',
        'summary · $summary',
        'recommendation · $remedy',
        'audience · knowledge:team',
      ]) {
        expect(text(v), findsOneWidget);
      }
    }

    Future<void> search() async {
      await type(
        field('Search published knowledge'),
        'campus certificate authentication intermittently fails',
      );
      await hit(text('Search team knowledge'));
      await wait(text('Published search results'));
    }

    final recommendation = text('recommendation · $remedy');
    await login(author);
    await draft('$title discarded');
    await hit(text('Back to team knowledge'));
    await hit(text('Sign out'));
    await login(reviewer);
    await hit(text('Assigned reviews'));
    await wait(text('Review assignments'));
    expect(text('$title discarded'), findsNothing);
    await hit(text('Sign out'));
    await mark(
      'A cancelled owner preview did not reach the independent reviewer',
    );
    await login(author);
    await draft(title, manual: true);
    await hit(text('Submit to independent review'));
    await wait(find.textContaining('Proposal pending'));
    await hit(text('Sign out'));
    await login(reader);
    await search();
    expect(text(title), findsNothing);
    await hit(text('Sign out'));
    await mark(
      'Pending proposals were invisible to an ordinary reader after switching accounts',
    );
    await login(reviewer);
    await hit(text('Assigned reviews'));
    await hit(text(title));
    expect(recommendation, findsOneWidget);
    expect(find.textContaining('digest · '), findsOneWidget);
    await hit(text('Approve publication'));
    await wait(find.textContaining('Decision recorded.'));
    await hit(text('Sign out'));
    await mark(
      'Independent account inspected the exact proposal and approved publication',
    );
    await login(reader);
    await search();
    await hit(text(title));
    for (final key in [
      'source',
      'reviewer',
      'confidence',
      'reason',
      'devices',
    ]) {
      expect(find.textContaining('$key · '), findsWidgets);
    }
    expect(recommendation, findsNothing);
    await hit(text('Verify applicability'));
    await wait(recommendation);
    expect(text('verified · true'), findsOneWidget);
    expect(find.textContaining('checkedAt · '), findsOneWidget);
    await hit(text('Sign out'));
    expect(recommendation, findsNothing);
    await mark(
      'Reader saw provenance and received the remedy only after a fresh verified check',
      complete: true,
    );
    await Future<void>.delayed(const Duration(seconds: 3));
  });
}
