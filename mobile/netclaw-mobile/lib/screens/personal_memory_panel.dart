import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import '../cloud/owner_client.dart';

final _memoryId = RegExp(r'^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$');

class PersonalMemoryPanel extends StatefulWidget {
  final CloudOwnerClient client;
  final String subject;
  final bool busy;
  final Future<void> Function(Future<void> Function()) run;

  const PersonalMemoryPanel({
    super.key,
    required this.client,
    required this.subject,
    required this.busy,
    required this.run,
  });

  @override
  State<PersonalMemoryPanel> createState() => _PersonalMemoryState();
}

class _PersonalMemoryState extends State<PersonalMemoryPanel> {
  late final _owns = widget.client.workspaceSessionFence(widget.subject);
  final _query = TextEditingController(), _text = TextEditingController();
  List<Json> _rows = [];
  Json? _selected;
  Timer? _expiry;
  bool _editing = false, _erasing = false, _loaded = false;
  int _generation = 0;

  int get _now => widget.client.now().millisecondsSinceEpoch;
  bool get _current => mounted && _owns();
  void _clearSelection() {
    _selected = null;
    _editing = _erasing = false;
    _text.clear();
  }

  void _clear() {
    _generation++;
    _expiry?.cancel();
    _rows = [];
    _loaded = false;
    _clearSelection();
  }

  List<Json> _records(Json response) {
    final rows = response['memories'];
    if (rows is! List ||
        rows.any(
          (row) =>
              row is! Json ||
              ['id', 'revision', 'conversation'].any(
                (key) => row[key] is! String || !_memoryId.hasMatch(row[key]),
              ) ||
              row['content'] is! String ||
              (row['content'] as String).trim().isEmpty ||
              utf8.encode(row['content']).length > 2048 ||
              row['created'] is! int ||
              row['expires'] is! int ||
              row['expires'] <= row['created'],
        )) {
      throw const CloudOwnerError('invalid_response');
    }
    return rows
        .cast<Json>()
        .where((row) => row['expires'] > _now)
        .map(
          (row) => <String, dynamic>{
            for (final field in [
              'id',
              'revision',
              'conversation',
              'created',
              'expires',
              'content',
            ])
              field: row[field],
          },
        )
        .toList();
  }

  void _scheduleExpiry() {
    _expiry?.cancel();
    if (!_current) return;
    int next = widget.client.session!['expires_ms'];
    for (final row in _rows) {
      if (row['expires'] < next) next = row['expires'];
    }
    _expiry = Timer(Duration(milliseconds: next - _now), () {
      if (!mounted) return;
      setState(() {
        if (!_current) {
          _clear();
          _query.clear();
          return;
        }
        _rows.removeWhere((row) => row['expires'] <= _now);
        if (_selected != null && _selected!['expires'] <= _now) {
          _clearSelection();
        }
      });
      _scheduleExpiry();
    });
  }

  Future<void> _load() async {
    final query = _query.text.trim(), epoch = ++_generation;
    final data = await widget.client.workspace(
      widget.subject,
      query.isEmpty
          ? {'action': 'memory_list'}
          : {'action': 'memory_search', 'query': query},
    );
    if (!_current || epoch != _generation) return;
    final rows = _records(data);
    setState(() {
      _rows = rows;
      _loaded = true;
      if (!_rows.any(
        (row) =>
            row['id'] == _selected?['id'] &&
            row['revision'] == _selected?['revision'],
      )) {
        _clearSelection();
      }
    });
    _scheduleExpiry();
  }

  void _run(Future<void> Function() task) => widget.run(() async {
    if (!_current) return;
    try {
      await task();
    } catch (_) {
      if (mounted) setState(_clear);
      rethrow;
    }
  });

  Future<void> _change({required bool erase}) async {
    final selected = _selected, content = _text.text;
    if (selected == null || selected['expires'] <= _now) {
      throw const CloudOwnerError('workspace_refused');
    }
    setState(_clear);
    final reply = await widget.client.workspace(widget.subject, {
      'action': erase ? 'memory_erase' : 'memory_correct',
      'id': selected['id'],
      'revision': selected['revision'],
      if (!erase) 'content': content,
    });
    if (reply['id'] != selected['id']) {
      throw const CloudOwnerError('invalid_response');
    }
    if (_current) await _load();
  }

