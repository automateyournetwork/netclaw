import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:share_plus/share_plus.dart';
import 'package:flutter/material.dart';
import '../cloud/owner_client.dart';
import 'personal_memory_panel.dart';
import 'team_knowledge_panel.dart';

const _kinds = ['conversation', 'message', 'file', 'canvas', 'job', 'terminal'];
final _id = RegExp(r'^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$');

class NamedWorkspacePanel extends StatefulWidget {
  final CloudOwnerClient client;
  final Future<void> Function(String parent) attach;
  final bool busy;
  final Future<void> Function(Future<void> Function()) run;
  const NamedWorkspacePanel({
    super.key,
    required this.client,
    required this.attach,
    required this.busy,
    required this.run,
  });
  @override
  State<NamedWorkspacePanel> createState() => _NamedWorkspaceState();
}

class _NamedWorkspaceState extends State<NamedWorkspacePanel> {
  final _title = TextEditingController(),
      _content = TextEditingController(),
      _command = TextEditingController(),
      _edit = TextEditingController();
  String? editingRevision;
  late final String subject = widget.client.principal!['subject'];
  List<String> pending = [];
  List<Json> rows = [];
  bool personalMemory = false, teamKnowledge = false;
  int suggestionCount = 0;
  Json? selected;
  String kind = 'conversation';
  String? parent;
  Timer? timer;
  late final Timer expiry;

  @override
  void initState() {
    super.initState();
    final expires = widget.client.session!['expires_ms'] as int;
    expiry = Timer(
      Duration(
        milliseconds: expires - widget.client.now().millisecondsSinceEpoch,
      ),
      _clearExpired,
    );
  }

  void _clearExpired() {
    if (!mounted || current) return;
    timer?.cancel();
    setState(() {
      rows = [];
      personalMemory = false;
      teamKnowledge = false;
      selected = null;
      pending = [];
      _title.clear();
      _content.clear();
      _command.clear();
      _edit.clear();
      editingRevision = null;
    });
  }

  bool get current =>
      mounted &&
      widget.client.workspaceAccess &&
      widget.client.principal?['subject'] == subject;
  void _work(Future<void> Function() fn) => widget.run(() async {
    try {
      await fn();
    } catch (_) {
      if (current) {
        final refs = await widget.client.workspaceReferences(subject);
        if (!current) return;
        setState(() {
          pending = refs;
          rows = [];
          personalMemory = false;
          teamKnowledge = false;
          selected = null;
        });
      }
      rethrow;
    }
  });
  Future<void> _refresh() async {
    final saved = await widget.client.workspaceReferences(subject);
    if (!current) return;
    final result = await widget.client.workspace(subject);
    final entries = result['items'];
    if (entries is! List ||
        entries.any(
          (v) =>
              v is! Json ||
              v['id'] is! String ||
              !_id.hasMatch(v['id']) ||
              v['kind'] is! String ||
              v['title'] is! String ||
              v['state'] is! String,
        )) {
      throw const CloudOwnerError('workspace_refused');
    }
    if (current) {
      setState(() {
        rows = entries.cast<Json>();
        final capability = result['personalMemory'];
        personalMemory = capability is Json && capability['schema'] == 1;
        final knowledge = result['teamKnowledge'];
        teamKnowledge = knowledge is Json && knowledge['schema'] == 1;
        final count = knowledge is Json ? knowledge['suggestionCount'] : null;
        suggestionCount = count is int && count > 0 ? count : 0;
        pending = saved;
        if (!rows.any((r) => r['id'] == parent)) parent = null;
      });
    }
  }

  Future<void> _read(String id) async {
    final item = (await widget.client.workspace(subject, {
      'action': 'read',
      'id': id,
    }))['item'];
    if (item is! Json || item['id'] != id || item['content'] is! String) {
      throw const CloudOwnerError('workspace_refused');
    }
    if (current) {
      setState(() {
        if (editingRevision != null &&
            (selected?['id'] != id || editingRevision != item['revision'])) {
          editingRevision = null;
          _edit.clear();
        }
        selected = item;
        if (item['kind'] == 'conversation') {
          parent = id;
        } else if (rows.any(
          (r) => r['kind'] == 'conversation' && r['id'] == item['parent'],
        )) {
          parent = item['parent'];
        }
      });
    }
  }

  Future<void> _submit(Json body) async {
    final id = await widget.client.submitWorkspace(subject, body);
    if (!current) return;
    _title.clear();
    _content.clear();
    await _refresh();
    if (current) await _read(id);
  }

