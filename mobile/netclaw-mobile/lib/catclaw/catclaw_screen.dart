import 'dart:async';

import 'package:flutter/material.dart';

import 'catclaw_alerts.dart';
import 'catclaw_client.dart';
import 'catclaw_models.dart';
import 'catclaw_web.dart';

Color colourFor(CatClawColour c) => switch (c) {
  CatClawColour.green => const Color(0xFF2E9E5B),
  CatClawColour.yellow => const Color(0xFFD9A400),
  CatClawColour.red => const Color(0xFFD64545),
  CatClawColour.unknown => const Color(0xFF7A8794),
};

String colourWord(CatClawColour c) => switch (c) {
  CatClawColour.green => 'Healthy',
  CatClawColour.yellow => 'Needs a look',
  CatClawColour.red => 'Needs attention',
  CatClawColour.unknown => 'Unknown',
};

/// The CatClaw area: a live status header, native lists (Findings, Timeline, Cards, Members, Routing, Time and Border) and
/// full-fidelity embedded pages. Shown only for an Edge Border; an ordinary Border never reaches this screen.
class CatClawScreen extends StatefulWidget {
  final CatClawClient client;
  final CatClawProfile profile;
  final String borderName;

  /// Posts a local notification (wired to LocalNotifications by the app; null in tests).
  final void Function(String title, String body)? notify;

  /// Biometric confirmation (the same one approvals use) before any session that can change the switch.
  final Future<bool> Function()? confirm;
  final Duration pollEvery;
  const CatClawScreen({
    super.key,
    required this.client,
    required this.profile,
    this.borderName = 'CatClaw',
    this.notify,
    this.confirm,
    this.pollEvery = const Duration(seconds: 20),
  });

  @override
  State<CatClawScreen> createState() => _CatClawScreenState();
}

class _CatClawScreenState extends State<CatClawScreen> {
  CatClawVerdict _verdict = CatClawVerdict.unknown;
  List<CatClawFinding> _findings = const [];
  String? _error;
  Timer? _timer;
  final _watcher = CatClawColourWatcher();

  @override
  void initState() {
    super.initState();
    _poll();
    _timer = Timer.periodic(widget.pollEvery, (_) => _poll());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _poll() async {
    try {
      final b = await widget.client.bundle();
      final alert = _watcher.observe(b.verdict);
      if (alert != null) widget.notify?.call(alert.title, alert.body);
      if (mounted) setState(() { _verdict = b.verdict; _findings = b.findings; _error = null; });
    } on CatClawException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'The Border is not reachable.');
    }
  }

  void _web(String path, String title, {bool write = false}) => Navigator.of(context).push(
    MaterialPageRoute(
      builder: (_) => CatClawWebScreen(client: widget.client, path: path, title: title, write: write, confirm: widget.confirm),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final colour = colourFor(_verdict.colour);
    return DefaultTabController(
      length: 6,
      child: Scaffold(
        appBar: AppBar(
          title: Text(_verdict.name == 'CatClaw' ? widget.borderName : _verdict.name),
          actions: [
            PopupMenuButton<String>(
              tooltip: 'Open the full pages',
              icon: const Icon(Icons.open_in_browser),
              onSelected: (v) => switch (v) {
                'edge' => _web('/edge', 'Edge'),
                'viz' => _web('/edge/viz', 'Live telemetry'),
                'chat' => _web('/chat', 'Chat'),
                _ => _web('/edge', 'Edge (changes enabled)', write: true),
              },
              itemBuilder: (_) => const [
                PopupMenuItem(value: 'edge', child: Text('Edge dashboard')),
                PopupMenuItem(value: 'viz', child: Text('Live telemetry')),
                PopupMenuItem(value: 'chat', child: Text('NetClaw chat')),
                PopupMenuItem(value: 'edge-write', child: Text('Edge with change access (confirm)')),
              ],
            ),
          ],
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(96),
            child: Column(children: [
              Container(
                key: const Key('catclaw-header'),
                width: double.infinity,
                color: colour,
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                child: Text(
                  _error != null
                      ? _error!
                      : '${colourWord(_verdict.colour)}: ${_verdict.reason}',
                  style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600),
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              const TabBar(isScrollable: true, tabs: [
                Tab(text: 'Findings'), Tab(text: 'Timeline'), Tab(text: 'Cards'),
                Tab(text: 'Members'), Tab(text: 'Routing'), Tab(text: 'Time & Border'),
              ]),
            ]),
          ),
        ),
        body: TabBarView(children: [
          FindingsTab(findings: _findings, onRefresh: _poll),
          TimelineTab(client: widget.client),
          CardsTab(client: widget.client, verdict: _verdict, canAsk: widget.profile.has('explain_ask')),
          MembersTab(client: widget.client),
          RoutingTab(client: widget.client),
          CardsTab(
            client: widget.client,
            verdict: CatClawVerdict(_verdict.colour, _verdict.reason, _verdict.name, _verdict.updatedAt,
                _verdict.checks.where((c) => RegExp(r'ntp|time|clock|border|container|ioxapp|iox').hasMatch(c.id.toLowerCase())).toList()),
            canAsk: widget.profile.has('explain_ask'),
            emptyText: 'No Time or Border container checks reported yet.',
          ),
        ]),
      ),
    );
  }
}

