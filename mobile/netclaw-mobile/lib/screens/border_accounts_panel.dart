import 'package:flutter/material.dart';

import '../cloud/owner_client.dart';

const _labels = {
  'link': 'Link external identity',
  'unlink': 'Unlink external identity',
  'add': 'Add account',
  'update': 'Edit account',
  'enable': 'Enable account',
  'disable': 'Disable account',
  'revoke': 'Revoke sessions',
  'reset-password': 'Reset password',
  'change-password': 'Change my password',
};

class BorderAccountsPanel extends StatefulWidget {
  const BorderAccountsPanel({
    super.key,
    required this.client,
    required this.busy,
    required this.run,
  });
  final CloudOwnerClient client;
  final bool busy;
  final Future<void> Function(Future<void> Function()) run;

  @override
  State<BorderAccountsPanel> createState() => _BorderAccountsPanelState();
}

class _BorderAccountsPanelState extends State<BorderAccountsPanel> {
  List<Json>? _accounts;

  Future<void> _load(String subject) async {
    final accounts = await widget.client.listAccounts(subject);
    if (mounted && widget.client.principal?['subject'] == subject) {
      setState(() => _accounts = accounts);
    }
  }

  Future<void> _edit(String action, [Json? row]) async {
    final client = widget.client,
        subject = client.principal?['subject'] as String?;
    if (widget.busy || subject == null || !client.accountAccess) return;
    final change = await showDialog<Json>(
      context: context,
      barrierDismissible: false,
      builder: (context) => _AccountDialog(
        action: action,
        row: row,
        subject: subject,
        origin: client.profile.origin,
      ),
    );
    if (!mounted || change == null || client.principal?['subject'] != subject) {
      return;
    }
    await widget.run(() async {
      await client.changeAccount(
        subject,
        change,
        targetSubject: row?['subject'],
      );
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Border account updated.')));
      if (client.administrator) await _load(subject);
    });
  }

