import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/catclaw/catclaw_alerts.dart';
import 'package:netclaw_mobile/catclaw/catclaw_client.dart';
import 'package:netclaw_mobile/catclaw/catclaw_models.dart';
import 'package:netclaw_mobile/catclaw/catclaw_screen.dart';
import 'package:netclaw_mobile/catclaw/catclaw_web.dart';

class FakeTransport implements CatClawTransport {
  final calls = <({String method, Uri uri, Map<String, String> headers, String? body})>[];
  int sessionStatus = 200;
  String sessionCode = '';
  String scopeGranted = 'read';
  int bundleStatus = 200;
  int unauthorizedOnce = 0;
  Map<String, dynamic> verdict = {'status': 'green', 'reason': 'All checks pass.', 'name': 'cat9k', 'checks': []};

  @override
  Future<CatClawResponse> send(String method, Uri uri, {Map<String, String> headers = const {}, String? body}) async {
    calls.add((method: method, uri: uri, headers: headers, body: body));
    switch (uri.path) {
      case '/api/runtime':
        return CatClawResponse(200, jsonEncode({'installationId': 'inst-1', 'capabilities': {'edgeProfile': {'schema': 1, 'features': ['timeline', 'explain_ask']}}}));
      case '/edge/api/mobile/session/challenge':
        return CatClawResponse(200, jsonEncode({'ok': true, 'nonce': 'ab' * 32}));
      case '/edge/api/mobile/session':
        if (sessionStatus != 200) return CatClawResponse(sessionStatus, jsonEncode({'ok': false, 'code': sessionCode}));
        final scope = jsonDecode(body!)['scope'];
        return CatClawResponse(200, jsonEncode({'ok': true, 'cookie_name': 'nc_edge', 'cookie_value': 'tok-$scope-${calls.length}', 'expires_in_s': 600, 'scope': scope}));
      case '/edge/api/mobile/catclaw':
        if (unauthorizedOnce > 0) { unauthorizedOnce--; return const CatClawResponse(401, '{}'); }
        return CatClawResponse(bundleStatus, jsonEncode({'ok': true, 'verdict': verdict, 'findings': [
          {'severity': 'warning', 'text': 'Fan 2 is slow', 'evidence': '3100 rpm', 'card': 'Hardware'},
          {'severity': 'critical', 'text': 'CPU 95%', 'card': 'CPU'},
        ]}));
      case '/edge/api/explain/ask':
        return CatClawResponse(200, jsonEncode({'ok': true, 'answer': 'CPU is high because of a loop.'}));
    }
    return const CatClawResponse(404, '{}');
  }
}

CatClawClient clientFor(FakeTransport t, {List<Uint8List>? signed}) => CatClawClient(
  origin: 'https://catclaw.example.org:8443',
  memberId: 'risk/p1',
  sign: (d) async { signed?.add(d); return Uint8List.fromList([1, 2, 255]); },
  transport: t,
);

