import 'operation_evidence.dart';
import 'package:app_links/app_links.dart';
import 'package:url_launcher/url_launcher.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';
import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';
import '../cloud/owner_client.dart';
import '../cloud/client_version.dart';
import 'border_accounts_panel.dart';
import 'resource_access_panel.dart';
import 'named_workspace_panel.dart';
import '../ncfed/edge_client.dart';
import '../ncfed/endpoint_recovery.dart';
import 'combined_operations_panel.dart';
import 'phone_binding_panel.dart';

/// Native cloud-owner workflow. It does not access EdgeClient, enrollment keys,
/// headless Chat, local services or a gateway. Back returns to the existing profile.
class CloudOwnerScreen extends StatefulWidget {
  final CloudOwnerStore? store;
  final OwnerTransport? transport;
  final CloudOwnerClient? initialClient;
  final bool deviceMode;
  final Future<void> Function()? beforeResume;
  final VoidCallback? onSuspend;
  final Future<void> Function()? onRecoverConnection;
  const CloudOwnerScreen({
    super.key,
    this.store,
    this.transport,
    this.initialClient,
    this.deviceMode = false,
    this.beforeResume,
    this.onSuspend,
    this.onRecoverConnection,
  });
  @override
  State<CloudOwnerScreen> createState() => _CloudOwnerScreenState();
}