  Future<void> _export(String id) async {
    final fresh = (await widget.client.workspace(subject, {
      'action': 'read',
      'id': id,
    }))['item'];
    if (!current ||
        fresh is! Json ||
        fresh['id'] != id ||
        fresh['kind'] != 'file' ||
        fresh['content'] is! String) {
      return;
    }
    final name = (fresh['title'] as String).replaceAll(
      RegExp(r'[^a-zA-Z0-9_.-]'),
      '_',
    );
    final bytes = fresh['encoding'] == 'base64'
        ? base64Decode(fresh['content'])
        : utf8.encode(fresh['content']);
    if (bytes.length > (fresh['encoding'] == 'base64' ? 24576 : 32768)) {
      throw const CloudOwnerError('workspace_refused');
    }
    final directory = await Directory.systemTemp.createTemp('netclaw-export-');
    try {
      final file = File('${directory.path}/attachment');
      await file.writeAsBytes(bytes, flush: true);
      if (!mounted || !current) return;
      final box = context.findRenderObject() as RenderBox;
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(file.path, mimeType: 'application/octet-stream')],
          fileNameOverrides: [
            name == '.' || name == '..' || name.isEmpty ? 'attachment' : name,
          ],
          sharePositionOrigin: box.localToGlobal(Offset.zero) & box.size,
        ),
      );
    } finally {
      await directory.delete(recursive: true);
    }
  }

  @override
  void dispose() {
    expiry.cancel();
    timer?.cancel();
    _title.dispose();
    _content.dispose();
    _command.dispose();
    _edit.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (!current) return const SizedBox.shrink();
    final busy = widget.busy;
    return ExpansionTile(
      title: const Text('Private workspace'),
      onExpansionChanged: (open) {
        timer?.cancel();
        if (open) {
          _work(_refresh);
          timer = Timer.periodic(const Duration(seconds: 15), (_) {
            if (!current) {
              _clearExpired();
            } else if (!widget.busy) {
              _work(_refresh);
            }
          });
        }
      },
      children: [
        TextButton(
          onPressed: busy ? null : () => _work(_refresh),
          child: const Text('Refresh workspace'),
        ),
        if (teamKnowledge)
          TeamKnowledgePanel(
            key: ValueKey('knowledge-$subject'),
            suggestionCount: suggestionCount,
            client: widget.client,
            subject: subject,
            busy: busy,
            run: widget.run,
          ),
        if (personalMemory)
          PersonalMemoryPanel(
            client: widget.client,
            subject: subject,
            busy: busy,
            run: widget.run,
          ),
        for (final nonce in pending) ...[
          Text('Request ${nonce.substring(0, 8)} awaits confirmation.'),
          TextButton(
            onPressed: busy
                ? null
                : () => _work(() async {
                    final id = await widget.client.checkWorkspace(
                      subject,
                      nonce,
                    );
                    if (current) {
                      await _refresh();
                      if (current) await _read(id);
                    }
                  }),
            child: const Text('Check previous request'),
          ),
          if (widget.client.hasWorkspaceDraft(subject, nonce))
            TextButton(
              onPressed: busy
                  ? null
                  : () => _work(() async {
                      final id = await widget.client.retryWorkspace(
                        subject,
                        nonce,
                      );
                      if (current) {
                        await _refresh();
                        if (current) await _read(id);
                      }
                    }),
              child: const Text('Retry original request'),
            ),
        ],
        for (final row in rows)
          ListTile(
            title: Text(row['title']),
            subtitle: Text("${row['kind']} · ${row['state']}"),
            enabled: !busy,
            onTap: () => _work(() => _read(row['id'])),
          ),
        if (selected != null) ...[
          Text(selected!['title']),
          SelectableText(
            selected!['encoding'] == 'base64'
                ? base64Decode(
                    selected!['content'],
                  ).map((b) => b.toRadixString(16).padLeft(2, '0')).join(' ')
                : selected!['content'],
          ),
          if (['file', 'canvas'].contains(selected!['kind']) &&
              selected!['encoding'] == null &&
              selected!['revision'] is String &&
              _id.hasMatch(selected!['revision'])) ...[
            if (editingRevision == null)
              TextButton(
                onPressed: busy
                    ? null
                    : () => setState(() {
                        editingRevision = selected!['revision'];
                        _edit.text = selected!['content'];
                      }),
                child: Text("Edit ${selected!['kind']}"),
              )
            else ...[
              TextField(
                controller: _edit,
                minLines: 2,
                maxLines: 6,
                autocorrect: false,
                enableSuggestions: false,
                enableIMEPersonalizedLearning: false,
                decoration: const InputDecoration(labelText: 'Revised content'),
                onChanged: (_) => setState(() {}),
              ),
              FilledButton(
                onPressed:
                    busy ||
                        pending.length >= 16 ||
                        _edit.text == selected!['content'] ||
                        utf8.encode(_edit.text).length > 32768
                    ? null
                    : () => _work(
                        () => _submit({
                          'action': 'revise',
                          'id': selected!['id'],
                          'revision': editingRevision,
                          'content': _edit.text,
                        }),
                      ),
                child: const Text('Save changes'),
              ),
              TextButton(
                onPressed: busy
                    ? null
                    : () => setState(() {
                        editingRevision = null;
                        _edit.clear();
                      }),
                child: const Text('Discard edit'),
              ),
            ],
          ],
          if ([
            'running',
            'unknown',
            'cancel_requested',
            'admitted',
          ].contains(selected!['state']))
            TextButton(
              onPressed: busy
                  ? null
                  : () => _work(() async {
                      await _read(selected!['id']);
                      if (current) await _refresh();
                    }),
              child: const Text('Check request status'),
            ),
          for (final related in rows.where(
            (r) => r['parent'] == selected!['id'],
          ))
            TextButton(
              onPressed: busy ? null : () => _work(() => _read(related['id'])),
              child: Text("Open ${related['kind']} · ${related['title']}"),
            ),
          if (selected!['kind'] == 'file')
            TextButton(
              onPressed: busy
                  ? null
                  : () => _work(() => _export(selected!['id'])),
              child: const Text('Save or share file'),
            ),
          if (selected!['kind'] == 'terminal') ...[
            TextField(
              controller: _command,
              enabled: !busy,
              maxLength: 2048,
              decoration: const InputDecoration(
                labelText: 'Read-only terminal command',
              ),
              onChanged: (_) => setState(() {}),
            ),
            FilledButton(
              onPressed:
                  busy ||
                      pending.length >= 16 ||
                      _command.text.trim().isEmpty ||
                      utf8.encode(_command.text).length > 2048
                  ? null
                  : () => _work(() async {
                      final command = _command.text;
                      _command.clear();
                      await _submit({
                        'action': 'input',
                        'id': selected!['id'],
                        'content': command,
                      });
                    }),
              child: const Text('Send command'),
            ),
          ],
          if (selected!['kind'] == 'job' &&
              ['admitted', 'running'].contains(selected!['state']))
            TextButton(
              onPressed: busy || pending.length >= 16
                  ? null
                  : () => _work(
                      () =>
                          _submit({'action': 'cancel', 'id': selected!['id']}),
                    ),
              child: const Text('Request cancellation'),
            ),
        ],
        DropdownButtonFormField<String>(
          initialValue: kind,
          decoration: const InputDecoration(labelText: 'Item type'),
          items: _kinds
              .map((k) => DropdownMenuItem(value: k, child: Text(k)))
              .toList(),
          onChanged: busy ? null : (k) => setState(() => kind = k!),
        ),
        if (kind != 'conversation')
          DropdownButtonFormField<String>(
            key: ValueKey(parent),
            initialValue: parent,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Conversation'),
            items: rows
                .where((r) => r['kind'] == 'conversation')
                .map(
                  (r) => DropdownMenuItem<String>(
                    value: r['id'],
                    child: Text(r['title']),
                  ),
                )
                .toList(),
            onChanged: busy ? null : (v) => setState(() => parent = v),
          ),
        if (kind == 'file')
          FilledButton(
            onPressed: busy || parent == null || pending.length >= 16
                ? null
                : () => _work(() async {
                    await widget.attach(parent!);
                    if (current) await _refresh();
                  }),
            child: const Text('Choose file to upload'),
          ),
        TextField(
          controller: _title,
          enabled: !busy,
          maxLength: 160,
          decoration: const InputDecoration(labelText: 'Workspace title'),
          onChanged: (_) => setState(() {}),
        ),
        TextField(
          controller: _content,
          enabled: !busy,
          minLines: 2,
          maxLines: 5,
          autocorrect: false,
          enableSuggestions: false,
          enableIMEPersonalizedLearning: false,
          decoration: const InputDecoration(labelText: 'Item content'),
          onChanged: (_) => setState(() {}),
        ),
        FilledButton(
          onPressed:
              busy ||
                  pending.length >= 16 ||
                  _title.text.trim().isEmpty ||
                  kind != 'conversation' && parent == null ||
                  utf8.encode(_content.text).length >
                      (['message', 'job', 'terminal'].contains(kind)
                          ? 16384
                          : 32768)
              ? null
              : () => _work(
                  () => _submit({
                    'action': 'create',
                    'kind': kind,
                    'parent': kind == 'conversation' ? null : parent,
                    'title': _title.text.trim(),
                    'content': _content.text,
                  }),
                ),
          child: Text('Create $kind'),
        ),
      ],
    );
  }
}
