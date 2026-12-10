import 'dart:convert';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'cluster_trust.dart' show PublicCrypto, publicCrypto;

/// Spec 211, finding F-022: Border-signed push payloads.
///
/// A foreground FCM/APNs push used to go straight into the feed and the
/// approvals. Holding the Firebase sender credential is not the same as being
/// the enrolled Border, so every push data block is now signed by the Border
/// (ECDSA P-256 / SHA-256, `push_notify.py`). The phone learns the Border's
/// public key only from the authenticated edge WebSocket (`border.push_signing`
/// in the in2n/enroll and in2n/hello replies), keeps it in secure storage, and
/// verifies every push against it before anything reaches the feed or the
/// approvals. Verification itself runs in the same native CryptoKit/JCA
/// `publicCrypto` verifier the cluster manifest already uses, so no new
/// package is needed.
///
/// Signing input (identical to `push_signing_input` in push_notify.py):
///   "netclaw.ncfed.push/v1\0" ||
///   for each signed field name, ascending:
///     u32be(len(utf8(name))) || utf8(name) || u32be(len(utf8(value))) || utf8(value)
const pushSigContext = 'netclaw.ncfed.push/v1\u0000';
const pushSigAlgorithm = 'ecdsa-p256-sha256';
const pushMetaPrefix = 'ncfed_push_';
const pushSigField = 'ncfed_push_sig';
const pushMetaFields = [
  'ncfed_push_v',
  'ncfed_push_ts',
  'ncfed_push_nonce',
  'ncfed_push_member',
  'ncfed_push_kid',
  'ncfed_push_fields',
];
const pushMaxSkew = Duration(seconds: 300);
const _p256SpkiPrefix = '3059301306072a8648ce3d020106082a8648ce3d030107034200';
final _fieldName = RegExp(r'^[a-z0-9_]{1,64}$');
final _hex64 = RegExp(r'^[a-f0-9]{64}$');
final _hex32 = RegExp(r'^[a-f0-9]{32}$');

String _hex(List<int> bytes) =>
    bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();

/// The Border's push-signing public key, as delivered over the edge WS.
class PushSigningKey {
  final String keyId;
  final Uint8List spki;
  PushSigningKey._(this.keyId, this.spki);

  /// Strict parse of `border.push_signing`. Returns null when absent (an
  /// older Border) or malformed; never throws.
  static PushSigningKey? fromBorder(Map<String, dynamic> border) =>
      fromDescriptor(border['push_signing']);

  static PushSigningKey? fromDescriptor(dynamic value) {
    if (value is! Map ||
        value.length != 3 ||
        value['algorithm'] != pushSigAlgorithm ||
        value['key_id'] is! String ||
        value['spki'] is! String ||
        (value['spki'] as String).length > 200) {
      return null;
    }
    final Uint8List spki;
    try {
      spki = base64.decode(value['spki'] as String);
    } on FormatException {
      return null;
    }
    // Uncompressed P-256 SubjectPublicKeyInfo only; native code checks the point.
    if (spki.length != 91 ||
        !_hex(spki.sublist(0, 26)).startsWith(_p256SpkiPrefix) ||
        spki[26] != 4) {
      return null;
    }
    final keyId = _hex(sha256.convert(spki).bytes);
    if (value['key_id'] != keyId) return null;
    return PushSigningKey._(keyId, spki);
  }
}

/// Canonical signing input over every signed field (metadata included,
/// signature excluded). Throws [FormatException] for a non-canonical name.
Uint8List pushSigningInput(Map<String, String> fields) {
  final out = BytesBuilder(copy: false)..add(utf8.encode(pushSigContext));
  void part(List<int> bytes) {
    final length = ByteData(4)..setUint32(0, bytes.length);
    out
      ..add(length.buffer.asUint8List())
      ..add(bytes);
  }

  final names = fields.keys.toList()..sort();
  for (final name in names) {
    if (!_fieldName.hasMatch(name)) {
      throw const FormatException('Non-canonical push field');
    }
    part(utf8.encode(name));
    part(utf8.encode(fields[name]!));
  }
  return out.toBytes();
}

/// Minimal key/value persistence, so tests need no platform channel.
abstract class PushTrustStorage {
  Future<String?> read(String key);
  Future<void> write(String key, String value);
}

class SecurePushTrustStorage implements PushTrustStorage {
  final FlutterSecureStorage _storage;
  SecurePushTrustStorage([FlutterSecureStorage? storage])
    : _storage = storage ?? const FlutterSecureStorage();
  @override
  Future<String?> read(String key) => _storage.read(key: key);
  @override
  Future<void> write(String key, String value) =>
      _storage.write(key: key, value: value);
}

class MemoryPushTrustStorage implements PushTrustStorage {
  final values = <String, String>{};
  @override
  Future<String?> read(String key) async => values[key];
  @override
  Future<void> write(String key, String value) async => values[key] = value;
}

/// The push keys this enrollment trusts, plus the nonces it has already seen.
/// Scoped per member id, so a re-enrollment never inherits an older Border's
/// key. Holds up to [maxKeys] keys (HA nodes or a rotated key).
class PushTrustStore {
  static const maxKeys = 4;
  static const maxNonces = 512;
  final PushTrustStorage storage;
  final String memberId;
  PushTrustStore(this.memberId, {PushTrustStorage? storage})
    : storage = storage ?? SecurePushTrustStorage();

  String get _scope => _hex(sha256.convert(utf8.encode(memberId)).bytes).substring(0, 32);
  String get _keysKey => 'ncfed_push_keys_v1_$_scope';
  String get _noncesKey => 'ncfed_push_nonces_v1_$_scope';