  Future<void> _export() async {
    final reply = await widget.client.workspace(widget.subject, {
      'action': 'memory_export',
    });
    if (!_current) return;
    if (reply['schemaVersion'] != 1) {
      throw const CloudOwnerError('invalid_response');
    }
    final memories = _records(reply);
    final directory = await Directory.systemTemp.createTemp(
      'netclaw-personal-memory-',
    );
    try {
      final file = File('${directory.path}/personal-memories.json');
      await file.writeAsString(
        jsonEncode({'schemaVersion': 1, 'memories': memories}),
        flush: true,
      );
      if (!mounted ||
          !_current ||
          memories.any((row) => row['expires'] <= _now)) {
        return;
      }
      final box = context.findRenderObject() as RenderBox;
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(file.path, mimeType: 'application/json')],
          sharePositionOrigin: box.localToGlobal(Offset.zero) & box.size,
        ),
      );
    } finally {
      await directory.delete(recursive: true);
    }
  }

  @override
  void dispose() {
    _expiry?.cancel();
    _query.dispose();
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (!_current) return const SizedBox.shrink();
    final selected = _selected, busy = widget.busy;
    return ExpansionTile(
      title: const Text('Personal memory'),
      onExpansionChanged: (open) {
        if (open) {
          _run(_load);
        } else {
          setState(() {
            _clear();
            _query.clear();
          });
        }
      },
      children: [
        TextField(
          controller: _query,
          enabled: !busy,
          autocorrect: false,
          enableSuggestions: false,
          enableIMEPersonalizedLearning: false,
          decoration: const InputDecoration(
            labelText: 'Search personal memories',
          ),
          onChanged: (_) => setState(() {}),
        ),
        TextButton(
          onPressed: busy || utf8.encode(_query.text).length > 1024
              ? null
              : () => _run(_load),
          child: Text(
            _query.text.trim().isEmpty ? 'Refresh memories' : 'Search memories',
          ),
        ),
        TextButton(
          onPressed: busy ? null : () => _run(_export),
          child: const Text('Export personal memories'),
        ),
        if (_loaded && _rows.isEmpty) const Text('No memories found.'),
        for (final row in _rows)
          ListTile(
            title: Text(
              row['content'],
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            subtitle: Text(
              'Captured ${DateTime.fromMillisecondsSinceEpoch(row['created']).toLocal()}',
            ),
            onTap: busy
                ? null
                : () => setState(() {
                    _clearSelection();
                    _selected = row;
                  }),
          ),
        if (selected != null) ...[
          SelectableText(selected['content']),
          Text('Source conversation ${selected['conversation']}'),
          Text(
            'Expires ${DateTime.fromMillisecondsSinceEpoch(selected['expires']).toLocal()}',
          ),
          if (!_editing && !_erasing) ...[
            TextButton(
              onPressed: busy
                  ? null
                  : () => setState(() {
                      _text.text = selected['content'];
                      _editing = true;
                    }),
              child: const Text('Correct memory'),
            ),
            TextButton(
              onPressed: busy ? null : () => setState(() => _erasing = true),
              child: const Text('Erase memory'),
            ),
          ],
          if (_editing) ...[
            TextField(
              controller: _text,
              enabled: !busy,
              minLines: 1,
              maxLines: 6,
              autocorrect: false,
              enableSuggestions: false,
              enableIMEPersonalizedLearning: false,
              decoration: const InputDecoration(labelText: 'Corrected memory'),
              onChanged: (_) => setState(() {}),
            ),
            FilledButton(
              onPressed:
                  busy ||
                      _text.text == selected['content'] ||
                      _text.text.trim().isEmpty ||
                      utf8.encode(_text.text).length > 2048
                  ? null
                  : () => _run(() => _change(erase: false)),
              child: const Text('Save correction'),
            ),
          ],
          if (_erasing)
            FilledButton(
              onPressed: busy ? null : () => _run(() => _change(erase: true)),
              child: const Text('Confirm erasure'),
            ),
          if (_erasing || _editing)
            TextButton(
              onPressed: busy
                  ? null
                  : () => setState(() {
                      _editing = _erasing = false;
                      _text.clear();
                    }),
              child: const Text('Cancel'),
            ),
        ],
      ],
    );
  }
}
