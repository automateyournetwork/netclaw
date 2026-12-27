import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'catclaw_models.dart';

/// Domain-separation prefix the Border verifies (mobile_enrollment.py WEB_SESSION_PREFIX): a signature made for the enrollment
/// handshake can never be replayed as a web-session proof, and vice versa.
final Uint8List webSessionPrefix = Uint8List.fromList(
  utf8.encode('netclaw.edge.web-session/v1\u0000'),
);

class CatClawResponse {
  final int status;
  final String body;
  const CatClawResponse(this.status, this.body);
  Object? get json {
    try {
      return jsonDecode(body);
    } catch (_) {
      return null;
    }
  }
}

abstract class CatClawTransport {
  Future<CatClawResponse> send(
    String method,
    Uri uri, {
    Map<String, String> headers = const {},
    String? body,
  });
}

/// dart:io transport: https only, the platform's normal certificate checks (no bad-certificate callback), bounded time and size.
class IoCatClawTransport implements CatClawTransport {
  @override
  Future<CatClawResponse> send(
    String method,
    Uri uri, {
    Map<String, String> headers = const {},
    String? body,
  }) async {
    if (uri.scheme != 'https') throw const SocketException('https required');
    final c = HttpClient()..connectionTimeout = const Duration(seconds: 10);
    try {
      final req = await c.openUrl(method, uri).timeout(const Duration(seconds: 15));
      headers.forEach(req.headers.set);
      if (body != null) req.add(utf8.encode(body));
      final res = await req.close().timeout(const Duration(seconds: 30));
      final text = await res
          .transform(utf8.decoder)
          .join()
          .timeout(const Duration(seconds: 30));
      return CatClawResponse(res.statusCode, text.length > 2000000 ? '' : text);
    } finally {
      c.close(force: true);
    }
  }
}

class CatClawException implements Exception {
  final String code, message;
  const CatClawException(this.code, this.message);
  @override
  String toString() => 'CatClawException($code): $message';
}

class CatClawSession {
  final String cookieName, cookieValue, scope;
  final DateTime expires;
  const CatClawSession(this.cookieName, this.cookieValue, this.scope, this.expires);
}

/// Talks to the Edge Border's /edge pages as an enrolled device: no switch password is ever asked for again. The device key
/// signs a single-use challenge, the Border verifies it against the key it pinned at enrollment and returns a short-lived,
/// privilege-scoped web session. A write session (anything that changes the switch) is only requested after [confirm]
/// (the same biometric confirmation as approvals) says yes, and the Border only grants it to a phone enrolled with a
/// privilege-15 switch account.
class CatClawClient {
  final Uri origin;
  final String memberId;
  final Future<Uint8List> Function(Uint8List data) sign;
  final CatClawTransport transport;
  final DateTime Function() now;
  CatClawSession? _read, _write;
  String? _installation;

  CatClawClient({
    required String origin,
    required this.memberId,
    required this.sign,
    CatClawTransport? transport,
    DateTime Function()? now,
  }) : origin = Uri.parse(origin),
       transport = transport ?? IoCatClawTransport(),
       now = now ?? DateTime.now {
    if (this.origin.scheme != 'https' || this.origin.host.isEmpty) {
      throw ArgumentError('The Edge origin must be https');
    }
  }

  Uri _u(String path, [Map<String, String>? q]) =>
      origin.replace(path: path, queryParameters: q);

  /// GET /api/runtime (no sign-in): the profile marker and the installation id.
  Future<CatClawProfile> profile({bool qrFlag = false, bool storedFlag = false}) async {
    Map<String, dynamic>? rt;
    try {
      final r = await transport.send('GET', _u('/api/runtime'));
      if (r.status == 200 && r.json is Map) rt = Map<String, dynamic>.from(r.json as Map);
    } catch (_) {}
    final p = CatClawProfile.detect(qrFlag: qrFlag, storedFlag: storedFlag, runtime: rt);
    _installation = p.installationId ?? _installation;
    return p;
  }

  static String _hex(List<int> b) =>
      b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();

  Future<CatClawSession> session({
    bool write = false,
    Future<bool> Function()? confirm,
  }) async {
    final held = write ? _write : _read;
    if (held != null && held.expires.difference(now()) > const Duration(seconds: 60)) {
      return held;
    }
    if (write) {
      if (confirm == null || !await confirm()) {
        throw const CatClawException('not_confirmed', 'Changes need your confirmation first.');
      }
    }
    final ch = await transport.send(
      'POST',
      _u('/edge/api/mobile/session/challenge'),
      headers: const {'content-type': 'application/json'},
      body: jsonEncode({'member_id': memberId}),
    );
    final nonce = (ch.json is Map ? (ch.json as Map)['nonce'] : null);
    if (ch.status != 200 || nonce is! String || !RegExp(r'^[0-9a-f]{64}$').hasMatch(nonce)) {
      throw const CatClawException('challenge', 'The Border did not give a sign-in challenge.');
    }
    final bytes = Uint8List.fromList([
      ...webSessionPrefix,
      for (var i = 0; i < 64; i += 2) int.parse(nonce.substring(i, i + 2), radix: 16),
    ]);
    final sig = await sign(bytes);
    final r = await transport.send(
      'POST',
      _u('/edge/api/mobile/session'),
      headers: const {'content-type': 'application/json'},
      body: jsonEncode({
        'member_id': memberId,
        'nonce': nonce,
        'signature': _hex(sig),
        'scope': write ? 'write' : 'read',
      }),
    );
    final j = r.json;
    if (r.status != 200 || j is! Map || j['ok'] != true || j['cookie_value'] is! String) {
      final code = j is Map ? '${j['code']}' : 'session';
      throw CatClawException(
        code,
        code == 'privilege'
            ? 'This phone was not enrolled with a privilege-15 switch account, so it cannot change the switch.'
            : code == 'device_refused'
            ? 'The Border no longer recognises this phone. Enroll it again.'
            : 'Could not sign in to the Border.',
      );
    }
    final s = CatClawSession(
      '${j['cookie_name'] ?? 'nc_edge'}',
      j['cookie_value'] as String,
      '${j['scope']}',
      now().add(Duration(seconds: (j['expires_in_s'] as num?)?.toInt() ?? 300)),
    );
    if (write) {
      _write = s;
    } else {
      _read = s;
    }
    return s;
  }

