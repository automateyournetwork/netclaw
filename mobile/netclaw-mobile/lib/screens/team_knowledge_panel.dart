import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import '../cloud/owner_client.dart';

const _kinds = [
  'topology',
  'inventory',
  'dependency',
  'procedure',
  'root_cause',
  'solution',
  'workaround',
  'standard',
  'incident',
];
const _confidence = ['low', 'medium', 'high'];
const _fields = [
  'title',
  'summary',
  'recommendation',
  'technologies',
  'profile',
  'supersedes',
];
const _metadata = [
  'kind',
  'title',
  'summary',
  'technologies',
  'devices',
  'profile',
  'confidence',
  'source',
  'sourceAt',
  'evidenceKind',
  'author',
  'reviewer',
  'created',
  'reviewed',
  'supersedes',
  'state',
  'stale',
  'reason',
  'duplicates',
];
final _id = RegExp(r'^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$');
final _digest = RegExp(r'^[a-f0-9]{64}$');

enum _Page {
  home,
  suggestions,
  draft,
  preview,
  inbox,
  results,
  review,
  entry,
  verified,
}

class TeamKnowledgePanel extends StatefulWidget {
  const TeamKnowledgePanel({
    super.key,
    required this.client,
    required this.subject,
    this.suggestionCount = 0,
    required this.busy,
    required this.run,
  });
  final CloudOwnerClient client;
  final String subject;
  final int suggestionCount;
  final bool busy;
  final Future<void> Function(Future<void> Function()) run;
  @override
  State<TeamKnowledgePanel> createState() => _TeamKnowledgeState();
}

class _TeamKnowledgeState extends State<TeamKnowledgePanel> {
  late final _owns = widget.client.workspaceSessionFence(widget.subject);
  final _query = TextEditingController();
  final _values = {for (final key in _fields) key: TextEditingController()};
  _Page _page = _Page.home;
  List<Json> _rows = [];
  bool _allMemories = false;
  Json? _source, _proposal, _submitted, _selected, _verification;
  String _kind = 'solution', _certainty = 'medium', _message = '';
  Timer? _timer;
  int _generation = 0;
  int get _now => widget.client.now().millisecondsSinceEpoch;
  bool get _current => mounted && _owns();

  void _clear([String message = '']) {
    _generation++;
    _rows = [];
    _source = _proposal = _submitted = _selected = _verification = null;
    _kind = 'solution';
    _certainty = 'medium';
    _message = message;
    _query.clear();
    for (final controller in _values.values) {
      controller.clear();
    }
    _page = _Page.home;
    _timer?.cancel();
  }

  void _expire(int time) {
    _timer?.cancel();
    _timer = Timer(Duration(milliseconds: time - _now), () {
      if (mounted) {
        setState(
          () => _clear('This finding expired. Refresh your suggestions.'),
        );
      }
    });
  }

  Future<Json> _call(String action, [Json? args]) async {
    final generation = _generation;
    if (!_current) throw const CloudOwnerError('workspace_refused');
    final result = await widget.client.workspace(widget.subject, {
      'action': action,
      ...?args,
    });
    if (!_current || generation != _generation) {
      throw const CloudOwnerError('workspace_refused');
    }
    return result;
  }

  List<Json> _records(dynamic value) {
    if (value is! List ||
        value.any(
          (r) => r is! Json || r['id'] is! String || !_id.hasMatch(r['id']),
        )) {
      throw const CloudOwnerError('invalid_response');
    }
    return value.cast<Json>();
  }

  void _run(Future<void> Function() f) {
    final generation = _generation;
    widget.run(() async {
      if (!_current || generation != _generation) return;
      try {
        await f();
      } catch (_) {
        if (_current && generation == _generation) {
          setState(
            () => _clear(
              'The Border could not confirm that action. Refresh the review or search before continuing.',
            ),
          );
        }
        rethrow;
      }
    });
  }

  Future<void> _list(_Page page, {bool allMemories = false}) async {
    final isSource = page == _Page.suggestions;
    final reply = await _call(
      isSource
          ? allMemories
                ? 'memory_list'
                : 'knowledge_suggestions'
          : page == _Page.inbox
          ? 'knowledge_inbox'
          : 'knowledge_search',
      page == _Page.results ? {'query': _query.text.trim()} : null,
    );
    final rows = _records(reply[isSource ? 'memories' : 'entries']);
    if (isSource) {
      rows.removeWhere(
        (r) =>
            r['content'] is! String ||
            r['revision'] is! String ||
            !_id.hasMatch(r['revision']) ||
            r['expires'] is! int ||
            r['expires'] <= _now,
      );
      if (rows.isNotEmpty) {
        _expire(
          rows.map<int>((r) => r['expires']).reduce((a, b) => a < b ? a : b),
        );
      }
    }
    setState(() {
      _rows = rows;
      _allMemories = allMemories;
      _page = page;
      _message = '';
    });
  }

