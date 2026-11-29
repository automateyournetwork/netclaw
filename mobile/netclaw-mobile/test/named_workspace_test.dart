import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/screens/cloud_owner_screen.dart';
import 'border_accounts_test.dart' show AccountTransport;
import 'cloud_owner_test.dart' show MemoryOwnerStore, profile, token;

class WorkspaceTransport extends AccountTransport {
  final entries = <Json>[];
  Completer<void>? hold, entered;
  final attempts = <Json>[];
  bool loseNextMutation = false;
  bool staleRevision = false;
  @override
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  ) async {
    if (uri.path == '/api/hud/workspace') {
      expect(headers['Cookie'], contains(token));
      expect(headers['X-NetClaw-CSRF'], token);
      if (method == 'GET') {
        entered?.complete();
        if (hold != null) await hold!.future;
        return OwnerResponse(200, {
          'items': entries.map((e) => {...e}..remove('content')).toList(),
        });
      }
      expect(headers['Origin'], profile.origin);
      if (['create', 'revise'].contains(body?['action'])) {
        attempts.add(Map.of(body!));
        if (loseNextMutation) {
          loseNextMutation = false;
          throw const CloudOwnerError('transport_uncertain');
        }
      }
      if (body?['action'] == 'revise') {
        if (staleRevision) {
          return OwnerResponse(409, {
            'code': 'workspace_revision_changed',
            'admission': 'not_submitted',
          });
        }
        expect(body!['revision'], entries.single['revision']);
        entries.single['content'] = body['content'];
        entries.single['revision'] = '00000000-0000-4000-8000-000000000204';
        return OwnerResponse(200, {'id': entries.single['id']});
      }
      if (body?['action'] == 'create') {
        expect(body!.containsKey('subject'), false);
        expect(body['nonce'], matches(r'^[a-f0-9-]{36}$'));
        entries.add({
          'id': '00000000-0000-4000-8000-000000000203',
          'kind': body['kind'],
          'title': body['title'],
          'parent': body['parent'],
          'state': 'ready',
          'content': body['content'],
        });
        return OwnerResponse(200, {'id': entries.last['id']});
      }
      if (body?['action'] == 'read') {
        return OwnerResponse(200, {'item': entries.single});
      }
      throw StateError('Unexpected workspace request');
    }
    final original = await super.send(uri, method, headers, body);
    if (uri.path == '/api/runtime') {
      return OwnerResponse(200, {
        ...original.body,
        'capabilities': <String, dynamic>{
          ...original.body['capabilities'],
          'privateWorkspace': <String, dynamic>{'schema': 1},
        },
      });
    }
    return original;
  }
}

class NativeHttpOverrides extends HttpOverrides {}

