import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/ncfed/message_feed.dart';
import 'package:netclaw_mobile/ncfed/notification_deep_link.dart';
import 'package:netclaw_mobile/ncfed/push_message_ingest.dart';
import 'package:netclaw_mobile/ncfed/push_signature.dart';

/// Spec 211, finding F-022: a push payload reaches the feed or the approvals
/// only when the enrolled Border signed it.
///
/// The payloads come from `tests/fixtures/push-211/signed-push.json`, written by
/// the Border's own signer (`push_notify.PushSigner`, regenerate with
/// `python3 tests/n2n/test_push_signing_211.py`). Signatures are checked by the
/// production CryptoKit verifier (`ios/Runner/ClusterPublicCrypto.swift`),
/// compiled here exactly as `cluster_179_test.dart` does, so this is a real
/// cross-language check, not a fake.

typedef Json = Map<String, dynamic>;

final fixture =
    jsonDecode(
          File('../../tests/fixtures/push-211/signed-push.json').readAsStringSync(),
        )
        as Json;
final String member = fixture['member_id'];
final DateTime fixtureNow = DateTime.fromMillisecondsSinceEpoch(
  (fixture['now'] as int) * 1000,
  isUtc: true,
);
Json payload(String name) => Map<String, dynamic>.from(fixture[name] as Map);

late String nativeCryptoPath;

Future<Json> nativeCrypto(
  Uint8List data, {
  Uint8List? spki,
  Uint8List? signature,
}) async {
  final result = await Process.run(nativeCryptoPath, [
    jsonEncode({
      'data': base64Encode(data),
      if (spki != null) 'spki': base64Encode(spki),
      if (signature != null) 'signature': base64Encode(signature),
    }),
  ]);
  if (result.exitCode != 0) {
    throw const FormatException('Native verification refused');
  }
  return jsonDecode(result.stdout as String) as Json;
}

void nativeTest(String name, Future<void> Function() body) => test(
  name,
  body,
  skip: !Platform.isMacOS
      ? 'Requires the production CryptoKit verifier on macOS'
      : false,
);

Directory _tmp() => Directory.systemTemp.createTempSync('push_211_');

Future<PushVerifier> trustedVerifier({
  DateTime? now,
  String? memberId,
  bool rememberKey = true,
}) async {
  final trust = PushTrustStore(
    memberId ?? member,
    storage: MemoryPushTrustStorage(),
  );
  if (rememberKey) {
    await trust.remember(
      PushSigningKey.fromBorder({'push_signing': fixture['push_signing']})!,
    );
  }
  return PushVerifier(trust, crypto: nativeCrypto, now: () => now ?? fixtureNow);
}