  @override
  Widget build(BuildContext context) {
    final client = widget.client;
    if (!client.accountAccess) return const SizedBox.shrink();
    if (!client.administrator) {
      return OutlinedButton(
        onPressed: widget.busy ? null : () => _edit('change-password'),
        child: Text(_labels['change-password']!),
      );
    }
    return ExpansionTile(
      title: const Text('Manage Border accounts'),
      onExpansionChanged: (expanded) {
        if (expanded && !widget.busy) {
          widget.run(() => _load(client.principal!['subject']));
        }
      },
      children: [
        Wrap(
          spacing: 8,
          children: [
            OutlinedButton(
              onPressed: widget.busy ? null : () => _edit('add'),
              child: Text(_labels['add']!),
            ),
            TextButton(
              onPressed: widget.busy ? null : () => _edit('change-password'),
              child: Text(_labels['change-password']!),
            ),
            IconButton(
              tooltip: 'Refresh accounts',
              onPressed: widget.busy
                  ? null
                  : () => widget.run(() => _load(client.principal!['subject'])),
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        for (final account in _accounts ?? <Json>[])
          ListTile(
            title: Text(account['name']),
            subtitle: Text(
              "${account['display_name']} · ${account['admin'] ? 'Administrator' : 'Operator'} · ${account['disabled'] ? 'Disabled' : 'Enabled'}",
            ),
            trailing: PopupMenuButton<String>(
              tooltip: 'Manage ${account['name']}',
              enabled: !widget.busy,
              onSelected: (action) => _edit(action, account),
              itemBuilder: (context) => [
                for (final action in [
                  if (client.ssoAvailable) ...['link', 'unlink'],
                  'update',
                  account['disabled'] ? 'enable' : 'disable',
                  'revoke',
                  if (!account['admin'] &&
                      account['subject'] != client.principal?['subject'])
                    'reset-password',
                ])
                  PopupMenuItem(value: action, child: Text(_labels[action]!)),
              ],
            ),
          ),
      ],
    );
  }
}

class _AccountDialog extends StatefulWidget {
  const _AccountDialog({
    required this.action,
    required this.row,
    required this.subject,
    required this.origin,
  });
  final String action, subject, origin;
  final Json? row;
  @override
  State<_AccountDialog> createState() => _AccountDialogState();
}

class _AccountDialogState extends State<_AccountDialog>
    with WidgetsBindingObserver {
  final _form = GlobalKey<FormState>(),
      _issuer = TextEditingController(),
      _external = TextEditingController(),
      _name = TextEditingController(),
      _display = TextEditingController(),
      _current = TextEditingController(),
      _password = TextEditingController();
  bool _admin = false;
  bool get _needsCurrent =>
      widget.action == 'change-password' ||
      widget.action == 'update' &&
          widget.row?['subject'] == widget.subject &&
          widget.row?['admin'] == true &&
          !_admin;
  bool get _needsNew =>
      ['add', 'reset-password', 'change-password'].contains(widget.action);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _name.text = widget.row?['name'] ?? '';
    _display.text = widget.row?['display_name'] ?? '';
    _admin = widget.row?['admin'] == true;
  }

  void _clear() {
    _current.clear();
    _password.clear();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if ([
      AppLifecycleState.inactive,
      AppLifecycleState.hidden,
      AppLifecycleState.paused,
    ].contains(state)) {
      _clear();
      if (mounted && ModalRoute.of(context)?.isCurrent == true) {
        Navigator.of(context).pop();
      }
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    for (final c in [
      _name,
      _display,
      _current,
      _password,
      _issuer,
      _external,
    ]) {
      c.clear();
      c.dispose();
    }
    super.dispose();
  }

  Widget _credential(
    String label,
    TextEditingController controller, {
    bool current = false,
  }) => TextFormField(
    controller: controller,
    obscureText: true,
    autocorrect: false,
    enableSuggestions: false,
    enableIMEPersonalizedLearning: false,
    decoration: InputDecoration(labelText: label),
    validator: (v) {
      final count = v?.runes.length ?? 0;
      return count < (current ? 1 : 15) || count > 256
          ? current
                ? 'Enter your current password.'
                : 'Use 15–256 characters.'
          : null;
    },
  );
  void _submit() {
    if (!_form.currentState!.validate()) return;
    final action = widget.action;
    final result = <String, dynamic>{
      'action': action,
      if (action != 'change-password') 'name': _name.text,
      if (['link', 'unlink'].contains(action)) ...{
        'issuer': _issuer.text,
        'subject': _external.text,
      },
      if (['add', 'update'].contains(action)) ...{
        'display': _display.text,
        'admin': _admin,
      },
      if (_needsCurrent) 'current_password': _current.text,
      if (_needsNew) 'password': _password.text,
    };
    _clear();
    Navigator.of(context).pop(result);
  }

  @override
  Widget build(BuildContext context) {
    final action = widget.action;
    return AlertDialog(
      title: Text(_labels[action]!),
      content: SingleChildScrollView(
        child: Form(
          key: _form,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(widget.origin),
              if (widget.row != null) Text('Account: ${widget.row!['name']}'),
              if (action == 'add')
                TextFormField(
                  controller: _name,
                  decoration: const InputDecoration(labelText: 'Username'),
                  autocorrect: false,
                  validator: (v) =>
                      RegExp(r'^[a-z][a-z0-9._-]{0,63}$').hasMatch(v ?? '')
                      ? null
                      : 'Enter a lowercase account name (up to 64 characters).',
                ),
              if (['add', 'update'].contains(action)) ...[
                TextFormField(
                  controller: _display,
                  decoration: const InputDecoration(labelText: 'Display name'),
                  validator: (v) =>
                      v != null && v.trim().isNotEmpty && v.runes.length <= 200
                      ? null
                      : 'Enter a display name (up to 200 characters).',
                ),
                SwitchListTile(
                  title: const Text('Administrator'),
                  value: _admin,
                  onChanged:
                      widget.row?['admin'] == true &&
                          widget.row?['subject'] != widget.subject
                      ? null
                      : (value) => setState(() {
                          _admin = value;
                          _current.clear();
                        }),
                ),
              ],
              if (['link', 'unlink'].contains(action)) ...[
                TextFormField(
                  controller: _issuer,
                  decoration: const InputDecoration(
                    labelText: 'External issuer',
                  ),
                  validator: (v) =>
                      v == null || v.isEmpty ? 'Enter the issuer.' : null,
                ),
                TextFormField(
                  controller: _external,
                  decoration: const InputDecoration(
                    labelText: 'Immutable external subject',
                  ),
                  validator: (v) => v == null || v.isEmpty
                      ? 'Enter the external subject.'
                      : null,
                ),
              ],
              if (action == 'reset-password')
                const Text(
                  'Only accounts that have never held administrator access are eligible.',
                ),
              if ([
                'update',
                'disable',
                'revoke',
                'reset-password',
                'change-password',
              ].contains(action))
                const Text(
                  'Existing sessions for this account will be revoked.',
                ),
              if (_needsCurrent)
                _credential('Current password', _current, current: true),
              if (_needsNew) _credential('New password', _password),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        FilledButton(onPressed: _submit, child: Text(_labels[action]!)),
      ],
    );
  }
}
