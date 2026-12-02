import 'dart:convert';
import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/cloud/native_sso.dart';
import 'cloud_owner_test.dart'
    show FixtureTransport, MemoryOwnerStore, profile, token, installation;

final code = 'c' * 43;

class SsoTransport extends FixtureTransport {
  String? challenge;
  int redeemed = 0;
  @override
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  ) async {
    if (uri.path == '/api/runtime') {
      final response = await super.send(uri, method, headers, body);
      return OwnerResponse(200, {
        ...response.body,
        'kind': 'openclaw',
        'capabilities': <String, dynamic>{
          ...response.body['capabilities'],
          'identityAdministration': {'schema': 1},
          'sso': {'schema': 1},
        },
      });
    }
    if (uri.path == '/api/hud/sso/providers') {
      return OwnerResponse(200, {
        'providers': [
          {'id': 'google', 'label': 'Workspace'},
        ],
      });
    }
    if (uri.path == '/api/hud/sso/device') {
      expect(headers['X-NetClaw-Owner-Bootstrap'], '1');
      expect(headers.containsKey('Cookie'), false);
      challenge = body!['challenge'];
      expect(body['client'], 'mobile');
      return OwnerResponse(200, {
        'authorizationUrl': '${profile.origin}/auth/sso/go',
        'expiresIn': 60,
      });
    }
    if (uri.path == '/api/hud/sso/token') {
      final digest = base64Url
          .encode(sha256.convert(ascii.encode(body!['verifier'])).bytes)
          .replaceAll('=', '');
      expect(digest, challenge);
      redeemed++;
      return OwnerResponse(
        200,
        {...session, 'reference_subject': 'owner1'},
        cookies: [
          '__Host-nc_owner_$installation=$token; Path=/; Secure; HttpOnly; SameSite=Strict',
        ],
      );
    }
    return super.send(uri, method, headers, body);
  }
}

void main() {
  test(
    'native handoff binds the callback to the active profile after returning from the system browser',
    () async {
      final transport = SsoTransport(), store = MemoryOwnerStore();
      final client = CloudOwnerClient(
        profile,
        transport: transport,
        store: store,
      );
      await client.initialize();
      expect((await client.ssoProviders()).single['id'], 'google');
      final abandoned = await client.startSso('google');
      final attempt = await client.startSso('google');
      Uri callback(NativeSsoAttempt a) => Uri.parse(
        'ca.automateyournetwork.netclaw.mobile:/sso/complete?state=${a.state}&code=$code',
      );
      await expectLater(
        client.finishSso(abandoned, callback(abandoned)),
        throwsA(isA<CloudOwnerError>()),
      );
      client.suspend();
      await client.resume();
      expect(attempt.matches(callback(abandoned)), false);
      expect(
        attempt.matches(
          Uri.parse('netclaw://sso/complete?state=${attempt.state}&code=$code'),
        ),
        false,
      );
      expect(
        attempt.matches(
          Uri.parse('${callback(attempt)}&state=${attempt.state}'),
        ),
        false,
      );
      await client.finishSso(attempt, callback(attempt));
      expect(client.principal?['subject'], 'owner1');
      expect(transport.redeemed, 1);
      expect(store.values.values.any((v) => v.contains(attempt.state)), false);
      await expectLater(
        client.finishSso(attempt, callback(attempt)),
        throwsA(isA<CloudOwnerError>()),
      );
      await client.logout();
      expect(client.authenticated, false);
    },
  );
  test('untrusted destinations and expired callbacks stop before exchange', () {
    final attempt = NativeSsoAttempt(profile.origin), now = DateTime.utc(2026);
    expect(
      () => attempt.acceptStart({
        'authorizationUrl': 'https://other.example.org/go',
        'expiresIn': 1,
      }, now),
      throwsFormatException,
    );
    attempt.acceptStart({
      'authorizationUrl': '${profile.origin}/go',
      'expiresIn': 1,
    }, now);
    expect(
      () => attempt.redeem(
        Uri.parse(
          'ca.automateyournetwork.netclaw.mobile:/sso/complete?state=${attempt.state}&code=$code',
        ),
        now.add(const Duration(seconds: 1)),
      ),
      throwsFormatException,
    );
  });
}
