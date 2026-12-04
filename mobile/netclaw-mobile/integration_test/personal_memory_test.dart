import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:netclaw_mobile/screens/cloud_owner_screen.dart';
import 'package:path_provider/path_provider.dart';

/// Exercise the ordinary named workspace against a private HTTPS Border. A
/// fixture supplies two credentials and their pre-existing synthetic findings.
void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets('two named accounts manage their personal memories', (t) async {
    final dir = await getApplicationDocumentsDirectory();
    final input = File('${dir.path}/r18-input.json');
    await File('${dir.path}/r18-ready').writeAsString('ready');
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

    Future<void> login(String name) async {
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
      await hit(find.text('Personal memory'));
    }

    final first = cfg['first'] as String, second = cfg['second'] as String;
    final corrected =
        'Validated personal memory ${DateTime.now().microsecondsSinceEpoch}';
    await login(first);
    Finder own(String name) => find.descendant(
      of: find.byType(ListTile),
      matching: find.textContaining(name),
    );
    await hit(own(first));
    await wait(find.textContaining('Source conversation'));
    await type(field('Search personal memories'), 'Amber cable');
    await hit(find.text('Search memories'));
    await hit(own(first));
    await hit(find.text('Correct memory'));
    await type(field('Corrected memory'), corrected);
    await hit(find.text('Save correction'));
    await type(field('Search personal memories'), '');
    await hit(find.text('Refresh memories'));
    await wait(own(corrected));

    // Observe the file handed to the platform share API without publishing it.
    File? exported;
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    const share = MethodChannel('dev.fluttercommunity.plus/share');
    messenger.setMockMethodCallHandler(share, (call) async {
      expect(call.method, 'share');
      final paths = call.arguments['paths'] as List;
      exported = File(paths.single as String);
      final document = jsonDecode(await exported!.readAsString());
      expect(document['schemaVersion'], 1);
      expect(
        document['memories'].where((m) => m['content'] == corrected),
        hasLength(1),
      );
      expect(jsonEncode(document), isNot(contains(second)));
      return 'test-export-destination';
    });
    try {
      await hit(find.text('Export personal memories'));
    } finally {
      messenger.setMockMethodCallHandler(share, null);
    }
    expect(exported, isNotNull);
    expect(await exported!.exists(), isFalse);
    await hit(own(corrected));
    await hit(find.text('Erase memory'));
    await hit(find.text('Cancel'));
    await wait(own(corrected));
    await hit(find.text('Sign out'));
    expect(find.text(corrected), findsNothing);
    await login(second);
    await wait(own(second));
    expect(own(corrected), findsNothing);
    await type(field('Search personal memories'), corrected);
    await hit(find.text('Search memories'));
    await wait(find.text('No memories found.'));
    await hit(find.text('Sign out'));
    await login(first);
    await hit(own(corrected));
    await hit(find.text('Erase memory'));
    await hit(find.text('Confirm erasure'));
    await wait(find.text('No memories found.'));
    await hit(find.text('Sign out'));
    await File('${dir.path}/r18-result.json').writeAsString(
      jsonEncode({
        'client': 'running Flutter CloudOwnerScreen on iOS',
        'two_accounts': true,
        'read_search_correct_erase': true,
        'erasure_cancel': true,
        'switch_clears': true,
        'export_file_checked_and_retired_at_platform_boundary': true,
      }),
    );
    await Future<void>.delayed(const Duration(seconds: 3));
  });
}
