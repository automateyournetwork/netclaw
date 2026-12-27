/// Tolerant parsers for the Edge Border's JSON (a missing or odd field never throws: the screen shows what it can).
/// What the Border says about itself at GET `<edge origin>/api/runtime`: `capabilities.edgeProfile`
/// = {schema: 1, features: [...]} marks an Edge Border (CatClaw). Absent on every ordinary Border.
class CatClawProfile {
  final bool isCatClaw;
  final Set<String> features;
  final String? installationId;
  const CatClawProfile({
    required this.isCatClaw,
    this.features = const {},
    this.installationId,
  });

  /// `qrFlag`: the QR said `catclaw: true`. `runtime`: the decoded /api/runtime JSON, or null when it could not be read.
  /// Either signal is enough; an unreadable runtime never turns a QR-flagged Border off.
  factory CatClawProfile.detect({
    bool qrFlag = false,
    bool storedFlag = false,
    Map<String, dynamic>? runtime,
  }) {
    Map<String, dynamic>? profile;
    final caps = runtime?['capabilities'];
    if (caps is Map && caps['edgeProfile'] is Map) {
      profile = Map<String, dynamic>.from(caps['edgeProfile'] as Map);
    }
    final marked = profile != null && profile['schema'] == 1;
    final features = <String>{
      if (marked && profile['features'] is List)
        for (final f in profile['features'] as List)
          if (f is String && f.length <= 40) f,
    };
    final inst = runtime?['installationId'];
    return CatClawProfile(
      isCatClaw: marked || qrFlag || storedFlag,
      features: features,
      installationId: inst is String ? inst : null,
    );
  }

  /// No edgeProfile (older Edge, or the marker not shipped yet): assume the features the Edge routes have always had.
  bool has(String feature) => features.isEmpty || features.contains(feature);
}

enum CatClawColour { green, yellow, red, unknown }

CatClawColour colourOf(Object? v) => switch (v) {
  'green' => CatClawColour.green,
  'yellow' => CatClawColour.yellow,
  'red' => CatClawColour.red,
  _ => CatClawColour.unknown,
};

String _s(Object? v, [int max = 400]) {
  final t = v == null ? '' : '$v';
  return t.length > max ? t.substring(0, max) : t;
}

class CatClawCheck {
  final String id, status, headline, evidence;
  const CatClawCheck(this.id, this.status, this.headline, this.evidence);
  factory CatClawCheck.fromJson(Map j) => CatClawCheck(
    _s(j['id'], 80),
    _s(j['status'], 20),
    _s(j['headline'], 200),
    _s(j['evidence'], 400),
  );
}

class CatClawVerdict {
  final CatClawColour colour;
  final String reason;
  final String name;
  final double? updatedAt;
  final List<CatClawCheck> checks;
  const CatClawVerdict(
    this.colour,
    this.reason,
    this.name,
    this.updatedAt,
    this.checks,
  );
  static const unknown = CatClawVerdict(
    CatClawColour.unknown,
    'No health verdict has been published yet.',
    'CatClaw',
    null,
    [],
  );

  factory CatClawVerdict.fromJson(Object? j) {
    if (j is! Map) return unknown;
    final status = colourOf(j['status']);
    return CatClawVerdict(
      status,
      status == CatClawColour.unknown && j['reason'] == null
          ? unknown.reason
          : _s(j['reason'], 320),
      _s(j['name'] ?? 'CatClaw', 60),
      (j['updated_at'] as num?)?.toDouble(),
      [
        if (j['checks'] is List)
          for (final c in j['checks'] as List)
            if (c is Map) CatClawCheck.fromJson(c),
      ],
    );
  }
}

class CatClawFinding {
  final String severity, text, evidence, card;
  const CatClawFinding(this.severity, this.text, this.evidence, this.card);
  factory CatClawFinding.fromJson(Map j) => CatClawFinding(
    _s(j['severity'] ?? 'info', 20).toLowerCase(),
    _s(j['text'] ?? j['title'], 300),
    _s(j['evidence'], 600),
    _s(j['card'] ?? j['card_title'] ?? j['source'] ?? 'Other', 80),
  );
}

int severityRank(String s) => switch (s) {
  'critical' => 2,
  'warning' => 1,
  _ => 0,
};

/// Findings grouped by severity (critical first) and then by card, in a stable order.
List<MapEntry<String, Map<String, List<CatClawFinding>>>> groupFindings(
  List<CatClawFinding> all,
) {
  final bySev = <String, Map<String, List<CatClawFinding>>>{};
  for (final f in all) {
    bySev.putIfAbsent(f.severity, () => {}).putIfAbsent(f.card, () => []).add(f);
  }
  final keys = bySev.keys.toList()
    ..sort((a, b) => severityRank(b).compareTo(severityRank(a)));
  return [for (final k in keys) MapEntry(k, bySev[k]!)];
}