Color severityColour(String s) => switch (s) {
  'critical' => const Color(0xFFD64545),
  'warning' => const Color(0xFFD9A400),
  _ => const Color(0xFF7A8794),
};

class FindingsTab extends StatelessWidget {
  final List<CatClawFinding> findings;
  final Future<void> Function() onRefresh;
  const FindingsTab({super.key, required this.findings, required this.onRefresh});

  @override
  Widget build(BuildContext context) {
    final groups = groupFindings(findings);
    return RefreshIndicator(
      onRefresh: onRefresh,
      child: groups.isEmpty
          ? ListView(children: const [Padding(padding: EdgeInsets.all(24), child: Text('No findings. Nothing needs attention right now.'))])
          : ListView(children: [
              for (final sev in groups) ...[
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
                  child: Text(sev.key.toUpperCase(), style: TextStyle(fontWeight: FontWeight.bold, color: severityColour(sev.key))),
                ),
                for (final card in sev.value.entries) ...[
                  Padding(padding: const EdgeInsets.symmetric(horizontal: 16), child: Text(card.key, style: Theme.of(context).textTheme.labelLarge)),
                  for (final f in card.value)
                    ListTile(dense: true, title: Text(f.text), subtitle: f.evidence.isEmpty ? null : Text(f.evidence)),
                ],
              ],
            ]),
    );
  }
}

class TimelineTab extends StatefulWidget {
  final CatClawClient client;
  const TimelineTab({super.key, required this.client});
  @override
  State<TimelineTab> createState() => _TimelineTabState();
}

class _TimelineTabState extends State<TimelineTab> with AutomaticKeepAliveClientMixin {
  String _window = '6h', _sev = 'info';
  List<CatClawEntry> _entries = const [];
  String? _error;
  bool _loading = true;
  @override
  bool get wantKeepAlive => true;

  @override
  void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final e = await widget.client.timeline(window: _window, minSeverity: _sev);
      if (mounted) setState(() { _entries = e; _error = null; _loading = false; });
    } catch (e) {
      if (mounted) setState(() { _error = e is CatClawException ? e.message : 'Could not read the timeline.'; _loading = false; });
    }
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return Column(children: [
      Padding(
        padding: const EdgeInsets.all(8),
        child: Wrap(spacing: 8, children: [
          for (final w in const ['1h', '6h', '24h', '7d'])
            ChoiceChip(label: Text(w), selected: _window == w, onSelected: (_) { _window = w; _load(); }),
          for (final s in const ['info', 'warning', 'critical'])
            ChoiceChip(label: Text('$s+'), selected: _sev == s, onSelected: (_) { _sev = s; _load(); }),
        ]),
      ),
      if (_loading) const LinearProgressIndicator(),
      if (_error != null) Padding(padding: const EdgeInsets.all(16), child: Text(_error!)),
      Expanded(
        child: _entries.isEmpty && !_loading
            ? const Center(child: Text('Nothing happened in this window.'))
            : ListView(children: [
                for (final e in _entries)
                  ExpansionTile(
                    leading: Icon(e.episode ? Icons.timeline : Icons.circle, size: 16, color: severityColour(e.severity)),
                    title: Text(e.summary),
                    subtitle: e.episode ? Text('${e.items.length} events') : null,
                    children: [
                      for (final i in e.items)
                        ListTile(dense: true, title: Text(i.title), subtitle: Text([if (i.detail.isNotEmpty) i.detail, ...i.evidence].join('\n'))),
                    ],
                  ),
              ]),
      ),
    ]);
  }
}

class CardsTab extends StatelessWidget {
  final CatClawClient client;
  final CatClawVerdict verdict;
  final bool canAsk;
  final String emptyText;
  const CardsTab({super.key, required this.client, required this.verdict, required this.canAsk, this.emptyText = 'No cards reported yet.'});

  @override
  Widget build(BuildContext context) => verdict.checks.isEmpty
      ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Text(emptyText)))
      : ListView(children: [
          for (final c in verdict.checks)
            ListTile(
              leading: Icon(Icons.circle, size: 14, color: switch (c.status) { 'ok' => const Color(0xFF2E9E5B), 'warn' => const Color(0xFFD9A400), 'critical' => const Color(0xFFD64545), _ => const Color(0xFF7A8794) }),
              title: Text(c.headline.isEmpty ? c.id : c.headline),
              subtitle: Text(c.evidence.isEmpty ? c.id : c.evidence),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => CardDetailScreen(client: client, card: c, canAsk: canAsk))),
            ),
        ]);
}