  Future<void> _select(Json row) async {
    if (_page == _Page.suggestions) {
      if (row['expires'] <= _now) {
        setState(_clear);
        return;
      }
      setState(() {
        _source = row;
        _page = _Page.draft;
      });
      _expire(row['expires']);
      return;
    }
    if (row['digest'] is! String || !_digest.hasMatch(row['digest'])) {
      setState(() => _clear('Invalid entry revision.'));
      return;
    }
    final review = _page == _Page.inbox;
    final refreshed = await _call(
      review ? 'knowledge_inbox' : 'knowledge_search',
      review ? null : {'query': _query.text.trim()},
    );
    final candidates = _records(refreshed['entries']).where(
      (r) =>
          r['id'] == row['id'] &&
          r['digest'] == row['digest'] &&
          r['state'] == row['state'],
    );
    if (candidates.isEmpty) {
      setState(
        () => _clear('This entry changed. Reopen the review or search.'),
      );
      return;
    }
    setState(() {
      _selected = candidates.first;
      _page = review ? _Page.review : _Page.entry;
    });
  }

  Json _entry() => {
    for (final key in ['title', 'summary', 'recommendation', 'profile'])
      key: _values[key]!.text.trim(),
    'kind': _kind,
    'confidence': _certainty,
    'supersedes': _values['supersedes']!.text.trim().isEmpty
        ? null
        : _values['supersedes']!.text.trim(),
    'technologies': _values['technologies']!.text
        .split(',')
        .map((v) => v.trim())
        .where((v) => v.isNotEmpty)
        .toList(),
  };
  Json _sourceArgs(Json entry) {
    if (_source == null || _source!['expires'] <= _now) {
      throw const CloudOwnerError('workspace_refused');
    }
    return {
      'memoryId': _source!['id'],
      'memoryRevision': _source!['revision'],
      'entry': entry,
    };
  }

  Future<void> _preview() async {
    final entry = _entry();
    final result = await _call('knowledge_preview', _sourceArgs(entry));
    if (result['id'] is! String ||
        !_id.hasMatch(result['id']) ||
        result['digest'] is! String ||
        !_digest.hasMatch(result['digest']) ||
        result['audience'] != 'knowledge:team' ||
        result['entry'] is! Json) {
      throw const CloudOwnerError('invalid_response');
    }
    setState(() {
      _submitted = entry;
      _proposal = result;
      _page = _Page.preview;
    });
  }

  Future<void> _confirm() async {
    final proposal = _proposal!;
    final result = await _call('knowledge_confirm', {
      ..._sourceArgs(_submitted!),
      'id': proposal['id'],
      'digest': proposal['digest'],
    });
    if (result['id'] != proposal['id'] || result['state'] is! String) {
      throw const CloudOwnerError('invalid_response');
    }
    setState(() => _clear("Proposal ${result['state']}."));
  }

  Future<void> _decide(String decision) async {
    final entry = _selected!;
    final current = _records((await _call('knowledge_inbox'))['entries']);
    if (!current.any(
      (r) => r['id'] == entry['id'] && r['digest'] == entry['digest'],
    )) {
      setState(() => _clear('This assigned review changed. Reopen the inbox.'));
      return;
    }
    // Spec 209 FR-034: every protected approval confirms the person first.
    final method = await widget.client.confirmPerson(
      '${decision == 'approve' ? 'Approve' : 'Reject'} this team knowledge entry',
    );
    if (method == null) return;
    final result = await _call('knowledge_decide', {
      'id': entry['id'],
      'digest': entry['digest'],
      'decision': decision,
      'confirmation_method': method,
    });
    if (result['id'] != entry['id'] || result['state'] is! String) {
      throw const CloudOwnerError('invalid_response');
    }
    setState(() => _clear("Decision recorded. Entry ${result['state']}."));
  }

  Future<void> _verify() async {
    final result = await _call('knowledge_verify', {
      'id': _selected!['id'],
      'digest': _selected!['digest'],
    });
    setState(() {
      _verification = result;
      _page = _Page.verified;
    });
  }

