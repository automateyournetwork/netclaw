import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/screens/personal_memory_panel.dart';
import 'cloud_owner_test.dart' show MemoryOwnerStore, profile;
import 'named_workspace_test.dart' show WorkspaceTransport;

class _MemoryTransport extends WorkspaceTransport {
  final Json record;
  final changes = <Json>[];
  _MemoryTransport(this.record);

  @override
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  ) async {
    if (uri.path == '/api/hud/workspace' && body?['action'] == 'memory_list') {
      return OwnerResponse(200, {
        'memories': [record],
      });
    }
    if (uri.path == '/api/hud/workspace' &&
        body?['action'] == 'memory_correct') {
      changes.add({...body!});
      return OwnerResponse(409, {
        'code': 'workspace_revision_changed',
        'admission': 'not_submitted',
      });
    }
    return super.send(uri, method, headers, body);
  }
}

void main() {
  for (final expires in [true, false]) {
    testWidgets(
      expires
          ? 'expiry clears the selected record and correction in place'
          : 'a stale revision clears the draft and never retries a correction',
      (t) async {
        var now = DateTime.now();
        final created = now.millisecondsSinceEpoch;
        const id = '00000000-0000-4000-8000-000000000207',
            revision = '00000000-0000-4000-8000-000000000208';
        final transport = _MemoryTransport({
          'id': id,
          'revision': revision,
          'conversation': id,
          'created': created,
          'expires': created + 4000,
          'content': 'private finding',
        });
        final client = CloudOwnerClient(
          profile,
          transport: transport,
          store: MemoryOwnerStore(),
          now: () => now,
        );
        await client.initialize();
        await client.login('initial-example-password', username: 'user');
        Object? error;
        await t.pumpWidget(
          MaterialApp(
            home: Scaffold(
              body: SingleChildScrollView(
                child: PersonalMemoryPanel(
                  client: client,
                  subject: client.principal!['subject'],
                  busy: false,
                  run: (fn) async {
                    try {
                      await fn();
                    } catch (e) {
                      error = e;
                    }
                  },
                ),
              ),
            ),
          ),
        );
        Future<void> hit(String text) async {
          final item = find.text(text).first;
          await t.ensureVisible(item);
          await t.tap(item);
          await t.pumpAndSettle();
        }

        await hit('Personal memory');
        await hit('private finding');
        await hit('Correct memory');
        final edit = find.widgetWithText(TextField, 'private finding');
        await t.enterText(edit, 'private edit in progress');
        await t.pump();
        if (expires) {
          now = now.add(const Duration(milliseconds: 4000));
          await t.pump(const Duration(milliseconds: 4000));
          await t.pump();
          expect(transport.changes, isEmpty);
        } else {
          await hit('Save correction');
          expect(error, isA<CloudOwnerError>());
          expect(transport.changes, [
            {
              'action': 'memory_correct',
              'id': id,
              'revision': revision,
              'content': 'private edit in progress',
            },
          ]);
        }
        expect(find.text('private finding'), findsNothing);
        expect(find.text('private edit in progress'), findsNothing);
        expect(find.text('Save correction'), findsNothing);
        await t.pumpWidget(const SizedBox());
      },
    );
  }
}
