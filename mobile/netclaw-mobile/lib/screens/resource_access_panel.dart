import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:local_auth/local_auth.dart';

import '../cloud/owner_client.dart';
import '../cloud/resource_review.dart';

class ResourceAccessPanel extends StatefulWidget {
  const ResourceAccessPanel({
    super.key,
    required this.client,
    required this.busy,
    required this.run,
    this.authenticate,
    this.onConfirming,
  });
  final CloudOwnerClient client;
  final bool busy;
  final Future<void> Function(Future<void> Function()) run;
  final Future<bool> Function(String reason)? authenticate;
  final ValueChanged<bool>? onConfirming;

  @override
  State<ResourceAccessPanel> createState() => _ResourceAccessState();
}

class _ResourceAccessState extends State<ResourceAccessPanel> {
  final _id = TextEditingController(),
      _plan = TextEditingController(),
      _peer = TextEditingController(),
      _device = TextEditingController(),
      _query = TextEditingController(),
      _collection = TextEditingController(),
      _member = TextEditingController(),
      _cidr = TextEditingController();
  List<String> _actions = [];
  List<Json>? _inbox;
  Json? _review, _result;
  String? _nonce, _preparedId, _deviceNonce;
  String _deviceTool = "netbox-device-summary";
  Json? _preparation;
  late final String _subject = widget.client.principal!['subject'];
  String get _key => widget.client.resourceKey(_subject);

  @override
  void dispose() {
    _id.dispose();
    _plan.dispose();
    _peer.dispose();
    _device.dispose();
    _query.dispose();
    _collection.dispose();
    _member.dispose();
    _cidr.dispose();
    super.dispose();
  }

  Future<Json> _call(Json command) async {
    if (!mounted) throw const CloudOwnerError('session_required');
    final result = await widget.client.resourceCall(_subject, command);
    if (!mounted) throw const CloudOwnerError('session_required');
    return result;
  }

  Future<void> _run(Future<void> Function() fn) => widget.run(() async {
    try {
      await fn();
    } catch (_) {
      if (mounted) {
        setState(() {
          _review = null;
          _result = null;
          _inbox = null;
        });
      }
      rethrow;
    }
  });

  Future<void> _load() async {
    final actions = resourceActions(await _call({'action': 'capabilities'}));
    final nonce = await widget.client.store.read('$_key.diagnostic');
    final last = await widget.client.store.read('$_key.review');
    final deviceNonce = await widget.client.store.read('$_key.device');
    final prep = await widget.client.store.read('$_key.preparation');
    if (mounted) {
      setState(() {
        _actions = actions;
        _nonce = nonce;
        _deviceNonce = deviceNonce;
        _preparedId = null;
        _preparation = prep == null ? null : jsonDecode(prep) as Json;
        _id.text = last ?? '';
        _inbox = null;
        _review = null;
        _result = null;
      });
    }
  }

  Future<void> _open(String id) async {
    final row = reviewDetails(
      await _call({'action': 'review', 'review_id': id}),
      id,
    );
    await widget.client.store.write('$_key.review', id);
    if (mounted) {
      setState(() {
        _review = row;
        _result = null;
        _id.text = id;
      });
    }
  }

  Future<bool> _authenticate(String reason) async {
    widget.onConfirming?.call(true);
    try {
      return await (widget.authenticate != null
          ? widget.authenticate!(reason)
          : LocalAuthentication().authenticate(
              localizedReason: reason,
              biometricOnly: true,
            ));
    } finally {
      widget.onConfirming?.call(false);
    }
  }

  Future<void> _execute(Json approved) async {
    final id = approved['review_id'] as String;
    final key = '$_key.executed.$id';
    if (await widget.client.store.read(key) != null) {
      throw const CloudOwnerError('execution_already_submitted');
    }
    final response = await confirmNamedExecution(
      subject: _subject,
      reviewed: approved,
      call: _call,
      now: widget.client.now,
      authenticate: () => _authenticate(
        'Execute approved revision ${approved['revision']} of $id',
      ),
      markSent: (id) async {
        if (await widget.client.store.read(key) != null) {
          throw const CloudOwnerError('execution_already_submitted');
        }
        await widget.client.store.write('$_key.review', id);
        await widget.client.store.write(key, '1');
      },
    );
    if (response != null && mounted) setState(() => _result = response);
  }

