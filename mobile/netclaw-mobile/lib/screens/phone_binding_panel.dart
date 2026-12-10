import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../cloud/owner_client.dart';

/// Spec 209 FR-003 / CLI-04: the phones bound to the signed-in named account.
///
/// "Bind a phone" issues a single-use code (60 s) that the phone presents
/// over its own device-key channel ("Bind this phone" on that phone). Each
/// bound phone can be removed here; that ends its authority at once.
class PhoneBindingPanel extends StatefulWidget {
  const PhoneBindingPanel({
    super.key,
    required this.client,
    required this.busy,
    required this.run,
  });
  final CloudOwnerClient client;
  final bool busy;
  final Future<void> Function(Future<void> Function()) run;

  @override
  State<PhoneBindingPanel> createState() => _PhoneBindingPanelState();
}

class _PhoneBindingPanelState extends State<PhoneBindingPanel> {
  List<Json>? _devices;
  ({String ticket, DateTime expires})? _code;

  Future<void> _load() async {
    final devices = await widget.client.boundDevices();
    if (mounted) setState(() => _devices = devices);
  }

  Future<void> _issue() async {
    final code = await widget.client.deviceBindTicket();
    if (mounted) setState(() => _code = code);
  }

  Future<void> _remove(String memberId) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Remove this phone?'),
        content: Text('$memberId stops acting as your account immediately.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Remove')),
        ],
      ),
    );
    if (ok != true) return;
    await widget.client.revokeDevice(memberId);
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final code = _code;
    return ExpansionTile(
      key: const ValueKey('phone-binding'),
      title: const Text('Phones on this account'),
      onExpansionChanged: (open) {
        if (open && !widget.busy) widget.run(_load);
      },
      children: [
        for (final d in _devices ?? const <Json>[])
          ListTile(
            title: Text(d['member_id'] as String),
            subtitle: Text(
              'Bound ${DateTime.fromMillisecondsSinceEpoch(d['bound_ms'] as int).toLocal()}',
            ),
            trailing: TextButton(
              onPressed: widget.busy ? null : () => widget.run(() => _remove(d['member_id'] as String)),
              child: const Text('Remove'),
            ),
          ),
        if (_devices != null && _devices!.isEmpty)
          const ListTile(title: Text('No phones are bound to this account.')),
        OutlinedButton(
          onPressed: widget.busy ? null : () => widget.run(_issue),
          child: const Text('Bind a phone'),
        ),
        if (code != null)
          ListTile(
            key: const ValueKey('phone-binding-code'),
            title: SelectableText(code.ticket),
            subtitle: Text(
              'Enter this code under "Bind this phone" on the phone before ${TimeOfDay.fromDateTime(code.expires).format(context)}. It works once.',
            ),
            trailing: IconButton(
              icon: const Icon(Icons.copy),
              tooltip: 'Copy code',
              onPressed: () => Clipboard.setData(ClipboardData(text: code.ticket)),
            ),
          ),
      ],
    );
  }
}
