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

final _raw = jsonEncode({
  'border_host': 'gw.example.net',
  'border_port': 8443,
  'claw_domain': 'gw.example.net',
  'enrollment_token': 'in2n_x',
  'installation_id': '789f4547-0b8e-47d8-a133-b6ccac862697',
});

void main() {
  test('a pairing whose code never left the phone is discarded so the person can scan again', () async {
    final dir = await Directory.systemTemp.createTemp('enroll-not-sent');
    addTearDown(() => dir.delete(recursive: true));
    final store = EnrollmentStore(dir);
    var calls = 0;
    Future<EdgeClient> blocked(EnrollmentQrPayload p,
        {required String memberId, required EdgeIdentity identity, String? displayName}) async {
      calls++;
      expect((await store.load())!.pending, isTrue);
      throw EdgeEnrollmentNotSentException(const SocketException('Local network prohibited'));
    }

    final first = await attemptEnrollmentFromQr(_raw,
        memberId: 'risk/phone', identity: _Identity(), store: store, enroll: blocked);
    expect(first, isA<EnrollmentFailure>());
    expect((first as EnrollmentFailure).pending, isFalse);
    expect(first.message, contains('scan the QR code again'));
    expect(await store.load(), isNull);

    // A second scan is attempted, not refused as "already retained".
    await attemptEnrollmentFromQr(_raw,
        memberId: 'risk/phone', identity: _Identity(), store: store, enroll: blocked);
    expect(calls, 2);
  });

  test('a failure after the code may have been sent still keeps the pairing unconfirmed', () async {
    final dir = await Directory.systemTemp.createTemp('enroll-sent');
    addTearDown(() => dir.delete(recursive: true));
    final store = EnrollmentStore(dir);
    final outcome = await attemptEnrollmentFromQr(_raw,
        memberId: 'risk/phone', identity: _Identity(), store: store,
        enroll: (p, {required memberId, required identity, displayName}) async =>
            throw EdgeClientException('timeout', 'lost after send'));
    expect((outcome as EnrollmentFailure).pending, isTrue);
    expect((await store.load())!.pending, isTrue);
  });
}