class CardDetailScreen extends StatefulWidget {
  final CatClawClient client;
  final CatClawCheck card;
  final bool canAsk;
  const CardDetailScreen({super.key, required this.client, required this.card, required this.canAsk});
  @override
  State<CardDetailScreen> createState() => _CardDetailScreenState();
}

class _CardDetailScreenState extends State<CardDetailScreen> {
  CatClawExplanation? _why;
  String? _whyError, _answer, _askError;
  bool _asking = false;
  final _q = TextEditingController();

  @override
  void initState() {
    super.initState();
    widget.client.explain(widget.card.id).then((e) { if (mounted) setState(() => _why = e); }).catchError((Object e) {
      if (mounted) setState(() => _whyError = e is CatClawException ? e.message : 'Could not read the evidence.');
    });
  }

  @override
  void dispose() { _q.dispose(); super.dispose(); }

  Future<void> _ask() async {
    setState(() { _asking = true; _askError = null; });
    try {
      final a = await widget.client.ask(widget.card.id, _q.text);
      if (mounted) setState(() { _answer = a; _asking = false; });
    } catch (e) {
      if (mounted) setState(() { _askError = e is CatClawException ? e.message : 'NetClaw could not answer right now.'; _asking = false; });
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.card.headline.isEmpty ? widget.card.id : widget.card.headline)),
    body: ListView(padding: const EdgeInsets.all(16), children: [
      Text(widget.card.evidence.isEmpty ? widget.card.headline : widget.card.evidence, style: Theme.of(context).textTheme.titleMedium),
      const SizedBox(height: 16),
      Text('Why?', style: Theme.of(context).textTheme.titleSmall),
      if (_whyError != null) Text(_whyError!),
      if (_why == null && _whyError == null) const LinearProgressIndicator(),
      if (_why != null) ...[
        if (_why!.reason.isNotEmpty) Text(_why!.reason),
        for (final v in _why!.values) ListTile(dense: true, title: Text(v.key), subtitle: Text(v.value)),
      ],
      if (widget.canAsk) ...[
        const Divider(height: 32),
        Text('Ask NetClaw', style: Theme.of(context).textTheme.titleSmall),
        const Text('Read-only: NetClaw explains; it changes nothing.'),
        TextField(controller: _q, maxLength: 500, decoration: const InputDecoration(hintText: 'Optional question about this card')),
        FilledButton(onPressed: _asking ? null : _ask, child: Text(_asking ? 'Asking...' : 'Ask NetClaw')),
        if (_askError != null) Padding(padding: const EdgeInsets.only(top: 8), child: Text(_askError!)),
        if (_answer != null) Padding(padding: const EdgeInsets.only(top: 8), child: SelectableText(_answer!)),
      ],
    ]),
  );
}

class MembersTab extends StatelessWidget {
  final CatClawClient client;
  const MembersTab({super.key, required this.client});
  @override
  Widget build(BuildContext context) => FutureBuilder<List<CatClawMember>>(
    future: client.members(),
    builder: (c, s) {
      if (s.hasError) return Center(child: Text(s.error is CatClawException ? (s.error as CatClawException).message : 'Could not read members.'));
      if (!s.hasData) return const Center(child: CircularProgressIndicator());
      final list = s.data!;
      return list.isEmpty
          ? const Center(child: Text('No members yet.'))
          : ListView(children: [
              for (final m in list)
                ListTile(
                  leading: Icon(Icons.thermostat, color: switch (m.temperature) { 'hot' => const Color(0xFFD64545), 'warm' => const Color(0xFFD9A400), _ => const Color(0xFF4A90D9) }),
                  title: Text(m.name),
                  subtitle: Text('${m.temperature} · ${m.where == 'remote' ? 'NCFED remote member' : 'on this switch'}${m.skills.isEmpty ? '' : ' · ${m.skills.length} skills'}'),
                ),
            ]);
    },
  );
}

class RoutingTab extends StatelessWidget {
  final CatClawClient client;
  const RoutingTab({super.key, required this.client});
  @override
  Widget build(BuildContext context) => FutureBuilder<List<CatClawRoute>>(
    future: client.routing(),
    builder: (c, s) {
      if (s.hasError) return Center(child: Text(s.error is CatClawException ? (s.error as CatClawException).message : 'Could not read routing.'));
      if (!s.hasData) return const Center(child: CircularProgressIndicator());
      return s.data!.isEmpty
          ? const Center(child: Text('No routing neighbours reported.'))
          : ListView(children: [for (final r in s.data!) ListTile(title: Text(r.protocol.toUpperCase()), subtitle: Text(r.line.isEmpty ? r.verdict : r.line), trailing: Text(r.verdict))]);
    },
  );
}
