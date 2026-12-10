import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/client_version.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';

void main() {
  test('client version constant matches pubspec', () {
    final pubspec = File('pubspec.yaml').readAsStringSync();
    final m = RegExp(r'^version:\s*([0-9.]+)\+', multiLine: true).firstMatch(pubspec)!;
    expect(kNetClawClientVersion, m.group(1));
  });
  test('an app older than the Border minimum is outdated', () {
    final r = borderVersionGate({'netclaw': {'version': '3.0.0', 'minimumClient': '3.0.0'}}, client: '2.0.0');
    expect(r.clientOutdated, isTrue);
    expect(const CloudOwnerError('client_outdated').toString(), contains('Update NetClaw'));
  });
  test('a matching Border passes silently', () {
    final r = borderVersionGate({'netclaw': {'version': '2.1.0', 'minimumClient': '2.0.0'}}, client: '2.0.0');
    expect(r.clientOutdated, isFalse);
    expect(r.notice, isNull);
  });
  test('a 1.x Border connects with a notice', () {
    expect(borderVersionGate({'kind': 'openclaw'}, client: '2.0.0').notice, contains('(1.x)'));
    expect(borderVersionGate({'netclaw': {'version': '1.27.1', 'minimumClient': '1.0.0'}}, client: '2.0.0').notice,
        contains('runs NetClaw 1.27.1'));
  });
  test('malformed fields never block', () {
    for (final v in [null, 'x', {'version': 'two', 'minimumClient': '9.0.0'}]) {
      expect(borderVersionGate({'netclaw': v}, client: '2.0.0').clientOutdated, isFalse);
    }
  });
  test('store links are fixed, not Border-supplied', () {
    expect(kIosStoreUrl.host, 'apps.apple.com');
    expect(kAndroidStoreUrl.queryParameters['id'], 'ca.automateyournetwork.netclaw.mobile');
  });
}
