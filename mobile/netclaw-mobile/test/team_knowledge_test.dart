import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/screens/team_knowledge_panel.dart';
import 'cloud_owner_test.dart' show MemoryOwnerStore, profile;
import 'named_workspace_test.dart' show WorkspaceTransport;

const _id = '00000000-0000-4000-8000-000000000208', _remedy = 'private remedy';

class _KnowledgeTransport extends WorkspaceTransport {
  final knowledgeCalls = <String>[];
  @override
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  ) async {
    if (uri.path == '/api/hud/workspace' && body?['action'] is String) {
      final action = body!['action'] as String;
      knowledgeCalls.add(action);
      if (action == 'knowledge_verify') {
        return OwnerResponse(200, {
          'verified': true,
          'stale': true,
          'recommendation': _remedy,
        });
      }
      return OwnerResponse(200, {
        'entries': [
          {
            'id': _id,
            'digest': (knowledgeCalls.length <= 2 ? 'a' : 'b') * 64,
            'title': 'Campus ISE',
            'recommendation': _remedy,
          },
        ],
      });
    }
    return super.send(uri, method, headers, body);
  }
}

void main() {
  for (final review in [true, false]) {
    testWidgets(
      review
          ? 'a changed review digest cannot authorize publication'
          : 'search and stale verification hide an attached remedy',
      (t) async {
        final transport = _KnowledgeTransport();
        final client = CloudOwnerClient(
          profile,
          transport: transport,
          store: MemoryOwnerStore(),
        );
        await client.initialize();
        await client.login('initial-example-password', username: 'user');
        await t.pumpWidget(
          MaterialApp(
            home: Scaffold(
              body: SingleChildScrollView(
                child: TeamKnowledgePanel(
                  client: client,
                  subject: client.principal!['subject'],
                  busy: false,
                  run: (work) => work(),
                ),
              ),
            ),
          ),
        );
        Future<void> hit(String label) async {
          final item = find.text(label).first;
          await t.ensureVisible(item);
          await t.tap(item);
          await t.pumpAndSettle();
        }

        await hit('Team knowledge');
        if (review) {
          await hit('Assigned reviews');
          await hit('Campus ISE');
          expect(find.textContaining(_remedy), findsOneWidget);
          await hit('Approve publication');
          expect(transport.knowledgeCalls, [
            'knowledge_inbox',
            'knowledge_inbox',
            'knowledge_inbox',
          ]);
          expect(
            find.textContaining('This assigned review changed'),
            findsOneWidget,
          );
        } else {
          await t.enterText(find.byType(TextField), 'radius');
          await t.pump();
          await hit('Search team knowledge');
          await hit('Campus ISE');
          expect(find.textContaining(_remedy), findsNothing);
          await hit('Verify applicability');
          expect(transport.knowledgeCalls, [
            'knowledge_search',
            'knowledge_search',
            'knowledge_verify',
          ]);
          expect(find.textContaining(_remedy), findsNothing);
        }
        await t.pumpWidget(const SizedBox());
      },
    );
  }
}