  Future<CatClawResponse> _get(String path, {Map<String, String>? q, Map<String, String> extra = const {}}) async {
    for (var attempt = 0; attempt < 2; attempt++) {
      final s = await session();
      final r = await transport.send(
        'GET',
        _u(path, q),
        headers: {'cookie': '${s.cookieName}=${s.cookieValue}', 'accept': 'application/json', ...extra},
      );
      if (r.status == 401 && attempt == 0) {
        _read = null; // expired or revoked server-side: prove the device key once more
        continue;
      }
      return r;
    }
    throw const CatClawException('auth', 'Signed out.');
  }

  Future<({CatClawVerdict verdict, List<CatClawFinding> findings})> bundle() async {
    final r = await _get('/edge/api/mobile/catclaw');
    final j = r.json;
    if (r.status != 200 || j is! Map) throw CatClawException('bundle', 'Could not read the CatClaw status (${r.status}).');
    return (
      verdict: CatClawVerdict.fromJson(j['verdict']),
      findings: [
        if (j['findings'] is List)
          for (final f in j['findings'] as List)
            if (f is Map) CatClawFinding.fromJson(f),
      ],
    );
  }

  Future<List<CatClawEntry>> timeline({String window = '6h', String minSeverity = 'info'}) async {
    const windows = ['1h', '6h', '24h', '7d'];
    const sevs = ['info', 'warning', 'critical'];
    final r = await _get('/edge/api/timeline', q: {
      'window': windows.contains(window) ? window : '6h',
      'min_severity': sevs.contains(minSeverity) ? minSeverity : 'info',
    });
    if (r.status != 200) throw CatClawException('timeline', 'Could not read the timeline (${r.status}).');
    return parseTimeline(r.json);
  }

  Future<CatClawExplanation> explain(String card) async {
    if (!RegExp(r'^[A-Za-z0-9:_.\-]{1,60}$').hasMatch(card)) {
      throw const CatClawException('bad_card', 'Unknown card.');
    }
    final r = await _get('/edge/api/explain', q: {'card': card});
    return CatClawExplanation.fromJson(r.json);
  }

  Future<List<CatClawMember>> members() async {
    final r = await _get('/edge/api/members/remote', extra: const {'x-edge-action': 'members'});
    return r.status == 200 ? parseMembers(r.json) : throw CatClawException('members', 'Could not read members (${r.status}).');
  }

  Future<List<CatClawRoute>> routing() async {
    final r = await _get('/edge/api/routing');
    return r.status == 200 ? parseRouting(r.json) : throw CatClawException('routing', 'Could not read routing (${r.status}).');
  }

  /// "Ask NetClaw" about one card. Read-only on the Border. Returns the answer text.
  Future<String> ask(String card, String question) async {
    if (!RegExp(r'^[A-Za-z0-9:_.\-]{1,60}$').hasMatch(card)) {
      throw const CatClawException('bad_card', 'Unknown card.');
    }
    final s = await session();
    final r = await transport.send(
      'POST',
      _u('/edge/api/explain/ask'),
      headers: {
        'cookie': '${s.cookieName}=${s.cookieValue}',
        'content-type': 'application/json',
        'x-edge-action': 'explain',
        if (_installation != null) 'x-netclaw-installation': _installation!,
      },
      body: jsonEncode({'card': card, if (question.trim().isNotEmpty) 'question': question.trim().length > 500 ? question.trim().substring(0, 500) : question.trim()}),
    );
    final j = r.json;
    if (r.status == 404 || r.status == 405) {
      throw const CatClawException('unavailable', 'This Border cannot answer questions about cards yet.');
    }
    if (j is Map && j['ok'] == true && j['answer'] is String) return j['answer'] as String;
    throw CatClawException('ask', j is Map && j['message'] is String ? j['message'] as String : 'NetClaw could not answer right now.');
  }

  /// The cookie for the in-app WebView: a read session, or (after [confirm]) a write session. Never the switch password.
  Future<CatClawSession> webSession({bool write = false, Future<bool> Function()? confirm}) =>
      session(write: write, confirm: confirm);
}
