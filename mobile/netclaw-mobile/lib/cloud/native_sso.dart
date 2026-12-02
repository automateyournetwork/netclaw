import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';

String _randomToken() {
  final random = Random.secure();
  return base64Url
      .encode(List.generate(32, (_) => random.nextInt(256)))
      .replaceAll('=', '');
}

/// An attempt lives only in this process and belongs to one verified Border.
class NativeSsoAttempt {
  final String state = _randomToken();
  final String _verifier = _randomToken();
  final String origin;
  final String? subject;
  late final DateTime expires;
  late final Uri destination;
  bool _used = false;
  NativeSsoAttempt(this.origin, {this.subject});

  String get challenge => base64Url
      .encode(sha256.convert(ascii.encode(_verifier)).bytes)
      .replaceAll('=', '');

  void acceptStart(Map<String, dynamic> start, DateTime now) {
    final url = Uri.tryParse(
      start['authorizationUrl'] is String ? start['authorizationUrl'] : '',
    );
    final duration = start['expiresIn'];
    if (url == null ||
        !url.isAbsolute ||
        url.scheme != 'https' ||
        url.origin != origin ||
        url.userInfo.isNotEmpty ||
        url.hasFragment ||
        duration is! int ||
        duration < 1 ||
        duration > 1800) {
      throw const FormatException('Invalid Border authorization.');
    }
    destination = url;
    expires = now.add(Duration(seconds: duration));
  }

  bool matches(Uri uri) {
    final q = uri.queryParametersAll;
    return uri.scheme == 'ca.automateyournetwork.netclaw.mobile' &&
        !uri.hasAuthority &&
        uri.path == '/sso/complete' &&
        !uri.hasFragment &&
        q.length == 2 &&
        q['state']?.length == 1 &&
        q['state']!.single == state &&
        q['code']?.length == 1 &&
        RegExp(r'^[A-Za-z0-9_-]{32,256}$').hasMatch(q['code']!.single);
  }

  Map<String, String> redeem(Uri uri, DateTime now) {
    if (_used || !now.isBefore(expires) || !matches(uri)) {
      throw const FormatException('Border sign-in expired or changed.');
    }
    _used = true;
    return {
      'state': state,
      'code': uri.queryParameters['code']!,
      'verifier': _verifier,
    };
  }
}