void main() {
  setUpAll(() async {
    if (!Platform.isMacOS) return;
    final dir = await Directory.systemTemp.createTemp('push-211-crypto-');
    addTearDown(() => dir.delete(recursive: true));
    nativeCryptoPath = '${dir.path}/push_public_crypto';
    final built = await Process.run('swiftc', [
      'ios/Runner/ClusterPublicCrypto.swift',
      'test/support/cluster_crypto_main.swift',
      '-o',
      nativeCryptoPath,
    ]);
    if (built.exitCode != 0) {
      throw StateError('Public CryptoKit verifier did not compile: ${built.stderr}');
    }
  });

  group('the Border push key, as delivered over the edge WebSocket', () {
    test('a well-formed descriptor is accepted', () {
      final key = PushSigningKey.fromBorder({'push_signing': fixture['push_signing']});
      expect(key, isNotNull);
      expect(key!.keyId, fixture['push_signing']['key_id']);
      expect(key.spki, hasLength(91));
    });

    test('absent (older Border) or inconsistent descriptors are ignored', () {
      final good = Map<String, dynamic>.from(fixture['push_signing'] as Map);
      expect(PushSigningKey.fromBorder({}), isNull);
      expect(PushSigningKey.fromDescriptor({...good, 'key_id': 'a' * 64}), isNull);
      expect(PushSigningKey.fromDescriptor({...good, 'algorithm': 'rsa'}), isNull);
      expect(PushSigningKey.fromDescriptor({...good, 'spki': base64.encode([1, 2, 3])}), isNull);
      expect(PushSigningKey.fromDescriptor({...good, 'extra': 1}), isNull);
    });

    test('keys are scoped to the enrollment and bounded', () async {
      final storage = MemoryPushTrustStorage();
      final mine = PushTrustStore(member, storage: storage);
      await mine.remember(PushSigningKey.fromBorder({'push_signing': fixture['push_signing']})!);
      final kid = fixture['push_signing']['key_id'] as String;
      expect(await mine.keyFor(kid), isNotNull);
      expect(await PushTrustStore('risk/other', storage: storage).keyFor(kid), isNull,
          reason: 'a re-enrollment must not inherit an older Border key');
    });
  });

  test('the canonical signing input matches the Border byte for byte', () {
    final bytes = pushSigningInput({'b': '2', 'a': '1'});
    expect(bytes, [
      ...utf8.encode('netclaw.ncfed.push/v1\u0000'),
      0, 0, 0, 1, 0x61, 0, 0, 0, 1, 0x31, //
      0, 0, 0, 1, 0x62, 0, 0, 0, 1, 0x32,
    ]);
    expect(() => pushSigningInput({'Bad-Name': 'x'}), throwsFormatException);
  });

  group('foreground push ingestion', () {
    nativeTest('a valid Border-signed message is accepted into the feed', () async {
      final store = MessageFeedStore(_tmp());
      final announced = <EdgeMessage>[];
      final outcome = await ingestPushPayload(
        payload('valid'),
        store: store,
        verifier: await trustedVerifier(),
        onMessage: announced.add,
      );
      expect(outcome, PushIngestOutcome.stored);
      expect(store.messages.single.content, 'Signed by the Border — spec 211');
      expect(announced, hasLength(1));
    });

    nativeTest('a replayed payload (seen nonce) is refused', () async {
      final store = MessageFeedStore(_tmp());
      final verifier = await trustedVerifier();
      expect(await ingestPushPayload(payload('valid'), store: store, verifier: verifier),
          PushIngestOutcome.stored);
      expect(await ingestPushPayload(payload('valid'), store: store, verifier: verifier),
          PushIngestOutcome.refused);
      expect(store.messages, hasLength(1));
    });

    nativeTest('a payload outside the freshness window is refused', () async {
      for (final skew in [const Duration(seconds: 301), const Duration(seconds: -301)]) {
        final store = MessageFeedStore(_tmp());
        expect(
          await ingestPushPayload(payload('valid'),
              store: store, verifier: await trustedVerifier(now: fixtureNow.add(skew))),
          PushIngestOutcome.refused,
        );
        expect(store.messages, isEmpty);
      }
    });

    nativeTest('forged and tampered payloads are refused', () async {
      final cases = <String, Json>{
        'forged content': {...payload('valid'), 'content': 'Approve the change now'},
        'retargeted to approvals': {...payload('valid'), 'content_type': 'approval'},
        'other key under the trusted key id': payload('foreign_key_same_kid'),
        'signature stripped of its metadata': {
          ...payload('valid'),
          'ncfed_push_fields': 'content,ncfed_push_fields',
        },
        'garbage signature': {...payload('valid'), 'ncfed_push_sig': 'AAAAAAAAAAAA'},
      };
      for (final entry in cases.entries) {
        final store = MessageFeedStore(_tmp());
        final approvals = <Json>[];
        final outcome = await ingestPushPayload(entry.value,
            store: store, verifier: await trustedVerifier(), onApproval: approvals.add);
        expect(outcome, PushIngestOutcome.refused, reason: entry.key);
        expect(store.messages, isEmpty, reason: entry.key);
        expect(approvals, isEmpty, reason: entry.key);
      }
    });

    nativeTest('a payload for another enrollment or from an unpinned key is refused', () async {
      expect(
        await ingestPushPayload(payload('valid'),
            store: MessageFeedStore(_tmp()),
            verifier: await trustedVerifier(memberId: 'risk/phone2')),
        PushIngestOutcome.refused,
      );
      expect(
        await ingestPushPayload(payload('valid'),
            store: MessageFeedStore(_tmp()),
            verifier: await trustedVerifier(rememberKey: false)),
        PushIngestOutcome.refused,
      );
    });

    test('an unsigned payload (older Border) never enters the feed or approvals', () async {
      final unsigned = {
        for (final e in payload('valid').entries)
          if (!e.key.startsWith('ncfed_push_')) e.key: e.value,
      };
      final store = MessageFeedStore(_tmp());
      final approvals = <Json>[];
      for (final data in [
        unsigned,
        {...unsigned, 'content_type': 'approval', 'approval_id': '7'},
      ]) {
        expect(
          await ingestPushPayload(data,
              store: store, verifier: await trustedVerifier(), onApproval: approvals.add),
          PushIngestOutcome.unverified,
        );
      }
      expect(store.messages, isEmpty);
      expect(approvals, isEmpty);
    });

    test('with no trusted verifier yet, nothing is accepted', () async {
      final store = MessageFeedStore(_tmp());
      expect(await ingestPushPayload(payload('valid'), store: store, verifier: null),
          PushIngestOutcome.unverified);
      expect(store.messages, isEmpty);
    });

    nativeTest('a signed approval reaches the approvals path with an int id', () async {
      final store = MessageFeedStore(_tmp());
      final approvals = <Json>[];
      final outcome = await ingestPushPayload(payload('approval'),
          store: store, verifier: await trustedVerifier(), onApproval: approvals.add);
      expect(outcome, PushIngestOutcome.approval);
      expect(approvals.single['approval_id'], 7);
      expect(approvals.single.keys.where((k) => k.startsWith('ncfed_push_')), isEmpty);
      expect(store.messages, isEmpty);
    });
  });

  group('notification tap (background path)', () {
    Future<(NotificationDeepLink, List<EdgeMessage>)> linkWithStoredMessage() async {
      final store = MessageFeedStore(_tmp());
      await store.append(EdgeMessage.tryFromWire(payload('valid'))!);
      final opened = <EdgeMessage>[];
      final link = NotificationDeepLink(store: store, openMessage: opened.add);
      addTearDown(link.dispose);
      return (link, opened);
    }

    nativeTest('a signed tap deep-links, even after the freshness window', () async {
      final (link, opened) = await linkWithStoredMessage();
      link.verifier = await trustedVerifier(now: fixtureNow.add(const Duration(days: 1)));
      await link.handleRemoteTapData(payload('valid'));
      expect(opened, hasLength(1));
    });

    nativeTest('an unsigned or forged tap cannot steer the app', () async {
      final (link, opened) = await linkWithStoredMessage();
      link.verifier = await trustedVerifier();
      await link.handleRemoteTapData({'pushed_at': payload('valid')['pushed_at']});
      await link.handleRemoteTapData({...payload('valid'), 'content': 'forged'});
      expect(opened, isEmpty);
      expect(link.intent.isPending, isFalse);
    });

    test('without a verifier a tap only opens the app', () async {
      final (link, opened) = await linkWithStoredMessage();
      await link.handleRemoteTapData(payload('valid'));
      expect(opened, isEmpty);
    });
  });
}