  Widget _button(String label, VoidCallback? action) =>
      TextButton(onPressed: widget.busy ? null : action, child: Text(label));
  Widget _field(String label, TextEditingController c, {int lines = 1}) =>
      TextField(
        key: ValueKey('knowledge-$label'),
        controller: c,
        minLines: 1,
        maxLines: lines,
        enabled: !widget.busy,
        autocorrect: false,
        enableSuggestions: false,
        enableIMEPersonalizedLearning: false,
        decoration: InputDecoration(labelText: label),
        onChanged: (_) => setState(() {}),
      );
  Widget _dropdown(
    String label,
    List<String> choices,
    String current,
    ValueChanged<String> pick,
  ) => DropdownButtonFormField<String>(
    initialValue: current,
    decoration: InputDecoration(labelText: label),
    items: choices
        .map((v) => DropdownMenuItem(value: v, child: Text(v)))
        .toList(),
    onChanged: widget.busy
        ? null
        : (v) {
            if (v != null) setState(() => pick(v));
          },
  );
  Iterable<Widget> _details(Json row, List<String> keys) sync* {
    for (final key in keys) {
      final value = row[key];
      if (value != null || key == 'stale' && row.containsKey(key)) {
        final shown =
            ['created', 'reviewed', 'checkedAt', 'sourceAt'].contains(key) &&
                value is int &&
                value.abs() <= 8640000000000000
            ? DateTime.fromMillisecondsSinceEpoch(
                value,
                isUtc: true,
              ).toIso8601String()
            : value == null
            ? 'Unspecified'
            : value is List || value is Map
            ? jsonEncode(value)
            : value.toString();
        yield Align(
          alignment: Alignment.centerLeft,
          child: SelectableText('$key · $shown'),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!_current) return const SizedBox.shrink();
    final review = _page == _Page.review;
    return ExpansionTile(
      title: const Text('Team knowledge'),
      subtitle: widget.suggestionCount > 0
          ? Text(
              "${widget.suggestionCount} private suggestion${widget.suggestionCount == 1 ? '' : 's'}",
            )
          : null,
      onExpansionChanged: (open) {
        if (!open) setState(_clear);
      },
      children: [
        if (_message.isNotEmpty) Text(_message),
        if (_page == _Page.home) ...[
          _button(
            'Suggest a personal finding',
            () => _run(() => _list(_Page.suggestions)),
          ),
          _button(
            'Choose personal memory',
            () => _run(() => _list(_Page.suggestions, allMemories: true)),
          ),
          _button('Assigned reviews', () => _run(() => _list(_Page.inbox))),
          _field('Search published knowledge', _query),
          _button(
            'Search team knowledge',
            _query.text.trim().isEmpty
                ? null
                : () => _run(() => _list(_Page.results)),
          ),
        ],
        if ([
          _Page.suggestions,
          _Page.inbox,
          _Page.results,
        ].contains(_page)) ...[
          Text(
            _page == _Page.suggestions
                ? _allMemories
                      ? 'Choose personal memory'
                      : 'Private suggestions'
                : _page == _Page.inbox
                ? 'Review assignments'
                : 'Published search results',
          ),
          if (_rows.isEmpty) const Text('No entries found.'),
          for (final row in _rows)
            ListTile(
              title: Text(
                _page == _Page.suggestions ? row['content'] : row['title'],
              ),
              onTap: widget.busy ? null : () => _run(() => _select(row)),
            ),
        ],
        if (_page == _Page.draft) ...[
          const Text('Draft a team finding'),
          const Text('Private source'),
          SelectableText(_source!['content']),
          _dropdown('Kind', _kinds, _kind, (v) => _kind = v),
          _field('Title', _values['title']!),
          _field('Summary', _values['summary']!, lines: 4),
          _field(
            'Proposed recommendation',
            _values['recommendation']!,
            lines: 4,
          ),
          _field('Technologies (comma separated)', _values['technologies']!),
          _field('Verification profile', _values['profile']!),
          _field('Supersedes entry ID (optional)', _values['supersedes']!),
          _dropdown(
            'Confidence',
            _confidence,
            _certainty,
            (v) => _certainty = v,
          ),
          _button(
            'Preview for team',
            [
                  'title',
                  'summary',
                ].every((k) => _values[k]!.text.trim().isNotEmpty)
                ? () => _run(_preview)
                : null,
          ),
        ],
        if (_page == _Page.preview) ...[
          const Text('Confirm what the team will receive'),
          ..._details(_proposal!['entry'], [
            'kind',
            'title',
            'summary',
            'recommendation',
            'technologies',
            'profile',
            'confidence',
            'supersedes',
          ]),
          ..._details(_proposal!, [
            'audience',
            'author',
            'devices',
            'baseline',
            'source',
            'sourceAt',
            'evidenceKind',
            'id',
            'digest',
          ]),
          _button('Submit to independent review', () => _run(_confirm)),
          _button('Edit draft', () => setState(() => _page = _Page.draft)),
        ],
        if (review || _page == _Page.entry || _page == _Page.verified) ...[
          ..._details(_selected!, [
            ..._metadata,
            'id',
            'digest',
            if (review) 'recommendation',
          ]),
          if (review) ...[
            _button(
              'Approve publication',
              () => _run(() => _decide('approve')),
            ),
            _button('Reject proposal', () => _run(() => _decide('reject'))),
          ],
          if (_page == _Page.entry)
            _button('Verify applicability', () => _run(_verify)),
          if (_page == _Page.verified)
            ..._details(_verification!, [
              'verified',
              'stale',
              'checkedAt',
              'evidenceKind',
              'reason',
              if (_verification!['verified'] == true &&
                  _verification!['stale'] == false)
                'recommendation',
            ]),
        ],
        if (_page != _Page.home)
          _button('Back to team knowledge', () => setState(_clear)),
      ],
    );
  }

  @override
  void dispose() {
    _timer?.cancel();
    _query.dispose();
    for (final c in _values.values) {
      c.dispose();
    }
    super.dispose();
  }
}