  Future<List<Map<String, dynamic>>> _list(String key) async {
    try {
      final raw = await storage.read(key);
      if (raw == null || raw.length > 64 * 1024) return [];
      return (jsonDecode(raw) as List).cast<Map<String, dynamic>>();
    } catch (_) {
      return [];
    }
  }

  /// Records a key received over the authenticated edge WebSocket.
  Future<void> remember(PushSigningKey key) async {
    final keys = (await _list(_keysKey))
        .where((k) => k['key_id'] != key.keyId)
        .toList();
    keys.insert(0, {'key_id': key.keyId, 'spki': base64.encode(key.spki)});
    await storage.write(_keysKey, jsonEncode(keys.take(maxKeys).toList()));
  }

  Future<PushSigningKey?> keyFor(String keyId) async {
    for (final k in await _list(_keysKey)) {
      if (k['key_id'] == keyId) {
        return PushSigningKey.fromDescriptor({
          'algorithm': pushSigAlgorithm,
          'key_id': k['key_id'],
          'spki': k['spki'],
        });
      }
    }
    return null;
  }

  /// True the first time a nonce is seen inside the replay window.
  Future<bool> consumeNonce(String nonce, int nowSeconds) async {
    final horizon = nowSeconds - 2 * pushMaxSkew.inSeconds;
    final seen = (await _list(_noncesKey))
        .where((n) => n['t'] is int && (n['t'] as int) >= horizon)
        .toList();
    if (seen.any((n) => n['n'] == nonce)) return false;
    seen.add({'n': nonce, 't': nowSeconds});
    final kept = seen.length > maxNonces
        ? seen.sublist(seen.length - maxNonces)
        : seen;
    await storage.write(_noncesKey, jsonEncode(kept));
    return true;
  }
}

enum PushVerdict {
  /// Signed by a trusted Border key for this member, fresh, not replayed.
  verified,

  /// No signature at all: an older Border. Content must not be used.
  unsigned,

  /// Signed but wrong: forged, foreign key, other member, tampered or stale.
  invalid,

  /// A valid payload whose nonce was already used.
  replayed,
}

class PushVerification {
  final PushVerdict verdict;

  /// Only the signed content fields, metadata removed. Null unless verified.
  final Map<String, String>? content;
  final String reason;
  const PushVerification(this.verdict, this.reason, [this.content]);
}

class PushVerifier {
  final PushTrustStore trust;
  final PublicCrypto crypto;
  final DateTime Function() now;
  PushVerifier(this.trust, {PublicCrypto? crypto, DateTime Function()? now})
    : crypto = crypto ?? publicCrypto,
      now = now ?? DateTime.now;

  String get memberId => trust.memberId;

  /// [consumeNonce] and [checkFreshness] are on for content ingestion. A
  /// notification tap may come long after delivery and only selects a message
  /// already in the feed, so it checks the signature and member binding only.
  Future<PushVerification> verify(
    Map<String, dynamic> data, {
    bool consumeNonce = true,
    bool checkFreshness = true,
  }) async {
    if (!data.keys.any((k) => k.startsWith(pushMetaPrefix))) {
      return const PushVerification(PushVerdict.unsigned, 'unsigned');
    }
    PushVerification bad(String why) =>
        PushVerification(PushVerdict.invalid, why);
    final listed = data['ncfed_push_fields'];
    final signature = data[pushSigField];
    if (listed is! String || signature is! String) return bad('incomplete');
    final names = listed.split(',');
    if (names.length > 32) return bad('too many fields');
    for (var i = 0; i < names.length; i++) {
      if (!_fieldName.hasMatch(names[i]) ||
          (i > 0 && names[i - 1].compareTo(names[i]) >= 0)) {
        return bad('field list not canonical');
      }
    }
    if (!pushMetaFields.every(names.contains) || names.contains(pushSigField)) {
      return bad('field list incomplete');
    }
    final fields = <String, String>{};
    for (final name in names) {
      final value = data[name];
      if (value is! String) return bad('missing field');
      fields[name] = value;
    }
    if (fields['ncfed_push_v'] != '1') return bad('version');
    if (fields['ncfed_push_member'] != memberId) return bad('other member');
    final keyId = fields['ncfed_push_kid']!;
    final nonce = fields['ncfed_push_nonce']!;
    final ts = int.tryParse(fields['ncfed_push_ts']!);
    if (!_hex64.hasMatch(keyId) || !_hex32.hasMatch(nonce) || ts == null) {
      return bad('metadata');
    }
    final nowSeconds = now().millisecondsSinceEpoch ~/ 1000;
    if (checkFreshness && (nowSeconds - ts).abs() > pushMaxSkew.inSeconds) {
      return bad('stale');
    }
    final key = await trust.keyFor(keyId);
    if (key == null) return bad('unknown key');
    final Uint8List sig;
    try {
      sig = base64Url.decode(base64Url.normalize(signature));
    } on FormatException {
      return bad('signature encoding');
    }
    if (sig.length < 8 || sig.length > 80) return bad('signature length');
    try {
      final result = await crypto(
        pushSigningInput(fields),
        spki: key.spki,
        signature: sig,
      );
      if (result['verified'] != true || result['key_id'] != keyId) {
        return bad('signature');
      }
    } catch (_) {
      return bad('signature');
    }
    // Only after the signature holds, so forgeries cannot fill the cache.
    if (consumeNonce && !await trust.consumeNonce(nonce, nowSeconds)) {
      return const PushVerification(PushVerdict.replayed, 'replayed');
    }
    return PushVerification(PushVerdict.verified, 'verified', {
      for (final e in fields.entries)
        if (!e.key.startsWith(pushMetaPrefix)) e.key: e.value,
    });
  }
}