class _CloudOwnerScreenState extends State<CloudOwnerScreen>
    with WidgetsBindingObserver {
  late final CloudOwnerStore _store;
  CloudOwnerClient? _client;
  Future<void>? _resuming;
  final _origin = TextEditingController(),
      _installation = TextEditingController(),
      _anchor = TextEditingController(),
      _ticket = TextEditingController(),
      _username = TextEditingController();
  bool _named = true;
  bool _confirmingResource = false;
  List<CloudProfile> _profiles = [];
  bool _busy = false, _covered = false, _reviewed = false;
  String? _error;
  String? _notice;
  int _member = 0, _model = 0, _tool = 0;
  Timer? _expiry;
  Completer<Uri?>? _ssoResult;
  Completer<void>? _foreground;

  @override
  void initState() {
    super.initState();
    _store = widget.store ?? widget.initialClient?.store ?? CloudOwnerStore();
    _client = widget.initialClient;
    WidgetsBinding.instance.addObserver(this);
    _loadProfiles();
  }

  Future<void> _loadProfiles() async {
    try {
      final rows = await _store.profiles();
      if (mounted) setState(() => _profiles = rows);
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = const CloudOwnerError('storage_invalid').toString(),
        );
      }
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // A foreground system biometric prompt briefly makes the app inactive.
    // A true background transition always drops the session and review.
    final confirming = _confirmingResource || _client?.confirming == true;
    if (confirming && state == AppLifecycleState.inactive) return;
    if (confirming && state == AppLifecycleState.resumed && !_covered) return;
    if (state != AppLifecycleState.resumed) {
      _foreground ??= Completer<void>();
      _client?.suspend();
      widget.onSuspend?.call();
      _ticket.clear();
      if (mounted) {
        setState(() {
          _covered = true;
          _reviewed = false;
        });
      }
    } else {
      if (mounted) setState(() => _covered = false);
      final client = _client;
      if (client != null) _resuming = _resume(client);
      _foreground?.complete();
      _foreground = null;
    }
  }

  Future<void> _resume(CloudOwnerClient client) async {
    // Wait for an interrupted native request to release its lock. No mutation is
    // replayed; resume only verifies identity/session and reads the same reference.
    try {
      await widget.beforeResume?.call();
      await client.resume();
      if (mounted && identical(client, _client)) {
        setState(() {
          _error = null;
          _reviewed = false;
          _member = 0;
          _model = 0;
          _tool = 0;
        });
      }
    } catch (error) {
      if (mounted) setState(() => _error = _message(error));
    }
  }

  Future<void> _attach(
    CloudOwnerClient client,
    String subject,
    String parent,
  ) async {
    final owns = client.workspaceSessionFence(subject);
    final file = await openFile();
    if (file == null || !mounted) return;
    await _resuming;
    if (!mounted || _covered || !identical(client, _client) || !owns()) {
      throw const CloudOwnerError('suspended');
    }
    if (await file.length() > 32768) {
      throw const FormatException('File exceeds 32 KiB.');
    }
    final buffer = BytesBuilder(copy: false);
    await for (final chunk in file.openRead()) {
      if (buffer.length + chunk.length > 32768 || !mounted || !owns()) {
        throw const CloudOwnerError('workspace_refused');
      }
      buffer.add(chunk);
    }
    final bytes = buffer.takeBytes();
    if (!mounted || !owns()) throw const CloudOwnerError('suspended');
    String content;
    bool binary = false;
    try {
      content = utf8.decode(bytes);
      if (bytes.length >= 3 &&
          bytes[0] == 0xef &&
          bytes[1] == 0xbb &&
          bytes[2] == 0xbf) {
        content = '\uFEFF$content';
      }
      if (utf8.encode(content).length != bytes.length ||
          RegExp(r'[\x00-\x08\x0b\x0e-\x1f]').hasMatch(content)) {
        throw const FormatException();
      }
    } on FormatException {
      if (bytes.length > 24576) {
        throw const CloudOwnerError('workspace_refused');
      }
      binary = true;
      content = base64Encode(bytes);
    }
    final title = file.name.split(RegExp(r'[/\\]')).last;
    if (title.trim().isEmpty || title.runes.length > 160) {
      throw const CloudOwnerError('workspace_refused');
    }
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Upload file'),
        content: Text(
          '$title · ${bytes.length} bytes\n${client.principal?['display_name']}',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Upload'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    if (!mounted || _covered || !identical(client, _client) || !owns()) {
      throw const CloudOwnerError('suspended');
    }
    await client.submitWorkspace(subject, {
      'action': 'create',
      'kind': 'file',
      'parent': parent,
      'title': title,
      'content': content,
      if (binary) 'encoding': 'base64',
    });
  }

  String _message(Object error) => error is CloudOwnerError
      ? error.toString()
      : error is EdgeClientException || error is FormatException
      ? recoveryFailureMessage(error)
      : const CloudOwnerError('request_refused').toString();
  /// Spec 209 FR-034: confirm the person on this phone before any protected
  /// approval; the method used travels with the decision. `null` sends nothing.
  /// Spec 209 CLI-08: sign out always; say when the Border did not confirm it.
  Future<void> _signOut(CloudOwnerClient client) => _run(() async {
    await client.logout();
    final until = client.revocationPendingUntil;
    if (mounted) {
      setState(
        () => _notice = until == null
            ? null
            : 'Signed out on this phone. The Border did not confirm the server session ended; it stays valid until ${TimeOfDay.fromDateTime(until).format(context)}. NetClaw retries when you next connect.',
      );
    }
  });

  /// Spec 209 CLI-10: who is signed in, with their role.
  static String _who(CloudOwnerClient client) {
    final p = client.principal;
    final role = p?['roles'] is List && (p!['roles'] as List).contains('owner')
        ? 'Administrator'
        : 'Operator';
    final via = client.session?['sso_provider'];
    return '${p?['display_name']} · $role${via is String ? ' · via $via' : ''}';
  }

  Future<void> _decide(CloudOwnerClient client, String decision, Json op) async {
    final method = await client.confirmPerson(
      '${decision == 'approve' ? 'Approve' : 'Deny'} this cloud operation once',
    );
    if (method == null) return;
    await client.decide(
      decision,
      revision: op['revision'],
      reviewDigest: op['review_digest'],
      confirmationMethod: method,
    );
  }

  Future<void> _run(Future<void> Function() action) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } catch (error) {
      if (mounted) setState(() => _error = _message(error));
    } finally {
      if (mounted) {
        setState(() {
          _busy = false;
          _reviewed = false;
        });
        _expiry?.cancel();
        final expiry =
            _client?.operation?['review']?['limits']?['expires_at_ms'];
        if (expiry is int && expiry > DateTime.now().millisecondsSinceEpoch) {
          _expiry = Timer(
            Duration(
              milliseconds: expiry - DateTime.now().millisecondsSinceEpoch + 1,
            ),
            () {
              if (mounted) setState(() => _reviewed = false);
            },
          );
        }
      }
    }
  }

  Future<void> _sso(CloudOwnerClient client, {bool renew = false}) => _run(
    () async {
      final rows = await client.ssoProviders();
      if (!mounted) return;
      final provider = await showDialog<String>(
        context: context,
        builder: (context) => SimpleDialog(
          title: const Text('Choose a sign-in provider'),
          children: [
            for (final row in rows.where(
              (p) => !renew || p['id'] == client.session?['sso_provider'],
            ))
              SimpleDialogOption(
                onPressed: () => Navigator.pop(context, row['id']),
                child: Text(row['label']),
              ),
            SimpleDialogOption(
              onPressed: () => Navigator.pop(context),
              child: const Text('Cancel'),
            ),
          ],
        ),
      );
      if (provider == null || !mounted || client != _client) return;
      final attempt = await client.startSso(provider, renew: renew);
      if (!mounted || client != _client) return;
      final result = Completer<Uri?>();
      final subscription = AppLinks().uriLinkStream.listen(
        (uri) {
          if (!result.isCompleted && attempt.matches(uri)) result.complete(uri);
        },
        onError: (Object _) {
          if (!result.isCompleted) result.complete(null);
        },
      );
      setState(() => _ssoResult = result);
      final remaining = attempt.expires.difference(client.now());
      final timer = Timer(remaining, () {
        if (!result.isCompleted) result.complete(null);
      });
      try {
        if (!await launchUrl(
          attempt.destination,
          mode: LaunchMode.externalApplication,
        )) {
          throw const CloudOwnerError('request_refused');
        }
        final callback = await result.future;
        if (callback == null) return;
        await _foreground?.future;
        await _resuming;
        if (!mounted || _covered || _client != client) return;
        await client.finishSso(attempt, callback);
      } finally {
        client.cancelSso(attempt);
        timer.cancel();
        await subscription.cancel();
        if (mounted) setState(() => _ssoResult = null);
      }
    },
  );

  Future<void> _connect() => _run(() async {
    final profile = CloudProfile(
      _origin.text.trim(),
      _installation.text.trim(),
    );
    final client = CloudOwnerClient(
      profile,
      store: _store,
      transport: widget.transport,
      acceptedAnchor: _anchor.text.trim().isEmpty ? null : _anchor.text.trim(),
    );
    _client?.suspend();
    _client = client;
    _member = 0;
    _model = 0;
    _tool = 0;
    await client.initialize();
    await _loadProfiles();
  });
  @override
  void dispose() {
    if (_ssoResult?.isCompleted == false) _ssoResult!.complete(null);
    _foreground?.complete();
    _foreground = null;
    WidgetsBinding.instance.removeObserver(this);
    _client?.suspend();
    _expiry?.cancel();
    _origin.dispose();
    _installation.dispose();
    _anchor.dispose();
    _username.dispose();
    _ticket.dispose();
    super.dispose();
  }

  Widget _json(String label, dynamic value) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(label, style: Theme.of(context).textTheme.titleMedium),
      const SizedBox(height: 8),
      SelectableText(
        const JsonEncoder.withIndent('  ').convert(value),
        key: ValueKey(label),
        style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
      ),
      const SizedBox(height: 16),
    ],
  );
  Widget _button(String text, VoidCallback? action) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: FilledButton(
      onPressed: _busy || _covered ? null : action,
      child: Text(text),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final client = _client, op = client?.operation, ref = client?.reference;
    final ready = client?.operationsReady == true;
    final members = (client?.catalog?['members'] as List?) ?? [];
    final member = members.isEmpty ? null : members[_member] as Json;
    final models = (member?['model_profiles'] as List?) ?? [],
        tools = (member?['tools'] as List?) ?? [];
    return Scaffold(
      appBar: AppBar(
        title: Text(
          widget.deviceMode ? 'Mobile operations' : 'Cloud Border owner',
        ),
      ),
      body: _covered
          ? Center(
              child: Text(
                widget.deviceMode
                    ? 'Device operations covered'
                    : 'Cloud session covered',
              ),
            )
          : SafeArea(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      widget.deviceMode
                          ? 'Enrolled with your device key. This Border supports reviewed read-only operations. Chat, voice, capture, watch and background tasks are unavailable on this connection.'
                          : 'Protected read-only operations. Enrolled Chat, voice, camera, watch and local service controls belong to your separate edge profile.',
                    ),
                    const SizedBox(height: 16),
                    if (client?.authorityMessage != null)
                      Text(
                        client!.authorityMessage!,
                        key: const ValueKey('cluster-authority'),
                      ),
                    if (widget.onRecoverConnection != null)
                      _button(
                        client?.clusterMode == true
                            ? 'Select trusted cluster Border'
                            : 'Change connection port',
                        widget.onRecoverConnection!,
                      ),
                    if (_busy) const LinearProgressIndicator(),
                    if (_notice != null)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        child: Text(_notice!, key: const ValueKey('cloud-notice')),
                      ),
                    if (client?.borderVersionNotice != null)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        child: Text(client!.borderVersionNotice!,
                            key: const ValueKey('cloud-version-notice')),
                      ),
                    if (_error != null)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        child: Text(
                          _error!,
                          key: const ValueKey('cloud-error'),
                          style: TextStyle(
                            color: Theme.of(context).colorScheme.error,
                          ),
                        ),
                      ),
                    if (_error == const CloudOwnerError('client_outdated').toString())
                      _button('Update NetClaw', () async {
                        await launchUrl(storeUpdateUrl(),
                            mode: LaunchMode.externalApplication);
                      }),
                    if (widget.deviceMode &&
                        client != null &&
                        !client.identityVerified)
                      _button('Reconnect device', () => _resume(client)),
                    if (!widget.deviceMode &&
                        (client == null || !client.identityVerified)) ...[
                      if (_profiles.isNotEmpty)
                        DropdownButtonFormField<String>(
                          decoration: const InputDecoration(
                            labelText: 'Saved cloud profile',
                          ),
                          isExpanded: true,
                          items: _profiles
                              .map(
                                (profile) => DropdownMenuItem(
                                  value: profile.key,
                                  child: Text(
                                    '${profile.origin} · ${profile.installationId}',
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              )
                              .toList(),
                          onChanged: _busy
                              ? null
                              : (key) {
                                  final p = _profiles.firstWhere(
                                    (p) => p.key == key,
                                  );
                                  _origin.text = p.origin;
                                  _installation.text = p.installationId;
                                },
                        ),
                      TextField(
                        controller: _origin,
                        key: const ValueKey('cloud-origin'),
                        autocorrect: false,
                        enableSuggestions: false,
                        decoration: const InputDecoration(
                          labelText: 'Exact HTTPS origin',
                          hintText: 'https://border.example.com',
                        ),
                      ),
                      TextField(
                        controller: _installation,
                        key: const ValueKey('cloud-installation'),
                        autocorrect: false,
                        enableSuggestions: false,
                        decoration: const InputDecoration(
                          labelText: 'Expected installation UUID',
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _anchor,
                        autocorrect: false,
                        decoration: const InputDecoration(
                          labelText:
                              'Group enrollment anchor (first HA connection)',
                        ),
                      ),
                      _button('Verify cloud Border', _connect),
                    ],
                    if (client != null) ...[
                      SelectableText(
                        'Border: ${client.profile.origin}\nInstallation: ${client.profile.installationId}',
                        key: const ValueKey('cloud-identity'),
                      ),
                      const SizedBox(height: 12),
                      if (_ssoResult != null)
                        TextButton(
                          onPressed: () {
                            if (!_ssoResult!.isCompleted) {
                              _ssoResult!.complete(null);
                            }
                          },
                          child: const Text('Cancel browser sign-in'),
                        ),
                      if (!widget.deviceMode &&
                          !ready &&
                          !client.authenticated &&
                          client.identityVerified) ...[
                        if (client.ssoAvailable)
                          _button('Sign in with SSO', () => _sso(client)),
                        if (!client.namedSignIn)
                          SwitchListTile(
                            title: const Text('Named account'),
                            value: _named,
                            onChanged: (value) => setState(() {
                              _named = value;
                              _ticket.clear();
                            }),
                          ),
                        if (_named || client.namedSignIn)
                          TextField(
                            controller: _username,
                            autocorrect: false,
                            decoration: const InputDecoration(
                              labelText: 'Border username',
                            ),
                          ),
                        TextField(
                          controller: _ticket,
                          key: const ValueKey('cloud-ticket'),
                          obscureText: true,
                          autocorrect: false,
                          enableSuggestions: false,
                          enableIMEPersonalizedLearning: false,
                          decoration: InputDecoration(
                            labelText: _named || client.namedSignIn
                                ? 'Password'
                                : 'One-use owner sign-in ticket',
                          ),
                        ),
                        _button(
                          _named || client.namedSignIn
                              ? 'Sign in'
                              : 'Sign in as owner',
                          () {
                            final ticket = _named || client.namedSignIn
                                ? _ticket.text
                                : _ticket.text.trim();
                            _ticket.clear();
                            _run(
                              () => client.login(
                                ticket,
                                username: _named || client.namedSignIn
                                    ? _username.text.trim()
                                    : null,
                              ),
                            );
                          },
                        ),
                      ],
                      if (client.ssoAvailable &&
                          client.authenticated &&
                          client.session?['sso_provider'] != null)
                        _button(
                          'Renew SSO session',
                          () => _sso(client, renew: true),
                        ),
                      if (client.workspaceAccess)
                        NamedWorkspacePanel(
                          key: ValueKey(
                            [
                              client.profile.key,
                              client.workspaceGeneration,
                              client.principal!['subject'],
                            ].join('|'),
                          ),
                          client: client,
                          attach: (parent) => _attach(
                            client,
                            client.principal!['subject'],
                            parent,
                          ),
                          busy: _busy,
                          run: _run,
                        ),
                      if (client.resourceAccess)
                        ResourceAccessPanel(
                          key: ValueKey('resource.${client.profile.key}.${client.principal!['subject']}'),
                          client: client,
                          busy: _busy,
                          run: _run,
                          onConfirming:(active) => _confirmingResource=active,
                        ),
                      if (client.accountAccess && !widget.deviceMode)
                        PhoneBindingPanel(
                          key: ValueKey('phones.${client.profile.key}.${client.principal!['subject']}'),
                          client: client,
                          busy: _busy,
                          run: _run,
                        ),
                      if (client.namedReviewRequired)
                        const Padding(
                          key: ValueKey('named-review-required'),
                          padding: EdgeInsets.symmetric(vertical: 8),
                          child: Text(
                            'Named access is on for this Border. Legacy operations are hidden; use Resource access reviews.',
                          ),
                        ),
                      if (client.accountAccess)
                        BorderAccountsPanel(
                          key: ValueKey(
                            [
                              client.profile.key,
                              client.principal!['subject'],
                            ].join('|'),
                          ),
                          client: client,
                          busy: _busy,
                          run: _run,
                        ),
                      if (client.namedGroup && client.authenticated) ...[
                        Text('Signed in as ${_who(client)}', key: const ValueKey('cloud-signed-in')),
                        _button('Sign out', () => _signOut(client)),
                      ],
                      if (client.unauthenticatedDeployment)
                        Container(
                          key: const ValueKey('unauthenticated-deployment'),
                          color: Theme.of(context).colorScheme.error,
                          padding: const EdgeInsets.all(12),
                          margin: const EdgeInsets.only(bottom: 12),
                          child: Text(
                            'UNAUTHENTICATED DEPLOYMENT · Anyone who can reach this Border can use it. Not for production or customer networks.',
                            style: TextStyle(
                              color: Theme.of(context).colorScheme.onError,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      if (ready) ...[
                        Text(
                          client.openLab || client.deviceKey
                              ? 'Connected: ${client.principal!['display_name']}'
                              : 'Signed in: ${_who(client)}',
                          key: const ValueKey('cloud-owner'),
                        ),
                        const SizedBox(height: 12),
                        if (ref == null &&
                            client.combinedReference == null) ...[
                          const Text(
                            'Select one catalogued read. Preparing the complete review does not execute it. The review identifies the member, model/provider and exact input sent for execution.',
                          ),
                          if (members.isEmpty)
                            const Text(
                              'No eligible member profiles are available.',
                            ),
                          if (members.isNotEmpty) ...[
                            DropdownButtonFormField<int>(
                              key: ValueKey('members-${client.profile.key}'),
                              initialValue: _member,
                              isExpanded: true,
                              decoration: const InputDecoration(
                                labelText: 'Member',
                              ),
                              items: List.generate(
                                members.length,
                                (i) => DropdownMenuItem(
                                  value: i,
                                  child: Text(
                                    members[i]['member']['member_id'],
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              ),
                              onChanged: _busy
                                  ? null
                                  : (i) => setState(() {
                                      _member = i!;
                                      _model = 0;
                                      _tool = 0;
                                    }),
                            ),
                            DropdownButtonFormField<int>(
                              key: ValueKey('models-$_member'),
                              initialValue: models.isEmpty ? null : _model,
                              isExpanded: true,
                              decoration: const InputDecoration(
                                labelText: 'Model profile',
                              ),
                              items: List.generate(
                                models.length,
                                (i) => DropdownMenuItem(
                                  value: i,
                                  child: Text(
                                    '${models[i]['profile_id']} · ${models[i]['provider']} / ${models[i]['model']}',
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              ),
                              onChanged: _busy
                                  ? null
                                  : (i) => setState(() => _model = i!),
                            ),
                            DropdownButtonFormField<int>(
                              key: ValueKey('tools-$_member'),
                              initialValue: tools.isEmpty ? null : _tool,
                              isExpanded: true,
                              decoration: const InputDecoration(
                                labelText: 'Read-only call',
                              ),
                              items: List.generate(
                                tools.length,
                                (i) => DropdownMenuItem(
                                  value: i,
                                  child: Text(
                                    '${tools[i]['tool']} · ${tools[i]['device_ref']}',
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              ),
                              onChanged: _busy
                                  ? null
                                  : (i) => setState(() => _tool = i!),
                            ),
                            if (tools.isNotEmpty)
                              _json(
                                'Exact candidate arguments',
                                tools[_tool]['arguments'],
                              ),
                            _button(
                              'Prepare review',
                              client.canPrepare &&
                                      models.isNotEmpty &&
                                      tools.isNotEmpty
                                  ? () => _run(
                                      () => client.prepare(
                                        _member,
                                        _model,
                                        _tool,
                                      ),
                                    )
                                  : null,
                            ),
                          ],
                        ],
                        if (ref != null) ...[
                          SelectableText(
                            'Operation: ${ref['operation_id'] ?? 'Awaiting admission'}\nClient nonce: ${ref['client_nonce']}\nState: ${op?['state'] ?? 'Unknown'}\nRecorded attempts: ${op?['attempt_count'] ?? 'Unconfirmed'}',
                            key: const ValueKey('cloud-operation'),
                          ),
                          if (ref['decision_sent'] == true &&
                              op?['state'] == 'review_pending')
                            const Text(
                              'A decision was already sent for this reference. Recover or reconcile it; approval cannot be sent again from this device.',
                            ),
                          if (client.uncertain ||
                              op?['reconciliation_required'] == true)
                            const Text(
                              'Work may have been accepted or executed. Recover this same reference; no preparation or approval will be repeated automatically.',
                            ),
                          _button(
                            'Check same operation',
                            () => _run(client.status),
                          ),
                          if (ref['operation_id'] != null)
                            _button(
                              'Reconcile existing operation',
                              () => _run(client.reconcile),
                            ),
                          if (op?['review'] != null) ...[
                            SelectableText(
                              'Revision: ${op!['revision']}\nReview digest: ${op['review_digest']}',
                            ),
                            _json('Complete immutable review', op['review']),
                            CheckboxListTile(
                              key: const ValueKey('cloud-review-confirmation'),
                              value: _reviewed,
                              onChanged: _busy || !client.canDecide('approve')
                                  ? null
                                  : (value) => setState(
                                      () => _reviewed = value ?? false,
                                    ),
                              title: const Text(
                                'I reviewed this exact member, provider/model, arguments and limits. Approve this operation once.',
                              ),
                            ),
                            _button(
                              'Approve once',
                              _reviewed && client.canDecide('approve')
                                  ? () => _run(
                                      () => _decide(client, 'approve', op),
                                    )
                                  : null,
                            ),
                            _button(
                              'Deny',
                              client.canDecide('deny')
                                  ? () => _run(
                                      () => _decide(client, 'deny', op),
                                    )
                                  : null,
                            ),
                          ],
                          if (op?['approval'] != null)
                            _json('Recorded approval', op!['approval']),
                          if (op?['result'] != null) ...[
                            Text(
                              'Signature and bindings verified by Border: ${op!['result']['verified'] == true ? 'Yes' : 'Not confirmed'}\nDurable Border ACK: ${op['result']['durable_ack'] == true ? 'Yes' : 'Not confirmed'}\nACK delivery: ${op['result']['ack_delivery_pending'] == true ? 'Pending reconciliation' : 'No pending delivery reported'}',
                              key: const ValueKey('cloud-receipt'),
                            ),
                            SelectableText(
                              'Result digest: ${op['result']['digest'] ?? 'Not reported'}',
                            ),
                            OperationEvidence(operation: op),
                          ],
                          if (op?['error_code'] != null)
                            Text('Recorded outcome: ${op!['error_code']}'),
                          if (client.canRemove)
                            _button(
                              client.notSubmitted
                                  ? 'Discard unsubmitted reference'
                                  : 'Remove resolved reference',
                              () => _run(client.removeResolvedReference),
                            ),
                        ],
                        CombinedOperationsPanel(
                          client: client,
                          busy: _busy,
                          run: _run,
                        ),
                        if (!client.openLab)
                          if (!widget.deviceMode)
                            _button('Sign out', () => _signOut(client)),
                      ],
                      if (!widget.deviceMode)
                        TextButton(
                          onPressed: _busy
                              ? null
                              : () {
                                  client.suspend();
                                  _ticket.clear();
                                  setState(() {
                                    _client = null;
                                    _reviewed = false;
                                  });
                                  _loadProfiles();
                                },
                          child: const Text('Choose cloud profile'),
                        ),
                    ],
                  ],
                ),
              ),
            ),
    );
  }
}
