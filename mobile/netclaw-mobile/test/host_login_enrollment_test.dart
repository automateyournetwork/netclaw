import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/ncfed/edge_client.dart';
import 'package:netclaw_mobile/ncfed/edge_identity.dart';
import 'package:netclaw_mobile/ncfed/enrollment_flow.dart';
import 'package:netclaw_mobile/ncfed/enrollment_qr_payload.dart';
import 'package:netclaw_mobile/ncfed/enrollment_store.dart';

class _Identity extends EdgeIdentity {
  @override
  Future<String> publicKeyFingerprint() async => 'a' * 64;
}

const _inst = '789f4547-0b8e-47d8-a133-b6ccac862697';
Map<String, dynamic> _base() => {
  'border_host': 'catclaw.example.org',
  'border_port': 8443,
  'claw_domain': 'catclaw.example.org',
  'enrollment_token': 'in2n_x',
  'installation_id': _inst,
};
String _hostLoginRaw() => jsonEncode({
  ..._base(),
  'host_login': true,
  'catclaw': true,
  'host_name': 'cat9k-lab',
  'edge_origin': 'https://catclaw.example.org:8443',
});

void main() {
  group('QR payload', () {
    test('host_login, catclaw, host name and edge origin are read', () {
      final p = EnrollmentQrPayload.parse(_hostLoginRaw());
      expect(p.hostLogin, isTrue);
      expect(p.catclaw, isTrue);
      expect(p.hostName, 'cat9k-lab');
      expect(p.edgeOrigin, 'https://catclaw.example.org:8443');
    });

    test('a payload without the flags is exactly what it was (older Border)', () {
      final p = EnrollmentQrPayload.parse(jsonEncode(_base()));
      expect(p.hostLogin, isFalse);
      expect(p.catclaw, isFalse);
      expect(p.hostName, isNull);
      expect(p.edgeOrigin, isNull);
    });

    test('the host name is display text only: markup and control characters are stripped', () {
      final p = EnrollmentQrPayload.parse(
        jsonEncode({..._base(), 'host_login': true, 'host_name': '<b>sw\u0000itch</b>'}),
      );
      expect(p.hostName, 'bswitchb');
    });

    test('an Edge origin must be https on the Border\'s own domain', () {
      for (final bad in [
        'http://catclaw.example.org',
        'https://evil.example.com',
        'https://catclaw.example.org/path',
        'https://user:pw@catclaw.example.org',
        'https://catclaw.example.org?x=1',
        'javascript:alert(1)',
      ]) {
        expect(
          () => EnrollmentQrPayload.parse(jsonEncode({..._base(), 'edge_origin': bad})),
          throwsFormatException,
          reason: bad,
        );
      }
    });
  });

  group('enrollment with the switch login', () {
    test('a host_login code asks for the login first: nothing is dialed or saved', () async {
      final dir = await Directory.systemTemp.createTemp('hl-1');
      addTearDown(() => dir.delete(recursive: true));
      final store = EnrollmentStore(dir);
      var dials = 0;
      final out = await attemptEnrollmentFromQr(_hostLoginRaw(),
          memberId: 'risk/p', identity: _Identity(), store: store,
          enroll: (p, {required memberId, required identity, displayName}) async { dials++; throw StateError('no'); },
          enrollWithHostLogin: (p, {required memberId, required identity, displayName, hostLogin}) async { dials++; throw StateError('no'); });
      expect(out, isA<EnrollmentNeedsHostLogin>());
      expect((out as EnrollmentNeedsHostLogin).payload.hostName, 'cat9k-lab');
      expect(dials, 0);
      expect(await store.load(), isNull);
    });

    test('the typed login reaches the enrollment request and is never written to disk', () async {
      final dir = await Directory.systemTemp.createTemp('hl-2');
      addTearDown(() => dir.delete(recursive: true));
      final store = EnrollmentStore(dir);
      ({String username, String password})? seen;
      final out = await attemptEnrollmentFromQr(_hostLoginRaw(),
          memberId: 'risk/p', identity: _Identity(), store: store,
          hostLogin: const HostLoginCredentials('admin', 'S3cret-Pw!'),
          enrollWithHostLogin: (p, {required memberId, required identity, displayName, hostLogin}) async {
            seen = hostLogin;
            // the pending record exists while the request is out, and carries no secrets
            final text = await File('${dir.path}/ncfed_enrollment.json').readAsString();
            expect(text, isNot(contains('S3cret-Pw!')));
            expect(text, isNot(contains('in2n_x')));
            expect(text, contains('"catclaw":true'));
            throw EdgeClientException('-32023', 'refused', data: {'admission': 'not_enrolled', 'host_login_code': 'host_login_denied'});
          });
      expect(seen, (username: 'admin', password: 'S3cret-Pw!'));
      final f = out as EnrollmentFailure;
      expect(f.hostLoginRetry, isTrue);
      expect(f.message, 'The switch did not accept that username and password.');
      expect(await store.load(), isNull, reason: 'refused before enrolling: the same QR can be tried again');
    });

    test('every refusal code has plain words; only a missing-login refusal is not retryable', () async {
      for (final code in ['host_login_denied', 'host_login_locked', 'host_login_unavailable', 'host_login_refused', 'host_login_required']) {
        final out = await attemptEnrollmentFromQr(_hostLoginRaw(),
            memberId: 'risk/p', identity: _Identity(),
            hostLogin: const HostLoginCredentials('a', 'b'),
            enrollWithHostLogin: (p, {required memberId, required identity, displayName, hostLogin}) async =>
                throw EdgeClientException('-32023', 'x', data: {'host_login_code': code}));
        final f = out as EnrollmentFailure;
        expect(f.message, hostLoginMessage(code));
        expect(f.message, isNot(contains('Exception')));
        expect(f.hostLoginRetry, code != 'host_login_required');
      }
      expect(hostLoginMessage('host_login_locked'), contains('Wait a few minutes'));
    });

    test('an expired or used code after the login is the existing plain "expired or already used" path', () async {
      final dir = await Directory.systemTemp.createTemp('hl-3');
      addTearDown(() => dir.delete(recursive: true));
      final store = EnrollmentStore(dir);
      final out = await attemptEnrollmentFromQr(_hostLoginRaw(),
          memberId: 'risk/p', identity: _Identity(), store: store,
          hostLogin: const HostLoginCredentials('admin', 'pw'),
          enrollWithHostLogin: (p, {required memberId, required identity, displayName, hostLogin}) async =>
              throw EdgeClientException('-32000', 'token', data: {
                'admission': 'not_enrolled', 'code': 'enrollment_refused', 'status': 400,
                'member_id': memberId, 'key_fingerprint': 'a' * 64,
              }));
      final f = out as EnrollmentFailure;
      expect(f.message, contains('expired or was already used'));
      expect(f.hostLoginRetry, isFalse);
      expect(await store.load(), isNull);
    });

    test('credentials are never sent to a Border whose code did not ask for them', () async {
      Object? got = 'untouched';
      await attemptEnrollmentFromQr(jsonEncode(_base()),
          memberId: 'risk/p', identity: _Identity(),
          hostLogin: const HostLoginCredentials('admin', 'pw'),
          enroll: (p, {required memberId, required identity, displayName}) async { got = 'plain-enroll'; throw EdgeClientException('x', 'stop'); },
          enrollWithHostLogin: (p, {required memberId, required identity, displayName, hostLogin}) async { got = hostLogin; throw EdgeClientException('x', 'stop'); });
      expect(got, 'plain-enroll');
    });

    test('a code without host_login behaves exactly as before (no prompt)', () async {
      var plain = 0;
      final out = await attemptEnrollmentFromQr(jsonEncode(_base()),
          memberId: 'risk/p', identity: _Identity(),
          enroll: (p, {required memberId, required identity, displayName}) async { plain++; throw EdgeClientException('timeout', 'lost'); });
      expect(out, isA<EnrollmentFailure>());
      expect(plain, 1);
    });

    test('the credentials object never prints its contents', () {
      expect('${const HostLoginCredentials('admin', 'S3cret-Pw!')}', isNot(contains('S3cret')));
      expect('${const HostLoginCredentials('admin', 'S3cret-Pw!')}', isNot(contains('admin')));
    });
  });

  group('stored enrollment', () {
    test('catclaw fields round-trip and an old record loads with catclaw false', () {
      const s = StoredEnrollment(
        memberId: 'risk/p', keyFingerprint: 'f', borderHost: 'h', borderPort: 1, clawDomain: 'h',
        catclaw: true, edgeOrigin: 'https://h', hostName: 'sw',
      );
      final back = StoredEnrollment.fromJson(s.toJson());
      expect((back.catclaw, back.edgeOrigin, back.hostName), (true, 'https://h', 'sw'));
      final old = StoredEnrollment.fromJson({
        'member_id': 'risk/p', 'key_fingerprint': 'f', 'border_host': 'h', 'border_port': 1, 'claw_domain': 'h',
      });
      expect((old.catclaw, old.edgeOrigin), (false, null));
      expect(const StoredEnrollment(memberId: 'm', keyFingerprint: 'f', borderHost: 'h', borderPort: 1, clawDomain: 'h').toJson().containsKey('catclaw'), isFalse);
    });
  });
}