void main() {
  group('profile detection', () {
    test('the edgeProfile marker, the QR flag or the stored flag each make it CatClaw; none does not', () {
      final marked = CatClawProfile.detect(runtime: {'capabilities': {'edgeProfile': {'schema': 1, 'features': ['timeline']}}});
      expect(marked.isCatClaw, isTrue);
      expect(marked.has('timeline'), isTrue);
      expect(marked.has('explain_ask'), isFalse);
      expect(CatClawProfile.detect(qrFlag: true, runtime: null).isCatClaw, isTrue);
      expect(CatClawProfile.detect(storedFlag: true).isCatClaw, isTrue);
      final ordinary = CatClawProfile.detect(runtime: {'installationId': 'x', 'capabilities': {'hud': true}});
      expect(ordinary.isCatClaw, isFalse);
      expect(ordinary.installationId, 'x');
    });
    test('a marker with another schema, or garbage, is not trusted; its absence is tolerated', () {
      expect(CatClawProfile.detect(runtime: {'capabilities': {'edgeProfile': {'schema': 2}}}).isCatClaw, isFalse);
      expect(CatClawProfile.detect(runtime: {'capabilities': 'nope'}).isCatClaw, isFalse);
      expect(CatClawProfile.detect(runtime: {}).has('anything'), isTrue, reason: 'no marker: assume the routes that always existed');
    });
  });

  group('models', () {
    test('findings group by severity then card, critical first', () {
      final g = groupFindings([
        const CatClawFinding('info', 'i', '', 'A'), const CatClawFinding('critical', 'c', '', 'B'),
        const CatClawFinding('warning', 'w1', '', 'A'), const CatClawFinding('warning', 'w2', '', 'A'),
      ]);
      expect(g.map((e) => e.key), ['critical', 'warning', 'info']);
      expect(g[1].value['A']!.length, 2);
    });
    test('timeline: episodes expand to items; odd input does not throw', () {
      final e = parseTimeline({'entries': [
        {'type': 'episode', 'summary': 'Gi1/0/3 went down, then OSPF lost a neighbour.', 'items': [
          {'id': 'a', 't': 1, 'severity': 'warning', 'title': 'Gi1/0/3 down', 'evidence': ['link down']},
          {'id': 'b', 't': 2, 'severity': 'critical', 'title': 'OSPF lost a neighbour'}]},
        {'type': 'item', 'item': {'id': 'c', 't': 3, 'severity': 'info', 'title': 'Saved config'}},
        'junk', {'type': 'episode'}]});
      expect(e.length, 3);
      expect(e[0].episode, isTrue);
      expect(e[0].items.length, 2);
      expect(e[0].severity, 'critical');
      expect(parseTimeline('nonsense'), isEmpty);
      expect(parseTimeline(null), isEmpty);
    });
    test('verdict: colours, reason, and a missing verdict is "unknown", never green', () {
      expect(CatClawVerdict.fromJson({'status': 'red', 'reason': 'CPU is 95%'}).colour, CatClawColour.red);
      expect(CatClawVerdict.fromJson(null).colour, CatClawColour.unknown);
      expect(CatClawVerdict.fromJson({}).colour, CatClawColour.unknown);
    });
    test('members: cold, warm, hot; phones are not listed', () {
      final m = parseMembers({'members': [
        {'name': 'jev', 'where': 'remote', 'state': 'active', 'live': true, 'last_seen_s': 10, 'skills': ['a']},
        {'name': 'cve', 'where': 'on_box', 'state': 'enrolled', 'live': false},
        {'name': 'old', 'where': 'remote', 'state': 'quarantined', 'live': false},
        {'name': 'phone', 'where': 'edge', 'state': 'active', 'live': true}]});
      expect(m.map((x) => x.temperature), ['hot', 'warm', 'cold']);
      expect(m.length, 3);
    });
  });

  group('red alert', () {
    test('fires on the change to red, not while it stays red, and again after leaving red', () {
      final w = CatClawColourWatcher();
      CatClawVerdict v(String s) => CatClawVerdict.fromJson({'status': s, 'reason': 'why', 'name': 'sw'});
      expect(w.observe(v('green')), isNull);
      expect(w.observe(v('red'))!.title, 'sw turned red');
      expect(w.observe(v('red')), isNull);
      expect(w.observe(v('yellow')), isNull);
      expect(w.observe(v('red')), isNotNull);
    });
    test('first reading red notifies unless told not to', () {
      CatClawVerdict red() => CatClawVerdict.fromJson({'status': 'red', 'reason': 'x'});
      expect(CatClawColourWatcher().observe(red()), isNotNull);
      expect(CatClawColourWatcher(notifyIfFirstIsRed: false).observe(red()), isNull);
    });
  });

  group('web view origin lock', () {
    final origin = Uri.parse('https://catclaw.example.org:8443');
    test('only the Border origin loads', () {
      expect(isAllowedWebUrl(origin, 'https://catclaw.example.org:8443/edge/viz'), isTrue);
      expect(isAllowedWebUrl(origin, 'about:blank'), isTrue);
      for (final bad in ['http://catclaw.example.org:8443/edge', 'https://evil.example.com/', 'https://catclaw.example.org/edge',
        'https://catclaw.example.org.evil.com:8443/', 'javascript:alert(1)', 'file:///etc/passwd', 'intent://x']) {
        expect(isAllowedWebUrl(origin, bad), isFalse, reason: bad);
      }
    });
  });

  group('client', () {
    test('the device key signs the domain-separated challenge; the password is never involved', () async {
      final t = FakeTransport();
      final signed = <Uint8List>[];
      final s = await clientFor(t, signed: signed).session();
      expect(s.scope, 'read');
      expect(utf8.decode(signed.single.sublist(0, webSessionPrefix.length)), 'netclaw.edge.web-session/v1\u0000');
      expect(signed.single.sublist(webSessionPrefix.length), List.filled(32, 0xab));
      final body = jsonDecode(t.calls.last.body!);
      expect(body, {'member_id': 'risk/p1', 'nonce': 'ab' * 32, 'signature': '0102ff', 'scope': 'read'});
      expect(t.calls.map((c) => c.body ?? '').join(), isNot(contains('password')));
    });
    test('a session is reused until it nears expiry', () async {
      final t = FakeTransport();
      var clock = DateTime(2026, 12, 25, 10);
      final c = CatClawClient(origin: 'https://catclaw.example.org:8443', memberId: 'm', sign: (d) async => Uint8List(1), transport: t, now: () => clock);
      await c.session();
      await c.session();
      expect(t.calls.where((x) => x.uri.path == '/edge/api/mobile/session').length, 1);
      clock = clock.add(const Duration(seconds: 560));
      await c.session();
      expect(t.calls.where((x) => x.uri.path == '/edge/api/mobile/session').length, 2);
    });
    test('a write session needs the confirmation first and is refused without it', () async {
      final t = FakeTransport();
      final c = clientFor(t);
      await expectLater(c.session(write: true), throwsA(isA<CatClawException>()));
      await expectLater(c.session(write: true, confirm: () async => false), throwsA(isA<CatClawException>()));
      expect(t.calls, isEmpty, reason: 'nothing was sent to the Border without the confirmation');
      final s = await c.session(write: true, confirm: () async => true);
      expect(s.scope, 'write');
    });
    test('a phone enrolled below privilege 15 is told so in plain words', () async {
      final t = FakeTransport()..sessionStatus = 403..sessionCode = 'privilege';
      await expectLater(
        clientFor(t).session(write: true, confirm: () async => true),
        throwsA(isA<CatClawException>().having((e) => e.message, 'message', contains('privilege-15'))),
      );
    });
    test('a revoked phone is told to enroll again', () async {
      final t = FakeTransport()..sessionStatus = 403..sessionCode = 'device_refused';
      await expectLater(clientFor(t).session(), throwsA(isA<CatClawException>().having((e) => e.message, 'm', contains('Enroll it again'))));
    });
    test('an expired session is renewed once and the call retried', () async {
      final t = FakeTransport()..unauthorizedOnce = 1;
      final b = await clientFor(t).bundle();
      expect(b.verdict.colour, CatClawColour.green);
      expect(t.calls.where((x) => x.uri.path == '/edge/api/mobile/session').length, 2);
    });
    test('requests carry the cookie; ask carries the installation id and the explain header', () async {
      final t = FakeTransport();
      final c = clientFor(t);
      await c.profile();
      final answer = await c.ask('cpu', 'why?');
      expect(answer, contains('loop'));
      final req = t.calls.last;
      expect(req.headers['x-edge-action'], 'explain');
      expect(req.headers['x-netclaw-installation'], 'inst-1');
      expect(req.headers['cookie'], startsWith('nc_edge=tok-read'));
      expect(jsonDecode(req.body!), {'card': 'cpu', 'question': 'why?'});
    });
    test('card ids and the origin are validated before anything is sent', () async {
      final t = FakeTransport();
      await expectLater(clientFor(t).ask('../etc/passwd', ''), throwsA(isA<CatClawException>()));
      await expectLater(clientFor(t).explain('a b'), throwsA(isA<CatClawException>()));
      expect(() => CatClawClient(origin: 'http://catclaw.example.org', memberId: 'm', sign: (d) async => d), throwsArgumentError);
    });
  });

  group('CatClaw screen', () {
    testWidgets('header shows the colour and its one-sentence reason, updates live, and findings are grouped', (tester) async {
      final t = FakeTransport()..verdict = {'status': 'yellow', 'reason': 'CPU is 82%.', 'name': 'cat9k', 'checks': [
        {'id': 'cpu', 'status': 'warn', 'headline': 'CPU is high', 'evidence': '82%'}]};
      final alerts = <String>[];
      await tester.pumpWidget(MaterialApp(home: CatClawScreen(
        client: clientFor(t), profile: const CatClawProfile(isCatClaw: true), borderName: 'Lab CatClaw',
        notify: (title, body) => alerts.add('$title|$body'), pollEvery: const Duration(milliseconds: 200))));
      await tester.pump(const Duration(milliseconds: 50));
      await tester.pump();
      expect(find.textContaining('Needs a look: CPU is 82%.'), findsOneWidget);
      expect(tester.widget<Container>(find.byKey(const Key('catclaw-header'))).color, colourFor(CatClawColour.yellow));
      expect(alerts, isEmpty);
      // live update: turns red -> header changes and a notification is raised once
      t.verdict = {'status': 'red', 'reason': 'Fan 2 failed.', 'name': 'cat9k', 'checks': []};
      await tester.pump(const Duration(milliseconds: 300));
      await tester.pump();
      expect(find.textContaining('Needs attention: Fan 2 failed.'), findsOneWidget);
      expect(alerts, ['cat9k turned red|Fan 2 failed.']);
      await tester.pump(const Duration(milliseconds: 300));
      await tester.pump();
      expect(alerts.length, 1);
      // findings: critical group before warning
      expect(find.text('CRITICAL'), findsOneWidget);
      expect(find.text('Fan 2 is slow'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });
    testWidgets('an unreachable Border says so in the header instead of a stale colour', (tester) async {
      final t = FakeTransport()..sessionStatus = 500;
      await tester.pumpWidget(MaterialApp(home: CatClawScreen(
        client: clientFor(t), profile: const CatClawProfile(isCatClaw: true), pollEvery: const Duration(hours: 1))));
      await tester.pump();
      await tester.pump();
      expect(find.textContaining('Could not sign in to the Border'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });
  });
}