  Future<void> _decide(String decision) async {
    final reviewed = _review!;
    final answer = await confirmNamedDecision(
      subject: _subject,
      reviewed: reviewed,
      decision: decision,
      call: _call,
      now: widget.client.now,
      authenticate: () => _authenticate(
        '${decision == 'approve' ? 'Approve' : 'Reject'} revision ${reviewed['revision']} of ${reviewed['review_id']}',
      ),
      markSent: (id, revision) async {
        final key = '$_key.decision.$id.$revision';
        if (await widget.client.store.read(key) != null) {
          throw const CloudOwnerError('decision_already_sent');
        }
        await widget.client.store.write(key, '1');
      },
    );
    if (answer != null && mounted) {
      setState(() {
        _review = null;
        _inbox = null;
        _result = answer;
      });
    }
  }

  Widget _button(String text, Future<void> Function() work) => OutlinedButton(
    onPressed: widget.busy ? null : () => _run(work),
    child: Text(text),
  );
  Widget _json(Object? value) =>
      SelectableText(const JsonEncoder.withIndent('  ').convert(value));
  @override
  Widget build(BuildContext context) {
    final review = _review;
    return ExpansionTile(
      title: const Text('Resource access'),
      onExpansionChanged: (expanded) {
        if (expanded && !widget.busy) _run(_load);
      },
      children: [
        _button('Refresh permissions', _load),
        if (_actions.contains('inbox'))
          _button('Assigned reviews', () async {
            final rows = (await _call({'action': 'inbox'}))['reviews'];
            if (rows is! List ||
                rows.length > 256 ||
                rows.any(
                  (r) =>
                      r is! Json ||
                      r['review_id'] is! String ||
                      r['revision'] is! int,
                )) {
              throw const CloudOwnerError('invalid_response');
            }
            setState(() {
              _inbox = rows.cast<Json>();
              _review = null;
              _result = null;
            });
          }),
        if (_inbox?.isEmpty == true) const Text('No pending reviews'),
        if (_actions.contains('review'))
          for (final item in _inbox ?? <Json>[])
            _button(
              "${item['review_id']} · revision ${item['revision']}",
              () => _open(item['review_id']),
            ),
        if (review != null) ...[
          _json(review),
          if (review['requester'] != _subject &&
              _actions.contains('decide') &&
              review['state'] == 'pending' &&
              review['expires_ms'] > widget.client.now().millisecondsSinceEpoch)
            for (final choice in ['Approve', 'Reject'])
              _button(
                '$choice revision ${review['revision']}',
                () => _decide(choice.toLowerCase()),
              ),
        ],
        if (_actions.contains('status') ||
            _actions.contains('execute_status')) ...[
          TextField(
            controller: _id,
            decoration: const InputDecoration(labelText: 'Original review ID'),
          ),
          if (_actions.contains('status'))
            _button('Check original status', () async {
              final id = _id.text;
              final state = await _call({'action': 'status', 'review_id': id});
              setState(() {
                _review = null;
                _result = reviewDetails(state, id);
              });
            }),
          if (_actions.contains('execute_status'))
            _button('Check original execution', () async {
              final id = _id.text;
              if (id.isEmpty) return;
              final value = executionStatus(
                await _call({'action': 'execute_status', 'review_id': id}),
                id,
              );
              setState(() => _result = value);
            }),
        ],
        if (_actions.contains('prepare') && _preparation == null) ...[
          TextField(
            controller: _plan,
            decoration: const InputDecoration(labelText: 'Managed plan ID'),
          ),
          _button('Prepare change review', () async {
            if (_plan.text.isEmpty) return;
            final ref = {
              'plan_id': _plan.text,
              'client_nonce': widget.client.newDiagnosticReference(),
            };
            await widget.client.store.write(
              '$_key.preparation',
              jsonEncode(ref),
            );
            if (!mounted) return;
            setState(() {
              _preparation = ref;
              _preparedId = null;
            });
            final value = await _call({'action': 'prepare', ...ref});
            await widget.client.store.write('$_key.review', value['review_id']);
            if (mounted) {
              setState(() {
                _preparedId = value['review_id'];
                _id.text = value['review_id'];
                _result = reviewDetails(value, value['review_id']);
              });
            }
          }),
        ],
        if (_preparation != null && _actions.contains('prepare_status'))
          _button('Recover original preparation', () async {
            final value = await _call({
              'action': 'prepare_status',
              ..._preparation!,
            });
            setState(() {
              _preparedId = value['review_id'];
              _id.text = value['review_id'];
              _result = reviewDetails(value, value['review_id']);
            });
          }),
        if (_preparedId != null &&
            _result?['review_id'] == _preparedId &&
            _preparation != null &&
            _actions.contains('prepare'))
          _button('Prepare another managed plan', () async {
            await widget.client.store.write('$_key.preparation', null);
            if (mounted) {
              setState(() {
                _preparation = null;
                _plan.clear();
              });
            }
          }),
        if (_actions.contains('knowledge_search')) ...[
          TextField(
            controller: _collection,
            decoration: const InputDecoration(
              labelText: 'Knowledge collection ID',
            ),
          ),
          TextField(
            controller: _query,
            maxLength: 160,
            decoration: const InputDecoration(labelText: 'Search terms'),
          ),
          _button('Search knowledge', () async {
            final collection = _collection.text, query = _query.text;
            if (collection.isEmpty || query.trim().isEmpty) return;
            final page = await _call({
              'action': 'knowledge_search',
              'collection': collection,
              'query': query,
              'limit': 10,
            });
            final rows = page['documents'];
            if (page['collection'] != collection ||
                rows is! List ||
                rows.length > 10 ||
                rows.any(
                  (r) =>
                      r is! Json ||
                      !(r['id'] is String || r['id'] is int) ||
                      r['title'] is! String ||
                      r['doc_type'] is! String ||
                      (r['page_count'] != null &&
                          (r['page_count'] is! int ||
                              r['page_count'] < 0 ||
                              r['page_count'] > 1000000)),
                )) {
              throw const CloudOwnerError('invalid_response');
            }
            setState(
              () => _result = {
                'documents': [
                  for (final r in rows)
                    {
                      for (final k in ['id', 'title', 'doc_type', 'page_count'])
                        k: r[k],
                    },
                ],
              },
            );
          }),
        ],
        if (_actions.contains('audit'))
          _button('Audit last hour', () async {
            final end = widget.client.now().millisecondsSinceEpoch;
            final page = await _call({
              'action': 'audit',
              'from_ms': end - 3600000,
              'to_ms': end,
              'limit': 25,
            });
            setState(() {
              _result = {'events': page['events']};
            });
          }),
        if (_actions.contains('peer_check') ||
            _nonce == null && _actions.contains('diagnose') ||
            _deviceNonce == null && _actions.contains('device_diagnose'))
          TextField(
            controller: _member,
            decoration: const InputDecoration(labelText: 'Executing member ID'),
          ),
        if (_deviceNonce == null && _actions.contains('device_diagnose')) ...[
          TextField(
            controller: _device,
            decoration: const InputDecoration(labelText: 'Qualified device ID'),
          ),
          DropdownButton<String>(
            value: _deviceTool,
            items: const [
              DropdownMenuItem(
                value: 'netbox-device-summary',
                child: Text('NetBox device summary'),
              ),
              DropdownMenuItem(
                value: 'pyats_run_show_command',
                child: Text('Show version'),
              ),
            ],
            onChanged: widget.busy
                ? null
                : (value) {
                    if (value != null) setState(() => _deviceTool = value);
                  },
          ),
          _button('Run device diagnostic', () async {
            final member = _member.text,
                device = _device.text,
                tool = _deviceTool;
            if (member.isEmpty || device.isEmpty) return;
            final nonce = widget.client.newDiagnosticReference();
            await widget.client.store.write('$_key.device', nonce);
            if (!mounted) return;
            setState(() => _deviceNonce = nonce);
            final result = await _call({
              'action': 'device_diagnose',
              'client_nonce': nonce,
              'member_id': member,
              'device': device,
              'tool': tool,
            });
            setState(
              () => _result = {...result, 'diagnostic_reference': nonce},
            );
          }),
        ],
        if (_deviceNonce != null && _actions.contains('device_status'))
          _button('Check original device diagnostic', () async {
            final result = await _call({
              'action': 'device_status',
              'client_nonce': _deviceNonce,
            });
            setState(
              () => _result = {...result, 'diagnostic_reference': _deviceNonce},
            );
          }),
        if (_deviceNonce != null &&
            _actions.contains('device_diagnose') &&
            _result?['diagnostic_reference'] == _deviceNonce &&
            ['succeeded', 'refused'].contains(_result?['state']))
          _button('Start another device diagnostic', () async {
            await widget.client.store.write('$_key.device', null);
            if (mounted) {
              setState(() {
                _deviceNonce = null;
                _result = null;
              });
            }
          }),
        if (_actions.contains('peer_check') ||
            _nonce == null && _actions.contains('diagnose')) ...[
          TextField(
            controller: _cidr,
            decoration: const InputDecoration(labelText: 'Subnet (CIDR)'),
          ),
          if (_actions.contains('peer_check')) ...[
            TextField(
              controller: _peer,
              decoration: const InputDecoration(labelText: 'Peer cluster ID'),
            ),
            _button('Check peer permission', () async {
              final peer = _peer.text, member = _member.text;
              if (peer.isEmpty || member.isEmpty || _cidr.text.isEmpty) return;
              final r = await _call({
                'action': 'peer_check',
                'peer_cluster_id': peer,
                'member_id': member,
                'tool': 'subnet_calculator',
                'arguments': {'cidr': _cidr.text},
              });
              if (r['phase'] != 'preflight' ||
                  r['eligible'] != true ||
                  r['peer_cluster_id'] != peer ||
                  r['member_id'] != member ||
                  r['tool'] != 'subnet_calculator' ||
                  r['expires_ms'] is! int ||
                  !['assertion_sha256', 'member_sha256', 'tool_sha256'].every(
                    (k) =>
                        r[k] is String &&
                        RegExp(r'^[a-f0-9]{64}$').hasMatch(r[k]),
                  )) {
                throw const CloudOwnerError('invalid_response');
              }
              setState(
                () => _result = {
                  'summary': 'Permission check passed. No tool was started.',
                  'peer': peer,
                  'member': member,
                  'tool': r['tool'],
                  'expires_ms': r['expires_ms'],
                  'assertion_sha256': r['assertion_sha256'],
                },
              );
            }),
          ],
          if (_nonce == null && _actions.contains('diagnose'))
            _button('Diagnose subnet', () async {
              if (_member.text.isEmpty || _cidr.text.isEmpty) return;
              final id = widget.client.newDiagnosticReference();
              await widget.client.store.write('$_key.diagnostic', id);
              if (!mounted) return;
              setState(() => _nonce = id);
              final state = await _call({
                'action': 'diagnose',
                'client_nonce': id,
                'member_id': _member.text,
                'tool': 'subnet_calculator',
                'arguments': {'cidr': _cidr.text},
              });
              setState(() => _result = state);
            }),
        ],
        if (_nonce != null && _actions.contains('diagnose_status')) ...[
          SelectableText('Diagnostic reference $_nonce'),
          _button('Check diagnostic status', () async {
            final state = await _call({
              'action': 'diagnose_status',
              'client_nonce': _nonce,
            });
            setState(() => _result = state);
          }),
        ],
        if (_nonce != null &&
            _result?['client_nonce'] == _nonce &&
            ['succeeded', 'refused'].contains(_result?['state']) &&
            _actions.contains('diagnose'))
          _button('Start another diagnostic', () async {
            await widget.client.store.write('$_key.diagnostic', null);
            if (mounted) {
              setState(() {
                _nonce = null;
                _result = null;
              });
            }
          }),
        if (_result != null) _json(_result),
        if (_actions.contains('execute') &&
            _result?['state'] == 'approved' &&
            _result?['action'] == 'execute' &&
            _result?['requester'] == _subject)
          _button(
            'Execute approved revision ${_result!['revision']}',
            () => _execute(_result!),
          ),
      ],
    );
  }
}
