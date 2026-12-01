import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/screens/cloud_owner_screen.dart';
import 'cloud_owner_test.dart'
    show FixtureTransport, MemoryOwnerStore, profile, token;

class AccountTransport extends FixtureTransport {
  bool admin = true;
  final accountCalls = <Json>[];
  final rows = <Json>[
    {
      'name': 'owner',
      'subject': 'owner1',
      'display_name': 'Local owner',
      'admin': true,
      'disabled': false,
    },
  ];
  @override
  Json get session => {
    ...super.session,
    'principal': <String, dynamic>{
      ...super.session['principal'],
      'roles': [admin ? 'owner' : 'operator'],
    },
  };
  @override
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  ) async {
    if (uri.path == '/api/hud/owner/accounts') {
      expect(headers['Cookie'], contains(token));
      if (method == 'GET') return OwnerResponse(200, {'accounts': rows});
      expect(headers['Origin'], profile.origin);
      expect(headers['X-NetClaw-CSRF'], token);
      accountCalls.add({...body!});
      if (body['action'] == 'add') {
        rows.add({
          'name': body['name'],
          'subject': 'named-subject',
          'display_name': body['display'],
          'admin': body['admin'],
          'disabled': false,
        });
      }
      return OwnerResponse(200, {'updated': true});
    }
    final original = await super.send(uri, method, headers, body);
    if (uri.path == '/api/runtime') {
      return OwnerResponse(200, {
        ...original.body,
        'capabilities': <String, dynamic>{
          ...original.body['capabilities'],
          'identityAdministration': {'schema': 1},
        },
      });
    }
    return original;
  }
}

void main() {
  testWidgets(
    'normal Mobile Border screen creates a named account and requires confirmation before revoking',
    (tester) async {
      final store = MemoryOwnerStore(),
          transport = AccountTransport(),
          client = CloudOwnerClient(
            profile,
            store: store,
            transport: transport,
          );
      await client.initialize();
      await client.login('example-initial-password', username: 'owner');
      await tester.pumpWidget(
        MaterialApp(home: CloudOwnerScreen(initialClient: client)),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Manage Border accounts'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Add account'));
      await tester.pumpAndSettle();
      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), 'alice');
      await tester.enterText(fields.at(1), 'Alice');
      await tester.enterText(fields.at(2), 'example-long-password');
      expect(
        tester
            .widget<TextField>(
              find.descendant(
                of: fields.at(2),
                matching: find.byType(TextField),
              ),
            )
            .obscureText,
        isTrue,
      );
      await tester.tap(find.widgetWithText(FilledButton, 'Add account'));
      await tester.pumpAndSettle();
      expect(transport.accountCalls.single, {
        'action': 'add',
        'name': 'alice',
        'display': 'Alice',
        'admin': false,
        'password': 'example-long-password',
      });
      expect(find.text('alice'), findsOneWidget);
      expect(
        jsonEncode(store.values),
        isNot(contains('example-long-password')),
      );
      final menu = find.byTooltip('Manage alice');
      await tester.ensureVisible(menu);
      await tester.tap(menu);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Revoke sessions'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(transport.accountCalls.length, 1);
      await tester.pumpWidget(const SizedBox());
    },
  );
  test(
    'Mobile named operator can only change their own password and loses the old session',
    () async {
      final transport = AccountTransport()..admin = false,
          store = MemoryOwnerStore(),
          client = CloudOwnerClient(
            profile,
            store: store,
            transport: transport,
          );
      await client.initialize();
      await client.login('old-example-secret', username: 'operator');
      expect(client.accountAccess, isTrue);
      expect(client.administrator, isFalse);
      await expectLater(
        client.listAccounts('owner1'),
        throwsA(isA<CloudOwnerError>()),
      );
      await expectLater(
        client.changeAccount('owner1', {'action': 'disable', 'name': 'other'}),
        throwsA(isA<CloudOwnerError>()),
      );
      await client.changeAccount('owner1', {
        'action': 'change-password',
        'current_password': 'old-example-secret',
        'password': 'example-long-password',
      });
      expect(transport.accountCalls.length, 1);
      expect(client.authenticated, isFalse);
      expect(store.values.keys.any((k) => k.startsWith('session.')), isFalse);
    },
  );
}