class CatClawItem {
  final String id, severity, title, detail, source;
  final double t;
  final List<String> evidence;
  const CatClawItem(
    this.id,
    this.t,
    this.severity,
    this.title,
    this.detail,
    this.evidence,
    this.source,
  );
  factory CatClawItem.fromJson(Map j) => CatClawItem(
    _s(j['id'], 80),
    (j['t'] as num?)?.toDouble() ?? 0,
    _s(j['severity'] ?? 'info', 20),
    _s(j['title'], 300),
    _s(j['detail'], 600),
    [
      if (j['evidence'] is List)
        for (final e in j['evidence'] as List) _s(e, 400),
    ],
    _s(j['source'], 80),
  );
}

/// One row of the Timeline: either an episode (summary + its items) or a single item.
class CatClawEntry {
  final bool episode;
  final String summary;
  final List<CatClawItem> items;
  const CatClawEntry(this.episode, this.summary, this.items);
  String get severity => items.isEmpty
      ? 'info'
      : items.map((i) => i.severity).reduce((a, b) => severityRank(a) >= severityRank(b) ? a : b);
}

List<CatClawEntry> parseTimeline(Object? j) {
  if (j is! Map || j['entries'] is! List) return const [];
  final out = <CatClawEntry>[];
  for (final e in j['entries'] as List) {
    if (e is! Map) continue;
    if (e['type'] == 'episode') {
      out.add(
        CatClawEntry(true, _s(e['summary'], 500), [
          if (e['items'] is List)
            for (final i in e['items'] as List)
              if (i is Map) CatClawItem.fromJson(i),
        ]),
      );
    } else if (e['item'] is Map) {
      final it = CatClawItem.fromJson(e['item'] as Map);
      out.add(CatClawEntry(false, it.title, [it]));
    }
  }
  return out;
}

class CatClawExplanation {
  final bool ok;
  final String title, verdict, reason;
  final List<MapEntry<String, String>> values;
  const CatClawExplanation(this.ok, this.title, this.verdict, this.reason, this.values);
  factory CatClawExplanation.fromJson(Object? j) {
    if (j is! Map) return const CatClawExplanation(false, '', '', '', []);
    final vals = <MapEntry<String, String>>[];
    final v = j['values'] ?? j['checks'];
    if (v is List) {
      for (final x in v) {
        if (x is Map) {
          vals.add(MapEntry(_s(x['label'] ?? x['id'] ?? x['name'], 80), _s(x['value'] ?? x['evidence'] ?? x['headline'], 300)));
        }
      }
    }
    return CatClawExplanation(
      j['ok'] == true,
      _s(j['title'] ?? j['card'], 120),
      _s(j['verdict'] ?? j['status'], 20),
      _s(j['reason'] ?? j['message'], 500),
      vals,
    );
  }
}

class CatClawMember {
  final String name, where, state;
  final bool live;
  final double? lastSeenS;
  final List<String> skills;
  const CatClawMember(this.name, this.where, this.state, this.live, this.lastSeenS, this.skills);
  factory CatClawMember.fromJson(Map j) => CatClawMember(
    _s(j['name'] ?? j['member_id'], 80),
    _s(j['where'], 20),
    _s(j['state'], 30),
    j['live'] == true,
    (j['last_seen_s'] as num?)?.toDouble(),
    [if (j['skills'] is List) for (final s in j['skills'] as List) _s(s, 60)],
  );

  /// Cold/warm/hot in plain words from what the Border reports: not connected = cold; connected but quiet = warm; live = hot.
  String get temperature => live
      ? ((lastSeenS ?? 0) < 120 ? 'hot' : 'warm')
      : (state == 'enrolled' || state == 'active' ? 'warm' : 'cold');
}

List<CatClawMember> parseMembers(Object? j) => [
  if (j is Map && j['members'] is List)
    for (final m in j['members'] as List)
      if (m is Map && m['where'] != 'edge') CatClawMember.fromJson(m),
];

class CatClawRoute {
  final String protocol, verdict, line;
  const CatClawRoute(this.protocol, this.verdict, this.line);
}

List<CatClawRoute> parseRouting(Object? j) {
  final out = <CatClawRoute>[];
  if (j is Map && j['routing'] is Map) {
    (j['routing'] as Map).forEach((k, v) {
      if (v is Map) {
        out.add(CatClawRoute(_s(k, 30), _s(v['verdict'], 20), _s(v['line'] ?? v['summary'] ?? v['detail'] ?? '', 300)));
      }
    });
  }
  return out;
}
