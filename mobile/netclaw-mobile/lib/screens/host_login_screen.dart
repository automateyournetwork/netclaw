import 'package:flutter/material.dart';

import '../ncfed/edge_identity.dart';
import '../ncfed/enrollment_flow.dart';
import '../ncfed/enrollment_qr_payload.dart';
import '../ncfed/enrollment_store.dart';

/// Scan or paste -> [attemptEnrollmentFromQr]; when the code belongs to an Edge Border that admits a phone only after a
/// sign-in with the HOST PARENT DEVICE (the switch), show [HostLoginScreen] and retry with the typed login. Every
/// enrollment screen calls this instead of [attemptEnrollmentFromQr] directly, so a code without `host_login` behaves
/// exactly as before.
Future<EnrollmentOutcome> enrollWithPrompt(
  BuildContext context,
  String raw, {
  required String memberId,
  required EdgeIdentity identity,
  String? displayName,
  EnrollmentStore? store,
}) async {
  final first = await attemptEnrollmentFromQr(
    raw,
    memberId: memberId,
    identity: identity,
    displayName: displayName,
    store: store,
  );
  if (first is! EnrollmentNeedsHostLogin || !context.mounted) return first;
  final result = await Navigator.of(context).push<EnrollmentOutcome>(
    MaterialPageRoute(
      builder: (_) => HostLoginScreen(
        payload: first.payload,
        submit: (credentials) => attemptEnrollmentFromQr(
          raw,
          memberId: memberId,
          identity: identity,
          displayName: displayName,
          store: store,
          hostLogin: credentials,
        ),
      ),
    ),
  );
  return result ?? EnrollmentFailure('Enrollment was cancelled. Nothing was enrolled.');
}

/// "Sign in to the switch": the second step of enrolling against an Edge Border. The username and password are sent once,
/// inside the enrollment request, over the secure connection to the Border; the Border checks them against the switch and
/// forgets them. They are not saved on this phone, not offered to the password manager and not written to any log.
class HostLoginScreen extends StatefulWidget {
  final EnrollmentQrPayload payload;
  final Future<EnrollmentOutcome> Function(HostLoginCredentials) submit;
  const HostLoginScreen({super.key, required this.payload, required this.submit});

  @override
  State<HostLoginScreen> createState() => _HostLoginScreenState();
}

class _HostLoginScreenState extends State<HostLoginScreen> {
  final _user = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _user.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _go() async {
    final user = _user.text.trim();
    final pass = _password.text;
    if (user.isEmpty || pass.isEmpty) {
      setState(() => _error = 'Enter the switch username and password.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final outcome = await widget.submit(HostLoginCredentials(user, pass));
    _password.clear(); // drop the password from the field as soon as the request is over
    if (!mounted) return;
    if (outcome is EnrollmentFailure && outcome.hostLoginRetry) {
      setState(() {
        _busy = false;
        _error = outcome.message;
      });
      return;
    }
    Navigator.of(context).pop(outcome); // success, or a failure the sign-in cannot fix (expired code, unreachable...)
  }

  @override
  Widget build(BuildContext context) {
    final name = widget.payload.hostName ?? 'this switch';
    return Scaffold(
      appBar: AppBar(title: Text('Sign in to $name')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            'To add this phone, the Border needs to know you are allowed to manage $name. Sign in with the same '
            'username and password you use on the switch.',
          ),
          const SizedBox(height: 8),
          const Text(
            'Your password goes straight to the Border over a secure connection, which checks it against the '
            'switch and then forgets it. It is not saved on this phone. A switch account with privilege 15 can also '
            'approve changes from this phone; a lower one can ask questions and receive alerts only.',
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _user,
            enabled: !_busy,
            autocorrect: false,
            enableSuggestions: false,
            autofillHints: null,
            textInputAction: TextInputAction.next,
            decoration: const InputDecoration(labelText: 'Switch username', border: OutlineInputBorder()),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _password,
            enabled: !_busy,
            obscureText: true,
            autocorrect: false,
            enableSuggestions: false,
            enableIMEPersonalizedLearning: false,
            autofillHints: null,
            onSubmitted: (_) => _go(),
            decoration: const InputDecoration(labelText: 'Switch password', border: OutlineInputBorder()),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          ],
          const SizedBox(height: 16),
          FilledButton(
            onPressed: _busy ? null : _go,
            child: _busy
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Sign in and enroll'),
          ),
          TextButton(
            onPressed: _busy ? null : () => Navigator.of(context).pop(EnrollmentFailure('Enrollment was cancelled. Nothing was enrolled.')),
            child: const Text('Cancel'),
          ),
        ],
      ),
    );
  }
}