void main() {
  test('actual HTTPS transport sends Unicode revisions as UTF-8 JSON', () async {
    final fixture = await Directory.systemTemp.createTemp(
      'workspace-encoding-',
    );
    addTearDown(() => fixture.delete(recursive: true));
    String at(String name) => '${fixture.path}/$name';
    Future<void> issue(List<String> args) async {
      final result = await Process.run('openssl', args);
      expect(result.exitCode, 0, reason: result.stderr.toString());
    }

    await issue([
      'req',
      '-x509',
      '-newkey',
      'rsa:2048',
      '-nodes',
      '-days',
      '1',
      '-subj',
      '/CN=Workspace fixture CA',
      '-addext',
      'basicConstraints=critical,CA:TRUE',
      '-keyout',
      at('ca.key'),
      '-out',
      at('ca.pem'),
    ]);
    await issue([
      'req',
      '-new',
      '-newkey',
      'rsa:2048',
      '-nodes',
      '-subj',
      '/CN=localhost',
      '-keyout',
      at('server.key'),
      '-out',
      at('server.csr'),
    ]);
    await File(at('leaf.cnf')).writeAsString(
      'basicConstraints=critical,CA:FALSE\nsubjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n',
    );
    await issue([
      'x509',
      '-req',
      '-in',
      at('server.csr'),
      '-CA',
      at('ca.pem'),
      '-CAkey',
      at('ca.key'),
      '-CAcreateserial',
      '-days',
      '1',
      '-extfile',
      at('leaf.cnf'),
      '-out',
      at('server.pem'),
    ]);
    final identity = SecurityContext()
      ..useCertificateChain(at('server.pem'))
      ..usePrivateKey(at('server.key'));
    final server = await HttpServer.bindSecure(
      InternetAddress.loopbackIPv4,
      0,
      identity,
    );
    addTearDown(() => server.close(force: true));
    const content = 'Member → Border\nÉquipe 🔎';
    final receive = server.first.then((request) async {
      final body = jsonDecode(await utf8.decoder.bind(request).join());
      request.response.headers.contentType = ContentType.json;
      request.response.write('{"saved":true}');
      await request.response.close();
      return body;
    });
    final trust = SecurityContext()..setTrustedCertificates(at('ca.pem'));
    final reply = await HttpOverrides.runZoned(
      () => HttpsOwnerTransport().send(
        Uri.parse('https://127.0.0.1:${server.port}/api/hud/workspace'),
        'POST',
        {'Content-Type': 'application/json'},
        {'action': 'revise', 'content': content},
      ),
      createHttpClient: (_) =>
          NativeHttpOverrides().createHttpClient(trust)
            ..findProxy = (_) => 'DIRECT',
    );
    expect((await receive)['content'], content);
    expect(reply.body['saved'], true);
  });
  testWidgets(
    'ordinary named account creates and reads a conversation from the Mobile workspace',
    (t) async {
      final tr = WorkspaceTransport()..admin = false,
          store = MemoryOwnerStore(),
          client = CloudOwnerClient(profile, store: store, transport: tr);
      await client.initialize();
      await client.login('initial-example-password', username: 'engineer');
      await t.pumpWidget(
        MaterialApp(home: CloudOwnerScreen(initialClient: client)),
      );
      await t.pumpAndSettle();
      await t.tap(find.text('Private workspace'));
      await t.pumpAndSettle();
      Finder field(String label) => find.byWidgetPredicate(
        (w) => w is TextField && w.decoration?.labelText == label,
      );
      await t.enterText(field('Workspace title'), 'Private investigation');
      await t.enterText(field('Item content'), 'Only my findings');
      final create = find.text('Create conversation');
      await t.ensureVisible(create);
      await t.tap(create);
      await t.pumpAndSettle();
      expect(tr.entries.single['content'], 'Only my findings');
      expect(find.text('Only my findings'), findsOneWidget);
      expect(
        store.values.values.join('|'),
        isNot(contains('Only my findings')),
      );
      await t.pumpWidget(const SizedBox());
    },
  );
  test(
    'unknown requests retain opaque references, exact payload retry and an independent next admission',
    () async {
      final tr = WorkspaceTransport(),
          store = MemoryOwnerStore(),
          client = CloudOwnerClient(profile, store: store, transport: tr);
      await client.initialize();
      await client.login('initial-example-password', username: 'engineer');
      final String subject = client.principal!['subject'];
      final intent = <String, dynamic>{
        'action': 'create',
        'kind': 'conversation',
        'parent': null,
        'title': 'Private case',
        'content': 'First private draft',
      };
      tr.loseNextMutation = true;
      await expectLater(
        client.submitWorkspace(subject, intent),
        throwsA(isA<CloudOwnerError>()),
      );
      final nonce = (await client.workspaceReferences(subject)).single;
      expect(client.hasWorkspaceDraft(subject, nonce), isTrue);
      expect(
        store.values.values.join('|'),
        isNot(contains('First private draft')),
      );
      await client.submitWorkspace(subject, {
        ...intent,
        'content': 'Independent work',
      });
      expect(await client.workspaceReferences(subject), [nonce]);
      await client.retryWorkspace(subject, nonce);
      expect(tr.attempts.first, tr.attempts.last);
      expect(await client.workspaceReferences(subject), isEmpty);
      tr.loseNextMutation = true;
      await expectLater(
        client.submitWorkspace(subject, intent),
        throwsA(isA<CloudOwnerError>()),
      );
      final old = (await client.workspaceReferences(subject)).single;
      await client.logout();
      expect(client.hasWorkspaceDraft(subject, old), isFalse);
    },
  );
  testWidgets(
    'in-place text file edit sends original ID and revision from Mobile controls',
    (t) async {
      const id = '00000000-0000-4000-8000-000000000203';
      final tr = WorkspaceTransport()
        ..entries.add({
          'kind': 'file',
          'title': 'My file',
          'id': id,
          'revision': id,
          'state': 'saved',
          'content': 'First text',
          'parent': null,
        });
      final client = CloudOwnerClient(
        profile,
        store: MemoryOwnerStore(),
        transport: tr,
      );
      await client.initialize();
      await client.login('initial-example-password', username: 'engineer');
      await t.pumpWidget(
        MaterialApp(home: CloudOwnerScreen(initialClient: client)),
      );
      await t.pumpAndSettle();
      Future<void> hit(String name) async {
        final target = find.text(name).first;
        await t.ensureVisible(target);
        await t.tap(target);
        await t.pumpAndSettle();
      }

      await hit('Private workspace');
      await hit('My file');
      await hit('Edit file');
      final editor = find.byWidgetPredicate(
        (w) => w is TextField && w.decoration?.labelText == 'Revised content',
      );
      await t.enterText(editor, 'Second text');
      await t.pumpAndSettle();
      expect(
        t
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, 'Save changes'),
            )
            .onPressed,
        isNotNull,
      );
      await hit('Save changes');
      expect(tr.attempts.single['action'], 'revise');
      expect(tr.attempts.single['id'], id);
      expect(tr.attempts.single['revision'], id);
      expect(find.text('Second text'), findsOneWidget);
      tr.staleRevision = true;
      await hit('Edit file');
      await t.enterText(editor, 'Conflicting draft');
      await t.pumpAndSettle();
      await hit('Save changes');
      expect(
        find.text('This item has changed. Reopen it before editing again.'),
        findsOneWidget,
      );
      expect(
        await client.workspaceReferences(client.principal!['subject']),
        isEmpty,
      );
      await t.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'expired Mobile session drops an open private reader without user input',
    (t) async {
      const id = '00000000-0000-4000-8000-000000000203';
      var now = DateTime.now();
      final tr = WorkspaceTransport()
        ..entries.add({
          'id': id,
          'kind': 'conversation',
          'state': 'saved',
          'parent': null,
          'title': 'My incident',
          'content': 'Private observation',
        });
      final client = CloudOwnerClient(
        profile,
        store: MemoryOwnerStore(),
        transport: tr,
        now: () => now,
      );
      await client.initialize();
      await client.login('initial-example-password', username: 'engineer');
      await t.pumpWidget(
        MaterialApp(home: CloudOwnerScreen(initialClient: client)),
      );
      await t.pumpAndSettle();
      await t.tap(find.text('Private workspace'));
      await t.pumpAndSettle();
      await t.ensureVisible(find.text('My incident'));
      await t.tap(find.text('My incident'));
      await t.pumpAndSettle();
      expect(find.text('Private observation'), findsOneWidget);
      now = DateTime.fromMillisecondsSinceEpoch(
        (client.session!['expires_ms'] as int) + 1,
      );
      await t.pump(const Duration(seconds: 16));
      await t.pump();
      expect(find.text('Private observation'), findsNothing);
      expect(find.text('My incident'), findsNothing);
      await t.pumpWidget(const SizedBox());
    },
  );
  test(
    'suspend discards a delayed workspace reply even with the same current profile',
    () async {
      final tr = WorkspaceTransport(),
          client = CloudOwnerClient(
            profile,
            store: MemoryOwnerStore(),
            transport: tr,
          );
      await client.initialize();
      await client.login('initial-example-password', username: 'engineer');
      tr.hold = Completer<void>();
      tr.entered = Completer<void>();
      final response = client.workspace(client.principal!['subject']);
      await tr.entered!.future;
      client.suspend();
      tr.hold!.complete();
      await expectLater(response, throwsA(isA<CloudOwnerError>()));
      expect(client.workspaceAccess, false);
    },
  );
}
