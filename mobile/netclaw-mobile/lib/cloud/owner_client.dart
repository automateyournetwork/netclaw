import 'dart:async';
import 'native_sso.dart';
import 'client_version.dart';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../ncfed/protected_device_descriptor.dart';
import '../ncfed/cluster_trust.dart';
import '../ncfed/person_confirmation.dart';
export '../ncfed/person_confirmation.dart' show PersonConfirmer;

typedef Json = Map<String, dynamic>;
bool _id(dynamic value) =>
    value is String && RegExp(r'^[A-Za-z0-9_.:-]{1,200}$').hasMatch(value);
bool _token(dynamic value) =>
    value is String && RegExp(r'^[A-Za-z0-9_-]{43}$').hasMatch(value);
bool _digest(dynamic value) =>
    value is String && RegExp(r'^[a-f0-9]{64}$').hasMatch(value);
bool _uuid(dynamic value) =>
    value is String &&
    RegExp(
      r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$',
    ).hasMatch(value);
bool _principal(dynamic value, {required bool lab}) =>
    value is Json &&
    value.length == 4 &&
    value['issuer'] == (lab ? 'open-lab' : 'local') &&
    (lab ? _uuid(value['subject']) : _id(value['subject'])) &&
    value['display_name'] is String &&
    (!lab || value['display_name'] == 'Unauthenticated lab operator') &&
    (lab
        ? jsonEncode(value['roles']) == '["lab-operator"]'
        : ['["owner"]', '["operator"]'].contains(jsonEncode(value['roles'])));
bool _samePrincipal(dynamic left, dynamic right) =>
    left is Json &&
    right is Json &&
    left.length == right.length &&
    [
      'issuer',
      'subject',
      'display_name',
      'roles',
    ].every((key) => jsonEncode(left[key]) == jsonEncode(right[key]));
Json _map(dynamic value) {
  if (value is! Json) throw const CloudOwnerError('invalid_response');
  return value;
}

String _workspaceNonce() {
  final generator = Random.secure();
  final bytes = List.generate(16, (_) => generator.nextInt(256));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  final hex = bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
  return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20)}';
}

class CloudOwnerError implements Exception {
  final String code;
  final bool notSubmitted;
  const CloudOwnerError(this.code, {this.notSubmitted = false});
  @override
  String toString() => switch (code) {
    'client_outdated' =>
      'This Border needs a newer NetClaw app. Update NetClaw, then reconnect.',
    'last_administrator' => 'Keep at least one enabled administrator.',
    'named_review_required' =>
      'Named access is on for this Border. Use Named access (R17) reviews.',
    'device_unbound' =>
      'This phone is not bound to a named account. Bind it with a code from your signed-in account.',
    'device_reauth_required' =>
      'Sign in with your identity provider again to keep using this phone.',
    'invalid_device_ticket' => 'That binding code is not valid. Ask for a new one.',
    'open_lab_execution_disabled' =>
      'This lab Border does not run protected operations.',
    'open_lab_tool_refused' =>
      'This lab Border runs only read-only operations.',
    'credential_self_service_required' =>
      'This administrator credential or role can only be changed by its holder.',
    'account_already_exists' => 'That username already exists.',
    'current_password_required' => 'Enter your current password.',
    'administrator_required' => 'An administrator session is required.',
    'invalid_credential' => 'The Border refused the supplied credential.',
    'cluster_anchor_required' =>
      'Enter the cluster enrollment anchor supplied by your administrator.',
    'session_required' =>
      'Sign in to this cloud Border to recover existing work.',
    'invalid_profile' =>
      'Enter an exact HTTPS origin and expected installation UUID.',
    'access_refused' =>
      'The cloud Border refused access. Check the same operation; nothing was resent.',
    'identity_changed' =>
      'The selected Border identity or protected capabilities do not match. Nothing was resent.',
    'workspace_revision_changed' =>
      'This item has changed. Reopen it before editing again.',
    'workspace_refused' => 'The Border refused this workspace request.',
    'invalid_cookie' =>
      'The Border did not return a valid secure owner session.',
    'reference_required' =>
      'Recover the retained operation before preparing another.',
    'review_unavailable' =>
      'The exact review is unavailable, expired or no longer actionable. Check status.',
    'not_submitted' =>
      'The review was refused before submission. Nothing was executed.',
    'busy' => 'An action is already in progress.',
    'storage_invalid' =>
      'Saved cloud references are invalid. Preserve them; nothing was submitted.',
    'capacity' =>
      'All eight cloud profile slots are occupied. Existing references are preserved.',
    _ =>
      'The response was not confirmed. Check the same operation; nothing was resent.',
  };
}

class CloudProfile {
  final String origin;
  final String installationId;
  final ClusterBinding? cluster;
  const CloudProfile._(this.origin, this.installationId, this.cluster);
  factory CloudProfile(
    String origin,
    String installationId, {
    ClusterBinding? cluster,
  }) {
    final uri = Uri.tryParse(origin);
    if (uri == null ||
        uri.scheme != 'https' ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        uri.path.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment ||
        uri.origin != origin ||
        !RegExp(
          r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$',
        ).hasMatch(installationId)) {
      throw const CloudOwnerError('invalid_profile');
    }
    if (cluster != null &&
        (cluster.origin != origin ||
            cluster.installationId != installationId)) {
      throw const CloudOwnerError('invalid_profile');
    }
    return CloudProfile._(origin, installationId, cluster);
  }
  String get key => base64Url
      .encode(
        utf8.encode(
          cluster == null
              ? '$origin|$installationId'
              : 'cluster|${cluster!.pin.clusterId}|${cluster!.pin.generation}',
        ),
      )
      .replaceAll('=', '');
  Json toJson() => {'origin': origin, 'installation_id': installationId};
}

/// Spec 209 CLI-04: delete every saved cloud session, pending revocation and
/// operation reference (`netclaw.cloud.v1.*`), for "Remove this device".
Future<void> clearCloudSessions({FlutterSecureStorage? storage}) async {
  final store = storage ?? const FlutterSecureStorage();
  for (final key in (await store.readAll()).keys.toList()) {
    if (key.startsWith('netclaw.cloud.v1.')) await store.delete(key: key);
  }
}

/// Sessions are stored only in native secure storage. Profile and operation
/// identifiers use a separate key; tickets, CSRF, reviews and results never persist.
class CloudOwnerStore {
  static Future<void> _pinUpdate = Future.value();
  final FlutterSecureStorage storage;
  CloudOwnerStore({FlutterSecureStorage? storage})
    : storage = storage ?? const FlutterSecureStorage();
  Future<String?> read(String key) =>
      storage.read(key: 'netclaw.cloud.v1.$key');
  Future<void> write(String key, String? value) => value == null
      ? storage.delete(key: 'netclaw.cloud.v1.$key')
      : storage.write(key: 'netclaw.cloud.v1.$key', value: value);

  Future<List<CloudProfile>> profiles() async {
    final raw = await read('profiles');
    if (raw == null) return [];
    try {
      if (raw.length > 16384) throw const CloudOwnerError('storage_invalid');
      final rows = jsonDecode(raw) as List;
      if (rows.length > 8) throw const CloudOwnerError('storage_invalid');
      final profiles = rows
          .map(
            (row) => CloudProfile(
              row['origin'] as String,
              row['installation_id'] as String,
            ),
          )
          .toList();
      if (profiles.map((p) => p.key).toSet().length != profiles.length) {
        throw const CloudOwnerError('storage_invalid');
      }
      return profiles;
    } catch (_) {
      throw const CloudOwnerError('storage_invalid');
    }
  }

  Future<void> saveProfile(CloudProfile profile) async {
    final rows = await profiles();
    if (rows.any((row) => row.key == profile.key)) return;
    if (rows.length >= 8) throw const CloudOwnerError('capacity');
    await write(
      'profiles',
      jsonEncode([...rows, profile].map((p) => p.toJson()).toList()),
    );
  }

  Future<ClusterBinding> verifyNamedGroup(
    CloudProfile profile,
    Json descriptor, {
    String? acceptedAnchor,
    required PublicCrypto crypto,
    required int nowMs,
  }) {
    final verify = _pinUpdate.then((_) async {
      final clusterId = descriptor['cluster_id'],
          generation = descriptor['generation'];
      if (!clusterUuid(clusterId) ||
          !clusterUuid(generation) ||
          descriptor['manifest']?['manifest']?['identity_policy'] !=
              'named-local-v1') {
        throw const CloudOwnerError('identity_changed');
      }
      final nodeKey = 'named-node.${profile.key}',
          groupKey = 'named-group.$clusterId.$generation';
      final oldNode = await read(nodeKey), oldGroup = await read(groupKey);
      ClusterPin? nodePin(String? data) =>
          data == null ? null : ClusterPin.fromJson(_map(jsonDecode(data)));
      final node = nodePin(oldNode), group = nodePin(oldGroup);
      if (node != null &&
          (group == null ||
              !node.sameAudience(group) ||
              group.revision < node.revision ||
              group.revision == node.revision &&
                  group.manifestSha256 != node.manifestSha256)) {
        throw const CloudOwnerError('identity_changed');
      }
      if (acceptedAnchor != null &&
              acceptedAnchor != descriptor['anchor_key_id'] ||
          group == null &&
              (acceptedAnchor == null || !clusterDigest(acceptedAnchor))) {
        throw const CloudOwnerError('cluster_anchor_required');
      }
      final pin =
          group ?? ClusterPin(clusterId, generation, acceptedAnchor!, 0, '');
      final binding = await ClusterBinding.verify(
        descriptor,
        pin,
        origin: profile.origin,
        installationId: profile.installationId,
        crypto: crypto,
        nowMs: nowMs,
      );
      final encoded = jsonEncode(binding.pin.toJson());
      await write(groupKey, encoded);
      await write(nodeKey, encoded);
      return binding;
    });
    _pinUpdate = verify.then<void>((_) {}, onError: (Object _) {});
    return verify;
  }

  Future<Json?> reference(CloudProfile profile, {String? subject}) async {
    final raw = await read(
      'reference.${profile.key}${subject == null ? '' : '.local.$subject'}',
    );
    if (raw == null) return null;
    try {
      if (raw.length > 1024) throw const CloudOwnerError('storage_invalid');
      final value = _map(jsonDecode(raw));
      if (value.keys.any(
            (key) => ![
              'client_nonce',
              'operation_id',
              'decision_sent',
              'not_submitted',
            ].contains(key),
          ) ||
          !_id(value['client_nonce']) ||
          value.containsKey('operation_id') && !_id(value['operation_id']) ||
          value.containsKey('decision_sent') &&
              value['decision_sent'] != true) {
        throw const CloudOwnerError('storage_invalid');
      }
      if (value.containsKey('not_submitted') &&
          (value['not_submitted'] != true ||
              value.containsKey('operation_id') ||
              value.containsKey('decision_sent'))) {
        throw const CloudOwnerError('storage_invalid');
      }
      return value;
    } catch (_) {
      throw const CloudOwnerError('storage_invalid');
    }
  }

  Future<void> saveReference(
    CloudProfile profile,
    Json? value, {
    String? subject,
  }) => write(
    'reference.${profile.key}${subject == null ? '' : '.local.$subject'}',
    value == null ? null : jsonEncode(value),
  );
}

class OwnerResponse {
  final int status;
  final Json body;
  final List<String> cookies;
  OwnerResponse(this.status, this.body, {this.cookies = const []});
}

abstract class OwnerTransport {
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  );
}

/// Default system trust/hostname verification only. Each request owns its socket,
/// including timeout cleanup. Redirects and responses over 4 MiB fail closed.
class HttpsOwnerTransport implements OwnerTransport {
  @override
  Future<OwnerResponse> send(
    Uri uri,
    String method,
    Map<String, String> headers,
    Json? body,
  ) async {
    if (uri.scheme != 'https' || uri.userInfo.isNotEmpty) {
      throw const CloudOwnerError('invalid_profile');
    }
    final http = HttpClient()..connectionTimeout = const Duration(seconds: 15);
    try {
      return await (() async {
        final request = await http.openUrl(method, uri);
        request.followRedirects = false;
        headers.forEach(request.headers.set);
        if (body != null) request.add(utf8.encode(jsonEncode(body)));
        final response = await request.close();
        if (response.statusCode >= 300 && response.statusCode < 400) {
          throw const CloudOwnerError('redirect_refused');
        }
        if (response.headers.contentType?.mimeType != 'application/json') {
          throw const CloudOwnerError('invalid_response');
        }
        final bytes = <int>[];
        await for (final part in response) {
          if (bytes.length + part.length > 4 * 1024 * 1024) {
            throw const CloudOwnerError('response_too_large');
          }
          bytes.addAll(part);
        }
        return OwnerResponse(
          response.statusCode,
          _map(
            uri.path == '/api/runtime'
                ? clusterDecode(utf8.decode(bytes))
                : jsonDecode(utf8.decode(bytes)),
          ),
          cookies: response.headers[HttpHeaders.setCookieHeader] ?? [],
        );
      })().timeout(const Duration(seconds: 35));
    } on CloudOwnerError {
      rethrow;
    } catch (_) {
      throw const CloudOwnerError('transport_uncertain');
    } finally {
      http.close(force: true);
    }
  }
}

/// Transports implement this only after native verification of the current
/// signed manifest. Same-node reconnect may advance its monotone revision.
abstract interface class VerifiedClusterTransport {
  ClusterBinding get verifiedCluster;
}

class CloudOwnerClient {
  final CloudProfile profile;
  final CloudOwnerStore store;
  final OwnerTransport transport;
  final DateTime Function() now;

  /// Spec 209 FR-034: the one gate every protected approval goes through.
  final PersonConfirmer confirmer;
  Json? session, catalog, operation, reference;
  Json? combined, combinedReference;
  bool combinedUncertain = false;
  Json? _labPrincipal;
  Json? _devicePrincipal;
  final Json? expectedDevicePrincipal;
  final String? acceptedAnchor;
  final PublicCrypto crypto;
  ClusterBinding? _humanCluster;
  bool uncertain = false;
  bool notSubmitted = false;
  bool _verified = false, _busy = false;
  int _generation = 0;
  String? _cookie, _csrf;
  Completer<void>? _idle;
  CloudOwnerClient(
    this.profile, {
    CloudOwnerStore? store,
    OwnerTransport? transport,
    DateTime Function()? now,
    this.expectedDevicePrincipal,
    this.acceptedAnchor,
    this.crypto = publicCrypto,
    this.confirmer = const PersonConfirmer(),
  }) : store = store ?? CloudOwnerStore(),
       transport = transport ?? HttpsOwnerTransport(),
       now = now ?? DateTime.now;
  bool get busy => _busy;

  /// True while the system confirmation prompt is up; the screen keeps the session through it.
  bool confirming = false;

  /// Spec 209 FR-034: confirm the person; returns the method used, or null (send nothing).
  Future<String?> confirmPerson(String reason) async {
    confirming = true;
    try {
      return await confirmer.confirm(reason);
    } finally {
      confirming = false;
    }
  }

  bool get identityVerified => _verified;
  bool get openLab => _verified && _labPrincipal != null;

  /// The Border advertised `capabilities.unauthenticatedDeployment` (spec 209 FR-005).
  bool unauthenticatedDeployment = false;

  /// Set when the Border is older than this app (owner decision 2026-12-09).
  String? borderVersionNotice;
  bool get deviceKey => _verified && _devicePrincipal != null;
  bool get _tokenless => openLab || deviceKey;
  bool get namedGroup => _humanCluster != null;
  bool _advertisedAccounts = false, _advertisedWorkspace = false;
  bool _advertisedSso = false, _advertisedResourceAccess = false;
  NativeSsoAttempt? _pendingSso;
  void cancelSso(NativeSsoAttempt attempt) {
    if (identical(_pendingSso, attempt)) {
      _pendingSso = null;
    }
  }

  bool get ssoAvailable =>
      _verified && !_tokenless && _advertisedAccounts && _advertisedSso;
  // Spec 209 BDR-29: current Borders report this in the authenticated session;
  // older ones advertised it publicly in /api/runtime.
  bool get resourceAccess =>
      accountAccess &&
      (_advertisedResourceAccess ||
          session?['resource_authorization'] == true) &&
      principal?['issuer'] == 'local';
  String resourceKey(String subject) => 'resource.${_workspaceKey(subject)}';
  String newDiagnosticReference() => _workspaceNonce();
  Future<Json> resourceCall(String subject, Json command) async {
    if (!resourceAccess || principal?['subject'] != subject) {
      throw const CloudOwnerError('session_required');
    }
    final cookie = _cookie;
    final response = await _request(
      '/api/hud/operator/access',
      method: 'POST',
      body: command,
    );
    if (!resourceAccess ||
        principal?['subject'] != subject ||
        cookie != _cookie) {
      throw const CloudOwnerError('session_required');
    }
    return response.body;
  }

  bool get workspaceAccess => accountAccess && _advertisedWorkspace;
  int get workspaceGeneration => _generation;
  bool Function() workspaceSessionFence(String subject) {
    final cookie = _cookie;
    return () =>
        workspaceAccess &&
        cookie != null &&
        _cookie == cookie &&
        principal?['subject'] == subject;
  }

  final _workspaceDrafts =
      <String, ({String subject, String cookie, Json intent})>{};

  String _workspaceKey(String subject) => namedGroup
      ? 'workspace.${_humanCluster!.pin.clusterId}.${_humanCluster!.pin.generation}.$subject'
      : 'workspace.${profile.key}.$subject';

  Future<List<String>> workspaceReferences(String subject) async {
    final raw = await store.read(_workspaceKey(subject));
    if (raw == null) return [];
    if (_uuid(raw)) return [raw];
    final decoded = jsonDecode(raw);
    if (decoded is! List ||
        decoded.length > 16 ||
        decoded.any((id) => !_uuid(id)) ||
        decoded.toSet().length != decoded.length) {
      throw const CloudOwnerError('invalid_response');
    }
    return decoded.cast<String>();
  }

  Future<void> _settleWorkspace(
    String key,
    String nonce,
    List<String> refs,
  ) async {
    final saved = refs.where((id) => id != nonce).toList();
    await store.write(key, saved.isEmpty ? null : jsonEncode(saved));
    _workspaceDrafts.remove(nonce);
  }

  bool hasWorkspaceDraft(String subject, String nonce) {
    final draft = _workspaceDrafts[nonce];
    return draft != null &&
        draft.subject == subject &&
        draft.cookie == _cookie &&
        workspaceSessionFence(subject)();
  }

  Future<String> checkWorkspace(String subject, String nonce) => _exclusive(
    () async {
      final owns = workspaceSessionFence(subject), key = _workspaceKey(subject);
      if (!owns()) throw const CloudOwnerError('session_required');
      final refs = await workspaceReferences(subject);
      if (!owns() || !refs.contains(nonce)) {
        throw const CloudOwnerError('reference_required');
      }
      final result = await _workspace(subject, {
        'action': 'lookup',
        'nonce': nonce,
      });
      if (!_uuid(result['id'])) throw const CloudOwnerError('invalid_response');
      await _settleWorkspace(key, nonce, refs);
      return result['id'];
    },
  );

  Future<String> retryWorkspace(String subject, String nonce) => _exclusive(
    () async {
      if (!hasWorkspaceDraft(subject, nonce)) {
        throw const CloudOwnerError('reference_required');
      }
      return _submitWorkspace(subject, _workspaceDrafts[nonce]!.intent, nonce);
    },
  );

  Future<String> submitWorkspace(String subject, Json intent) => _exclusive(
    () =>
        _submitWorkspace(subject, Map.unmodifiable(intent), _workspaceNonce()),
  );

  Future<String> _submitWorkspace(
    String subject,
    Json intent,
    String nonce,
  ) async {
    final owns = workspaceSessionFence(subject), key = _workspaceKey(subject);
    if (!owns()) throw const CloudOwnerError('session_required');
    final refs = await workspaceReferences(subject);
    if (!owns()) throw const CloudOwnerError('suspended');
    if (!refs.contains(nonce)) {
      if (refs.length >= 16) throw const CloudOwnerError('reference_required');
      refs.add(nonce);
      await store.write(key, jsonEncode(refs));
    }
    if (!owns()) throw const CloudOwnerError('suspended');
    _workspaceDrafts[nonce] = (
      subject: subject,
      cookie: _cookie!,
      intent: intent,
    );
    Json result;
    try {
      result = await _workspace(subject, {...intent, 'nonce': nonce});
    } on CloudOwnerError catch (e) {
      if (e.notSubmitted) await _settleWorkspace(key, nonce, refs);
      rethrow;
    }
    if (!_uuid(result['id'])) throw const CloudOwnerError('invalid_response');
    await _settleWorkspace(key, nonce, refs);
    return result['id'];
  }

  Future<Json> workspace(String subject, [Json? command]) =>
      _exclusive(() => _workspace(subject, command));

  Future<Json> _workspace(String subject, Json? command) async {
    final owns = workspaceSessionFence(subject);
    if (!owns()) throw const CloudOwnerError('session_required');
    final reply = await _request(
      '/api/hud/workspace',
      method: command == null ? 'GET' : 'POST',
      body: command,
    );
    if (!owns()) throw const CloudOwnerError('suspended');
    return reply.body;
  }

  bool get namedSignIn => _verified && (_advertisedAccounts || namedGroup);
  bool get accountAccess => _advertisedAccounts && authenticated && !_tokenless;
  bool get administrator =>
      accountAccess && principal?['roles']?.single == 'owner';
  bool get operationsReady =>
      !namedGroup && !namedReviewRequired && (_tokenless || authenticated);

  /// Spec 209 D-8: this Border uses named access, so legacy (R14) operations are hidden.
  bool namedReviewRequired = false;
  String get _sessionKey => namedGroup
      ? 'session.${profile.key}.${_humanCluster!.pin.clusterId}.${_humanCluster!.pin.generation}'
      : 'session.${profile.key}';
  int? _authorityEpoch;
  bool _authorityAvailable = true;
  bool get clusterMode => namedGroup || profile.cluster != null;
  ClusterBinding? get clusterBinding => !clusterMode
      ? null
      : transport is VerifiedClusterTransport
      ? (transport as VerifiedClusterTransport).verifiedCluster
      : _humanCluster ?? profile.cluster;
  bool get canPrepare =>
      operationsReady &&
      !busy &&
      (!clusterMode || _authorityAvailable) &&
      reference == null &&
      combinedReference == null;
  String? get authorityMessage => !clusterMode
      ? null
      : !_authorityAvailable
      ? 'Cluster authority is unavailable. Saved operations are preserved.'
      : operation != null && !_currentReviewEpoch(operation!['review'])
      ? 'The leader changed. This review is stale; check the same operation.'
      : 'Cluster authority epoch ${_authorityEpoch ?? profile.cluster!.epoch ?? "unknown"}. Status observations do not grant execution.';
  bool _currentReviewEpoch(dynamic review) =>
      !clusterMode ||
      review is Json &&
          review['cluster'] is Json &&
          review['cluster']['authority_epoch'] ==
              (_authorityEpoch ?? profile.cluster!.epoch);

  void _retainAuthority(Json value) {
    if (!clusterMode) return;
    final authority = value['authority'], cluster = clusterBinding!;
    if (authority is! Json ||
        authority.length != 6 ||
        authority['mode'] != 'cluster' ||
        authority['cluster_id'] != cluster.pin.clusterId ||
        authority['generation'] != cluster.pin.generation ||
        authority['served_by'] != cluster.nodeId ||
        authority['observation_only'] != true ||
        authority['epoch'] != null &&
            (authority['epoch'] is! int || authority['epoch'] < 1)) {
      throw const CloudOwnerError('identity_changed');
    }
    if (_authorityEpoch != null &&
        authority['epoch'] != null &&
        authority['epoch'] < _authorityEpoch) {
      throw const CloudOwnerError('identity_changed');
    }
    _authorityEpoch = authority['epoch'];
    _authorityAvailable = _authorityEpoch != null;
  }

  bool _reviewIdentity(dynamic review) {
    if (review is! Json || review['border'] is! Json) return false;
    if (!clusterMode) {
      return review['border']['installation_id'] == profile.installationId &&
          !review.containsKey('cluster');
    }
    final c = review['cluster'], binding = clusterBinding!;
    if (c is! Json ||
        c.length != 5 ||
        c['cluster_id'] != binding.pin.clusterId ||
        c['generation'] != binding.pin.generation ||
        c['manifest_revision'] is! int ||
        c['manifest_revision'] < 1 ||
        c['manifest_revision'] > binding.pin.revision ||
        c['authority_epoch'] is! int ||
        c['authority_epoch'] < 1) {
      return false;
    }
    return binding.nodes.any(
      (n) =>
          n['node_id'] == c['issuer_node_id'] &&
          n['installation_id'] == review['border']['installation_id'] &&
          n['key_id'] == review['border']['key_id'] &&
          n['identity'] == review['border']['identity'],
    );
  }

  Json? get principal => deviceKey
      ? _devicePrincipal
      : openLab
      ? _labPrincipal
      : session?['principal'];

  static Json? _runtimePrincipal(
    Json runtime, {
    String? installationId,
    Json? expectedDevicePrincipal,
    bool namedGroup = false,
  }) {
    final capabilities = runtime['capabilities'], access = runtime['access'];
    if (!_uuid(runtime['installationId']) ||
        installationId != null && runtime['installationId'] != installationId ||
        runtime['role'] != 'border' ||
        namedGroup && runtime['kind'] != 'openclaw' ||
        capabilities is! Json ||
        capabilities['protectedOperations'] != !namedGroup ||
        capabilities['protectedProfile'] != true ||
        capabilities['protectedProduction'] != true) {
      throw const CloudOwnerError('identity_changed');
    }
    if (namedGroup &&
        expectedDevicePrincipal == null &&
        access is Json &&
        access.length == 1 &&
        access['mode'] == 'named-local') {
      return null;
    }
    if (expectedDevicePrincipal != null) {
      if (!validDevicePrincipal(expectedDevicePrincipal) ||
          access is! Json ||
          access['mode'] != 'device-key' ||
          !validDevicePrincipal(access['principal']) ||
          !_samePrincipal(access['principal'], expectedDevicePrincipal)) {
        throw const CloudOwnerError('identity_changed');
      }
      return Map<String, dynamic>.from(access['principal']);
    }
    // Absent access is the existing protected owner-session contract. Never
    // infer lab access from a failed authentication response or unknown mode.
    if (!runtime.containsKey('access')) return null;
    if (access is! Json ||
        access['mode'] != 'open-lab' ||
        !_principal(access['principal'], lab: true)) {
      throw const CloudOwnerError('identity_changed');
    }
    return Map<String, dynamic>.from(access['principal']);
  }

  void _current(int generation) {
    if (generation != _generation) throw const CloudOwnerError('suspended');
  }

  bool get authenticated =>
      _verified &&
      session != null &&
      (session!['expires_ms'] as int) > now().millisecondsSinceEpoch &&
      _cookie != null &&
      _csrf != null;
  String get _cookieName => '__Host-nc_owner_${profile.installationId}';

  Future<T> _exclusive<T>(Future<T> Function() action) async {
    if (_busy) throw const CloudOwnerError('busy');
    _busy = true;
    _idle = Completer<void>();
    try {
      return await action();
    } finally {
      _busy = false;
      _idle!.complete();
    }
  }

  void _requireAccess() {
    if (!operationsReady) throw const CloudOwnerError('session_required');
  }

  Future<OwnerResponse> _request(
    String path, {
    String method = 'GET',
    Json? body,
    bool bootstrap = false,
    bool discovery = false,
  }) async {
    if (!discovery && !_verified) {
      throw const CloudOwnerError('identity_changed');
    }
    if (namedGroup &&
        !discovery &&
        !(ssoAvailable &&
            const [
              '/api/hud/sso/providers',
              '/api/hud/sso/device',
              '/api/hud/sso/token',
              '/api/hud/sso/link',
            ].contains(path)) &&
        !(path == '/api/hud/workspace' && workspaceAccess) &&
        !(path == '/api/hud/operator/access' && (resourceAccess || accountAccess)) &&
        !['/api/hud/owner/session', '/api/hud/owner/accounts'].contains(path)) {
      throw const CloudOwnerError('request_refused');
    }
    final generation = _generation;
    final headers = <String, String>{
      'Accept': 'application/json',
      'X-NetClaw-Installation': profile.installationId,
      if (clusterMode) 'X-NetClaw-Cluster-ID': clusterBinding!.pin.clusterId,
      if (clusterMode)
        'X-NetClaw-Cluster-Generation': clusterBinding!.pin.generation,
    };
    if (path == '/api/hud/workspace' && workspaceAccess) {
      headers['X-NetClaw-CSRF'] = _csrf!;
    }
    if (method != 'GET') {
      headers['Origin'] = profile.origin;
      headers['Content-Type'] = 'application/json';
      if (bootstrap) {
        headers['X-NetClaw-Owner-Bootstrap'] = '1';
      } else {
        if (!authenticated && !_tokenless) {
          throw const CloudOwnerError('session_required');
        }
        if (!_tokenless) headers['X-NetClaw-CSRF'] = _csrf!;
      }
    }
    if (!_tokenless && !discovery && !bootstrap && _cookie != null) {
      headers['Cookie'] = '$_cookieName=$_cookie';
    }
    final result = await transport.send(
      Uri.parse('${profile.origin}$path'),
      method,
      headers,
      body,
    );
    if (generation != _generation) throw const CloudOwnerError('suspended');
    if (result.status < 200 || result.status >= 300) {
      if (clusterMode &&
          [
            'no_quorum',
            'authority_unavailable',
            'stale_authority',
            'recovery_fenced',
            'node_retired',
          ].contains(result.body['code'])) {
        _authorityAvailable = false;
        throw CloudOwnerError(result.body['code']);
      }
      if (result.status == 401 ||
          result.body['code'] == 'installation_changed') {
        if (_tokenless) {
          _verified = false;
          _labPrincipal = null;
          _devicePrincipal = null;
          catalog = null;
          operation = null;
          combined = null;
          combinedUncertain = combinedReference != null;
          uncertain = reference != null;
          throw CloudOwnerError(
            result.body['code'] == 'installation_changed'
                ? 'identity_changed'
                : 'access_refused',
          );
        }
        session = null;
        _csrf = null;
        _workspaceDrafts.clear();
        _cookie = null;
        await store.write(_sessionKey, null);
        throw CloudOwnerError(
          result.status == 401 ? 'session_required' : 'identity_changed',
        );
      }
      if (method == 'POST' &&
          [
            '/api/hud/operations',
            '/api/hud/operations/combined',
          ].contains(path) &&
          result.body['admission'] == 'not_submitted') {
        throw const CloudOwnerError('not_submitted', notSubmitted: true);
      }
      if (path == '/api/hud/workspace' &&
          result.body['code'] == 'workspace_revision_changed') {
        throw CloudOwnerError(
          'workspace_revision_changed',
          notSubmitted: result.body['admission'] == 'not_submitted',
        );
      }
      if (path == '/api/hud/workspace' &&
          result.body['admission'] == 'not_submitted') {
        throw const CloudOwnerError('workspace_refused', notSubmitted: true);
      }
      if (path == '/api/hud/owner/accounts' &&
          const [
            'last_administrator',
            'credential_self_service_required',
            'account_already_exists',
            'current_password_required',
            'administrator_required',
            'invalid_credential',
          ].contains(result.body['code'])) {
        throw CloudOwnerError(result.body['code']);
      }
      // Spec 209: named mode refuses the legacy path; open-lab execution is opt-in.
      if (const [
        'named_review_required',
        'open_lab_execution_disabled',
        'open_lab_tool_refused',
        'device_unbound',
        'device_reauth_required',
        'invalid_device_ticket',
      ].contains(result.body['code'])) {
        throw CloudOwnerError(result.body['code']);
      }
      throw const CloudOwnerError('request_refused');
    }
    return result;
  }

  void _retainSession(Json value) {
    final principal = value['principal'];
    if (value['authenticated'] != true ||
        value['installation_id'] != profile.installationId ||
        !_token(value['csrf_token']) ||
        value['expires_ms'] is! int ||
        value['expires_ms'] <= now().millisecondsSinceEpoch ||
        principal is! Json ||
        principal['issuer'] != 'local' ||
        !_id(principal['subject']) ||
        principal['display_name'] is! String ||
        principal['roles'] is! List ||
        ![
          '["owner"]',
          '["operator"]',
        ].contains(jsonEncode(principal['roles']))) {
      throw const CloudOwnerError('invalid_response');
    }
    if (value.containsKey('reference_subject') &&
        value['reference_subject'] != principal['subject']) {
      throw const CloudOwnerError('invalid_response');
    }
    _csrf = value['csrf_token'];
    session = {...value}..remove('csrf_token');
  }

  Future<void> _initialize() async {
    final generation = _generation;
    _verified = false;
    _advertisedAccounts = false;
    _advertisedResourceAccess = false;
    _advertisedWorkspace = false;
    _labPrincipal = null;
    _devicePrincipal = null;
    _workspaceDrafts.clear();
    session = null;
    _csrf = null;
    _cookie = null;
    catalog = null;
    operation = null;
    combined = null;
    combinedUncertain = combinedReference != null;
    reference = null;
    notSubmitted = false;
    uncertain = false;
    final runtime = (await _request('/api/runtime', discovery: true)).body;
    final version = borderVersionGate(runtime);
    if (version.clientOutdated) throw const CloudOwnerError('client_outdated');
    borderVersionNotice = version.notice;
    _humanCluster = null;
    if (expectedDevicePrincipal == null) {
      if (runtime['access']?['mode'] == 'named-local') {
        _runtimePrincipal(
          runtime,
          installationId: profile.installationId,
          namedGroup: true,
        );
        if (runtime['cluster'] is! Json || profile.cluster != null) {
          throw const CloudOwnerError('identity_changed');
        }
        _humanCluster = await store.verifyNamedGroup(
          profile,
          runtime['cluster'],
          acceptedAnchor: acceptedAnchor,
          crypto: crypto,
          nowMs: now().millisecondsSinceEpoch,
        );
      } else if (acceptedAnchor != null ||
          runtime.containsKey('cluster') &&
              (runtime['access']?['mode'] != 'open-lab' ||
                  runtime['cluster']?['manifest']?['manifest']?['identity_policy'] !=
                      null) ||
          await store.read('named-node.${profile.key}') != null) {
        throw const CloudOwnerError('identity_changed');
      }
    }
    _current(generation);
    final accessPrincipal = _runtimePrincipal(
      runtime,
      installationId: profile.installationId,
      expectedDevicePrincipal: expectedDevicePrincipal,
      namedGroup: namedGroup,
    );
    if (expectedDevicePrincipal == null) {
      _labPrincipal = accessPrincipal;
    } else {
      _devicePrincipal = accessPrincipal;
    }
    // Spec 209 FR-005: an open-lab Border is shown as unauthenticated.
    unauthenticatedDeployment =
        runtime['capabilities']?['unauthenticatedDeployment'] == true;
    final capability = runtime['capabilities']?['identityAdministration'];
    _advertisedAccounts =
        expectedDevicePrincipal == null &&
        !_tokenless &&
        _labPrincipal == null &&
        (namedGroup ||
            !runtime.containsKey('access') &&
                !runtime.containsKey('cluster')) &&
        capability is Json &&
        capability.length == 1 &&
        capability['schema'] == 1;
    final resource = runtime['capabilities']?['resourceAuthorization'];
    _advertisedResourceAccess =
        resource is Json && resource.length == 1 && resource['schema'] == 1;
    final sso = runtime['capabilities']?['sso'];
    _advertisedSso = sso is Json && sso.length == 1 && sso['schema'] == 1;
    final workspace = runtime['capabilities']?['privateWorkspace'];
    _advertisedWorkspace =
        _advertisedAccounts &&
        workspace is Json &&
        workspace.length == 1 &&
        workspace['schema'] == 1;
    _verified = true;
    if (clusterMode) {
      _authorityEpoch = clusterBinding!.epoch;
      _authorityAvailable = clusterBinding!.available;
    }
    await store.saveProfile(profile);
    _current(generation);
    if (_tokenless) {
      await _loadOwned();
      return;
    }
    await _retryPendingRevoke(generation);
    _current(generation);
    final savedCookie = await store.read(_sessionKey);
    _current(generation);
    _cookie = savedCookie;
    if (_cookie == null) return;
    if (!_token(_cookie)) throw const CloudOwnerError('invalid_cookie');
    _retainSession((await _request('/api/hud/owner/session')).body);
    await _loadOwned();
  }

  Future<void> initialize() => _exclusive(_initialize);
  Future<void> resume() async {
    if (_busy) await _idle!.future;
    await initialize(); // GET only; no automatic prepare, approval or reconcile.
  }

  void suspend() {
    _generation++;
    _verified = false;
    _advertisedAccounts = false;
    _advertisedResourceAccess = false;
    _advertisedWorkspace = false;
    _labPrincipal = null;
    _devicePrincipal = null;
    _workspaceDrafts.clear();
    session = null;
    _csrf = null;
    _cookie = null;
    catalog = null;
    operation = null;
    combined = null;
    combinedUncertain = combinedReference != null;
    notSubmitted = false;
    namedReviewRequired = false;
    reference = null;
    uncertain = false;
  }

  Future<void> login(String ticket, {String? username}) => _exclusive(() async {
    final generation = _generation;
    if (!_verified ||
        _tokenless ||
        namedSignIn && username == null ||
        expectedDevicePrincipal != null ||
        (username == null
            ? !_token(ticket)
            : username.isEmpty || ticket.isEmpty)) {
      throw const CloudOwnerError('session_required');
    }
    final response = await _request(
      '/api/hud/owner/session',
      method: 'POST',
      body: username == null
          ? {'ticket': ticket}
          : {'username': username, 'password': ticket},
      bootstrap: true,
    );
    await _acceptLogin(response, generation);
  });

  Future<void> _acceptLogin(OwnerResponse response, int generation) async {
    if (response.cookies.length != 1) {
      throw const CloudOwnerError('invalid_cookie');
    }
    final cookie = Cookie.fromSetCookieValue(response.cookies.single);
    if (cookie.name != _cookieName ||
        !_token(cookie.value) ||
        !cookie.secure ||
        !cookie.httpOnly ||
        cookie.path != '/' ||
        cookie.domain != null ||
        cookie.sameSite != SameSite.strict) {
      throw const CloudOwnerError('invalid_cookie');
    }
    _pendingSso = null;
    _workspaceDrafts.clear();
    _retainSession(response.body);
    await store.write(_sessionKey, cookie.value);
    _current(generation);
    _cookie = cookie.value;
    await _loadOwned();
  }

  Future<List<Json>> ssoProviders() => _exclusive(() async {
    if (!ssoAvailable || authenticated && session?['sso_provider'] == null) {
      throw const CloudOwnerError('request_refused');
    }
    final rows = (await _request('/api/hud/sso/providers')).body['providers'];
    if (rows is! List ||
        rows.length > 64 ||
        rows.any(
          (p) =>
              p is! Json ||
              p['id'] is! String ||
              !RegExp(r'^[A-Za-z0-9_.-]{1,64}$').hasMatch(p['id']) ||
              p['label'] is! String ||
              p['label'].trim().isEmpty ||
              p['label'].length > 128,
        )) {
      throw const CloudOwnerError('invalid_response');
    }
    return rows.cast<Json>();
  });

  Future<NativeSsoAttempt> startSso(String provider, {bool renew = false}) =>
      _exclusive(() async {
        if (!ssoAvailable ||
            (renew
                ? (!authenticated || session?['sso_provider'] != provider)
                : authenticated)) {
          throw const CloudOwnerError('request_refused');
        }
        _pendingSso = null;
        final attempt = NativeSsoAttempt(
          profile.origin,
          subject: renew ? (principal?['subject']) : null,
        );
        final response = await _request(
          '/api/hud/sso/device',
          method: 'POST',
          bootstrap: !renew,
          body: {
            if (renew) 'renew': true,
            'client': 'mobile',
            'provider': provider,
            'state': attempt.state,
            'challenge': attempt.challenge,
          },
        );
        attempt.acceptStart(response.body, now());
        _pendingSso = attempt;
        return attempt;
      });

  Future<void> finishSso(NativeSsoAttempt attempt, Uri callback) =>
      _exclusive(() async {
        if (!ssoAvailable ||
            (attempt.subject == null
                ? authenticated
                : !authenticated || principal?['subject'] != attempt.subject) ||
            !identical(attempt, _pendingSso) ||
            attempt.origin != profile.origin) {
          throw const CloudOwnerError('request_refused');
        }
        final generation = _generation;
        final body = attempt.redeem(callback, now());
        final response = await _request(
          '/api/hud/sso/token',
          method: 'POST',
          bootstrap: true,
          body: body,
        );
        await _acceptLogin(response, generation);
      });

  /// Spec 209 CLI-08: when the last sign-out was not confirmed by the Border,
  /// the time its server session stays valid (the revocation is retried on
  /// the next connect). Null after a confirmed sign-out.
  DateTime? revocationPendingUntil;

  String get _pendingRevokeKey => 'pending-revoke.${_sessionKey.substring('session.'.length)}';

  /// Always signs this phone out. The CSRF token is never persisted: a retry
  /// re-reads it from the session.
  Future<void> logout() => _exclusive(() async {
    _pendingSso = null;
    if (_tokenless) {
      suspend();
      return;
    }
    final cookie = _cookie, sessionKey = _sessionKey, pendingKey = _pendingRevokeKey;
    final expires = session?['expires_ms'];
    var revoked = cookie == null;
    try {
      if (authenticated) {
        await _request('/api/hud/owner/session', method: 'DELETE', body: {});
        revoked = true;
      }
    } on CloudOwnerError catch (error) {
      if (error.code == 'session_required') revoked = true;
    } catch (_) {
      // Transport failure: keep the revocation to retry.
    } finally {
      suspend();
      await store.write(sessionKey, null);
      if (!revoked && cookie != null) {
        final until = expires is int
            ? expires
            : now().add(const Duration(hours: 12)).millisecondsSinceEpoch;
        await store.write(pendingKey, jsonEncode({'cookie': cookie, 'expires_ms': until}));
        revocationPendingUntil = DateTime.fromMillisecondsSinceEpoch(until);
      } else {
        revocationPendingUntil = null;
      }
    }
  });

  /// Retry a pending revocation with its own cookie. Never touches the saved session.
  Future<void> _retryPendingRevoke(int generation) async {
    final key = _pendingRevokeKey, saved = await store.read(key);
    if (saved == null) return;
    Json? record;
    try {
      record = _map(jsonDecode(saved));
    } catch (_) {}
    final cookie = record?['cookie'], until = record?['expires_ms'];
    if (cookie is! String || !_token(cookie) || until is! int || until <= now().millisecondsSinceEpoch) {
      await store.write(key, null);
      return;
    }
    final headers = <String, String>{
      'Accept': 'application/json',
      'X-NetClaw-Installation': profile.installationId,
      if (clusterMode) 'X-NetClaw-Cluster-ID': clusterBinding!.pin.clusterId,
      if (clusterMode) 'X-NetClaw-Cluster-Generation': clusterBinding!.pin.generation,
      'Cookie': '$_cookieName=$cookie',
    };
    final uri = Uri.parse('${profile.origin}/api/hud/owner/session');
    try {
      final current = await transport.send(uri, 'GET', headers, null);
      _current(generation);
      var done = current.status == 401;
      final csrf = current.body['csrf_token'];
      if (!done && current.status == 200 && csrf is String && _token(csrf)) {
        final deleted = await transport.send(uri, 'DELETE', {
          ...headers,
          'Origin': profile.origin,
          'Content-Type': 'application/json',
          'X-NetClaw-CSRF': csrf,
        }, {});
        _current(generation);
        done = deleted.status == 200 || deleted.status == 401;
      }
      if (done) await store.write(key, null);
    } on CloudOwnerError {
      rethrow;
    } catch (_) {
      // Retried on the next connect until it expires.
    }
  }

  String? get _referenceSubject => session?['reference_subject'] as String?;

  Future<void> _requireAccount(String subject, {required bool admin}) async {
    if (!accountAccess || principal?['subject'] != subject) {
      throw const CloudOwnerError('session_required');
    }
    _retainSession((await _request('/api/hud/owner/session')).body);
    if (principal?['subject'] != subject || admin && !administrator) {
      throw const CloudOwnerError('access_refused');
    }
  }

  // ---- Spec 209 FR-003 / CLI-04: phones bound to the signed-in account ------------------

  Future<Json> _deviceAccess(Json body) => _exclusive(() async {
    if (!accountAccess) throw const CloudOwnerError('session_required');
    return (await _request('/api/hud/operator/access', method: 'POST', body: body)).body;
  });

  /// A single-use code (60 s) that binds a phone to this account.
  Future<({String ticket, DateTime expires})> deviceBindTicket() async {
    final body = await _deviceAccess({'action': 'device_bind_ticket'});
    final ticket = body['ticket'], expires = body['expires_ms'];
    if (ticket is! String || ticket.isEmpty || ticket.length > 128 || expires is! int) {
      throw const CloudOwnerError('invalid_response');
    }
    return (ticket: ticket, expires: DateTime.fromMillisecondsSinceEpoch(expires));
  }

  Future<List<Json>> boundDevices() async {
    final rows = (await _deviceAccess({'action': 'device_list'}))['devices'];
    if (rows is! List || rows.length > 64) throw const CloudOwnerError('invalid_response');
    return [
      for (final row in rows)
        if (row is Json && row['member_id'] is String && row['bound_ms'] is int)
          {'member_id': row['member_id'], 'bound_ms': row['bound_ms']}
        else
          throw const CloudOwnerError('invalid_response'),
    ];
  }

  Future<void> revokeDevice(String memberId) async {
    final body = await _deviceAccess({'action': 'device_revoke', 'member_id': memberId});
    if (body['revoked'] != true) throw const CloudOwnerError('invalid_response');
  }

  Future<List<Json>> listAccounts(String subject) => _exclusive(() async {
    await _requireAccount(subject, admin: true);
    final data = (await _request('/api/hud/owner/accounts')).body;
    final rows = data['accounts'];
    if (rows is! List ||
        rows.length > 256 ||
        rows.any(
          (a) =>
              a is! Json ||
              a.length != 5 ||
              !_id(a['subject']) ||
              a['name'] is! String ||
              !RegExp(r'^[a-z][a-z0-9._-]{0,63}$').hasMatch(a['name']) ||
              a['display_name'] is! String ||
              a['display_name'].runes.length > 200 ||
              a['admin'] is! bool ||
              a['disabled'] is! bool,
        )) {
      throw const CloudOwnerError('invalid_response');
    }
    return rows.cast<Json>();
  });

  Future<void> changeAccount(
    String subject,
    Json change, {
    String? targetSubject,
  }) => _exclusive(() async {
    await _requireAccount(
      subject,
      admin: change['action'] != 'change-password',
    );
    final linking = const ['link', 'unlink'].contains(change['action']);
    if (linking && !ssoAvailable) {
      throw const CloudOwnerError('request_refused');
    }
    final result = await _request(
      linking ? '/api/hud/sso/link' : '/api/hud/owner/accounts',
      method: 'POST',
      body: change,
    );
    if (result.body['updated'] != true) {
      throw const CloudOwnerError('invalid_response');
    }
    if (change['action'] == 'change-password' ||
        targetSubject == subject && change['action'] != 'enable') {
      final key = _sessionKey;
      suspend();
      await store.write(key, null);
    }
  });

  Future<void> _loadOwned() async {
    if (namedGroup) return;
    final generation = _generation;
    _requireAccess();
    final saved = await store.reference(profile, subject: _referenceSubject);
    _current(generation);
    reference = saved;
    notSubmitted = reference?['not_submitted'] == true;
    uncertain = reference != null && !notSubmitted;
    try {
      catalog = (await _request('/api/hud/operations/catalog')).body;
      namedReviewRequired = false;
    } on CloudOwnerError catch (error) {
      // Spec 209 D-8: named mode has no legacy path. Existing rows stay readable.
      if (error.code != 'named_review_required') rethrow;
      namedReviewRequired = true;
      catalog = null;
      if (reference != null && !notSubmitted) await _status();
      return;
    }
    if (clusterMode) {
      _retainAuthority(catalog!);
      if (jsonEncode(catalog!['capabilities']) != '["cluster_execution_v2"]') {
        throw const CloudOwnerError('invalid_response');
      }
    }
    if (!_id(catalog!['revision']) || catalog!['members'] is! List) {
      catalog = null;
      throw const CloudOwnerError('invalid_response');
    }
    try {
      final members = catalog!['members'] as List;
      if (members.length > 64) throw const CloudOwnerError('invalid_response');
      for (final entry in members) {
        final member = _map(entry);
        if (member['member'] is! Json ||
            member['member']['member_id'] is! String ||
            member['model_profiles'] is! List ||
            member['tools'] is! List ||
            (member['model_profiles'] as List).length > 64 ||
            (member['tools'] as List).length > 64) {
          throw const CloudOwnerError('invalid_response');
        }
        for (final model in member['model_profiles']) {
          if (model is! Json || !_id(model['profile_id'])) {
            throw const CloudOwnerError('invalid_response');
          }
        }
        for (final tool in member['tools']) {
          if (tool is! Json ||
              ![
                'pyats_run_show_command',
                'netbox_get_object_by_id',
                'subnet_calculator',
                'subnet_calculator_v6',
              ].contains(tool['tool']) ||
              tool['arguments'] is! Json) {
            throw const CloudOwnerError('invalid_response');
          }
        }
      }
    } catch (_) {
      catalog = null;
      throw const CloudOwnerError('invalid_response');
    }
    if (reference != null && !notSubmitted) await _status();
    final savedCombined = await _readCombinedReference();
    _current(generation);
    _requireAccess();
    combinedReference = savedCombined;
    combinedUncertain =
        combinedReference != null &&
        combinedReference!['not_submitted'] != true;
    if (combinedReference != null &&
        combinedReference!['not_submitted'] != true) {
      await _combinedStatus();
    }
  }

  Future<void> _retainOperation(
    Json value, {
    bool allowHistorical = false,
  }) async {
    final generation = _generation;
    _requireAccess();
    final ref = reference;
    final review = value['review'];
    _retainAuthority(value);
    if (clusterMode && value['result_reference'] != null) {
      final result = value['result_reference'];
      if (result is! Json ||
          result.length != 6 ||
          !_digest(result['digest']) ||
          !_uuid(result['receipt_id']) ||
          !_uuid(result['artifact_id']) ||
          result['artifact_id'] != value['operation_id'] ||
          result['member'] is! Json ||
          utf8.decode(clusterCanonical(result['member'])) !=
              utf8.decode(clusterCanonical(review?['member'])) ||
          !['succeeded', 'failed', 'refused'].contains(result['outcome']) ||
          !['not_started', 'finished'].contains(result['effect_status']) ||
          result['outcome'] == 'succeeded' &&
              result['effect_status'] != 'finished') {
        throw const CloudOwnerError('invalid_response');
      }
    }
    if (ref == null ||
        !_id(value['operation_id']) ||
        value['client_nonce'] != ref['client_nonce'] ||
        ref['operation_id'] != null &&
            value['operation_id'] != ref['operation_id'] ||
        value['revision'] is! int ||
        value['revision'] < 0 ||
        !_digest(value['review_digest']) ||
        review is! Json ||
        review['border'] is! Json ||
        !_reviewIdentity(review) ||
        review['principal'] is! Json ||
        !(_samePrincipal(review['principal'], principal) ||
            openLab &&
                allowHistorical &&
                _principal(review['principal'], lab: false)) ||
        [
          'member',
          'model_profile',
          'tool_call',
          'limits',
        ].any((key) => review[key] is! Json) ||
        value['allowed_actions'] is! List) {
      throw const CloudOwnerError('invalid_response');
    }
    final next = <String, dynamic>{
      'client_nonce': value['client_nonce'],
      'operation_id': value['operation_id'],
      if (ref['decision_sent'] == true) 'decision_sent': true,
    };
    await store.saveReference(profile, next, subject: _referenceSubject);
    _current(generation);
    _requireAccess();
    reference = next;
    operation = value;
    uncertain = false;
    notSubmitted = false;
  }

  Future<void> prepare(
    int memberIndex,
    int modelIndex,
    int toolIndex,
  ) => _exclusive(() async {
    final generation = _generation;
    _requireAccess();
    if (clusterMode && !_authorityAvailable) {
      throw const CloudOwnerError('authority_unavailable');
    }
    if (combinedReference != null ||
        reference != null ||
        await store.reference(profile, subject: _referenceSubject) != null) {
      throw const CloudOwnerError('reference_required');
    }
    _current(generation);
    final member = _map((catalog?['members'] as List)[memberIndex]);
    final model = _map((member['model_profiles'] as List)[modelIndex]);
    final tool = _map((member['tools'] as List)[toolIndex]);
    final nonce = base64Url
        .encode(List.generate(32, (_) => Random.secure().nextInt(256)))
        .replaceAll('=', '');
    final ref = <String, dynamic>{'client_nonce': nonce};
    await store.saveReference(
      profile,
      ref,
      subject: _referenceSubject,
    ); // Fail before sending if persistence fails.
    _current(generation);
    reference = ref;
    operation = null;
    combined = null;
    combinedUncertain = combinedReference != null;
    uncertain = true;
    notSubmitted = false;
    try {
      await _retainOperation(
        (await _request(
          '/api/hud/operations',
          method: 'POST',
          body: {
            'client_nonce': nonce,
            'catalog_revision': catalog!['revision'],
            'member_id': member['member']['member_id'],
            'model_profile_id': model['profile_id'],
            'tool': tool['tool'],
            'arguments': tool['arguments'],
          },
        )).body,
      );
    } on CloudOwnerError catch (error) {
      if (error.notSubmitted) {
        final proven = <String, dynamic>{...ref, 'not_submitted': true};
        await store.saveReference(profile, proven, subject: _referenceSubject);
        _current(generation);
        reference = proven;
        notSubmitted = true;
        uncertain = false;
      }
      rethrow;
    }
  });

  Future<void> _status() async {
    _requireAccess();
    final ref = reference;
    if (ref == null) throw const CloudOwnerError('reference_required');
    if (ref['not_submitted'] == true) {
      throw const CloudOwnerError('not_submitted', notSubmitted: true);
    }
    uncertain = true;
    final suffix = ref['operation_id'] != null
        ? '/${Uri.encodeComponent(ref['operation_id'])}'
        : '?client_nonce=${Uri.encodeQueryComponent(ref['client_nonce'])}';
    await _retainOperation(
      (await _request('/api/hud/operations$suffix')).body,
      allowHistorical: true,
    );
  }

  Future<void> status() => _exclusive(_status);
  bool canDecide(String decision) {
    final op = operation,
        expiry = operation?['review']?['limits']?['expires_at_ms'];
    return operationsReady &&
        (!clusterMode ||
            _authorityAvailable && _currentReviewEpoch(op?['review'])) &&
        !busy &&
        !uncertain &&
        reference?['decision_sent'] != true &&
        op != null &&
        _samePrincipal(op['review']?['principal'], principal) &&
        ['approve', 'deny'].contains(decision) &&
        (op['allowed_actions'] as List).contains(decision) &&
        (decision != 'approve' ||
            expiry is int && expiry > now().millisecondsSinceEpoch);
  }

  Future<void> decide(
    String decision, {
    required int revision,
    required String reviewDigest,
    String? confirmationMethod,
  }) async {
    if (!canDecide(decision) ||
        operation!['revision'] != revision ||
        operation!['review_digest'] != reviewDigest) {
      throw const CloudOwnerError('review_unavailable');
    }
    await _exclusive(() async {
      final generation = _generation;
      final marked = <String, dynamic>{...reference!, 'decision_sent': true};
      await store.saveReference(profile, marked, subject: _referenceSubject);
      _current(generation);
      reference = marked;
      uncertain = true;
      await _retainOperation(
        (await _request(
          '/api/hud/operations/${Uri.encodeComponent(reference!['operation_id'])}/decision',
          method: 'POST',
          body: {
            'revision': revision,
            'review_digest': reviewDigest,
            'decision': decision,
            'confirmation_method': ?confirmationMethod,
          },
        )).body,
      );
    });
  }

  Future<void> reconcile() => _exclusive(() async {
    _requireAccess();
    if (reference?['operation_id'] == null) {
      throw const CloudOwnerError('reference_required');
    }
    uncertain = true;
    await _retainOperation(
      (await _request(
        '/api/hud/operations/${Uri.encodeComponent(reference!['operation_id'])}/reconcile',
        method: 'POST',
        body: {},
      )).body,
      allowHistorical: true,
    );
  });

  bool get canRemove {
    final op = operation;
    if (uncertain || busy) return false;
    if (notSubmitted &&
        reference?['not_submitted'] == true &&
        reference?['operation_id'] == null) {
      return true;
    }
    if (op == null || op['reconciliation_required'] != false) return false;
    if (['refused', 'denied', 'revoked'].contains(op['state']) &&
        op['attempt_count'] == 0 &&
        op['may_have_executed'] == false &&
        op['result'] == null) {
      return true;
    }
    return ['completed', 'failed', 'cancelled'].contains(op['state']) &&
        op['result']?['verified'] == true &&
        op['result']?['durable_ack'] == true &&
        op['result']?['ack_delivery_pending'] == false;
  }

  Future<void> removeResolvedReference() async {
    if (!canRemove) throw const CloudOwnerError('reference_required');
    await _exclusive(() async {
      await store.saveReference(profile, null, subject: _referenceSubject);
      reference = null;
      operation = null;
      combined = null;
      combinedUncertain = combinedReference != null;
      uncertain = false;
      notSubmitted = false;
    });
  }

  String get _combinedKey {
    _requireAccess();
    return 'combined.${profile.key}.${principal!['issuer']}.${principal!['subject']}';
  }

  Json _validCombinedReference(dynamic value) {
    final ref = _map(value);
    if (!_id(ref['client_nonce']) ||
        ref.keys.any(
          (k) => ![
            'client_nonce',
            'parent_id',
            'children',
            'cancel_sent',
            'not_submitted',
          ].contains(k),
        ) ||
        ref.containsKey('parent_id') && !_id(ref['parent_id']) ||
        ref.containsKey('cancel_sent') &&
            (ref['cancel_sent'] != true || ref['parent_id'] == null) ||
        ref.containsKey('not_submitted') &&
            (ref['not_submitted'] != true ||
                ref['parent_id'] != null ||
                ref['children'] != null ||
                ref['cancel_sent'] != null)) {
      throw const CloudOwnerError('storage_invalid');
    }
    final children = ref['children'];
    if (ref['parent_id'] != null && children == null ||
        children != null &&
            (ref['parent_id'] == null ||
                children is! List ||
                children.length != 2 ||
                children.any(
                  (c) =>
                      c is! Json ||
                      !_id(c['operation_id']) ||
                      c.keys.any(
                        (k) => !['operation_id', 'decision_sent'].contains(k),
                      ) ||
                      c.containsKey('decision_sent') &&
                          c['decision_sent'] != true,
                ) ||
                children[0]['operation_id'] == children[1]['operation_id'])) {
      throw const CloudOwnerError('storage_invalid');
    }
    return ref;
  }

  Future<Json?> _readCombinedReference() async {
    final raw = await store.read(_combinedKey);
    if (raw == null) return null;
    if (raw.length > 2048) throw const CloudOwnerError('storage_invalid');
    try {
      return _validCombinedReference(jsonDecode(raw));
    } catch (_) {
      throw const CloudOwnerError('storage_invalid');
    }
  }

  Future<void> _saveCombinedReference(Json value) async {
    final generation = _generation,
        ref = _validCombinedReference(value),
        old = combinedReference;
    if (old != null &&
        (old['client_nonce'] != ref['client_nonce'] ||
            old['parent_id'] != null && old['parent_id'] != ref['parent_id'] ||
            old['cancel_sent'] == true && ref['cancel_sent'] != true ||
            old['children'] is List &&
                [0, 1].any(
                  (i) =>
                      old['children'][i]['operation_id'] !=
                          ref['children']?[i]['operation_id'] ||
                      old['children'][i]['decision_sent'] == true &&
                          ref['children'][i]['decision_sent'] != true,
                ))) {
      throw const CloudOwnerError('identity_changed');
    }
    await store.write(_combinedKey, jsonEncode(ref));
    _current(generation);
    _requireAccess();
    combinedReference = ref;
  }

  Map<int, List<Json>> combinedChoices() {
    final choices = <int, List<Json>>{4: [], 6: []};
    if (catalog?['capabilities'] is! List ||
        !(catalog!['capabilities'] as List).contains(
          'calculator_combined_v1',
        )) {
      return choices;
    }
    for (final member in catalog!['members']) {
      for (final family in [4, 6]) {
        for (final model in member['model_profiles']) {
          if (model['profile_id'] != 'ollama-cpu-ipv$family' ||
              model['provider'] != 'ollama' ||
              !_id(model['profile_revision'])) {
            continue;
          }
          for (final tool in member['tools']) {
            if (tool['tool'] !=
                    (family == 4
                        ? 'subnet_calculator'
                        : 'subnet_calculator_v6') ||
                tool['arguments'] is! Json ||
                tool['arguments'].length != 1 ||
                tool['arguments']['cidr'] is! String ||
                (tool['arguments']['cidr'] as String).length > 100) {
              continue;
            }
            choices[family]!.add({
              'family': family,
              'member_id': member['member']['member_id'],
              'profile_revision': model['profile_revision'],
              'cidr': tool['arguments']['cidr'],
            });
            if (choices[family]!.length > 100) {
              throw const CloudOwnerError('invalid_response');
            }
          }
        }
      }
    }
    return choices;
  }

  Future<void> _retainCombined(Json value) async {
    _requireAccess();
    final ref = combinedReference, children = value['children'];
    if (ref == null ||
        value['schemaVersion'] != 1 ||
        !_id(value['parent_id']) ||
        value['client_nonce'] != ref['client_nonce'] ||
        ref['parent_id'] != null && ref['parent_id'] != value['parent_id'] ||
        value['expires_at_ms'] is! int ||
        ![
          'awaiting_decisions',
          'running',
          'complete',
          'partial',
          'failed',
          'cancelled',
          'unknown',
        ].contains(value['state']) ||
        children is! List ||
        children.length != 2) {
      throw const CloudOwnerError('invalid_response');
    }
    for (final i in [0, 1]) {
      final c = _map(children[i]), r = c['review'];
      if (c['index'] != i ||
          c['family'] != [4, 6][i] ||
          !_id(c['operation_id']) ||
          !_id(c['client_nonce']) ||
          ref['children'] != null &&
              ref['children'][i]['operation_id'] != c['operation_id'] ||
          c['revision'] is! int ||
          !_digest(c['review_digest']) ||
          r is! Json ||
          r['border']?['installation_id'] != profile.installationId ||
          !_samePrincipal(r['principal'], principal) ||
          [
            'member',
            'model_profile',
            'tool_call',
            'limits',
          ].any((k) => r[k] is! Json) ||
          c['allowed_actions'] is! List) {
        throw const CloudOwnerError('identity_changed');
      }
    }
    if (children[0]['operation_id'] == children[1]['operation_id']) {
      throw const CloudOwnerError('invalid_response');
    }
    await _saveCombinedReference({
      ...ref,
      'parent_id': value['parent_id'],
      'children': [
        for (final i in [0, 1])
          {
            'operation_id': children[i]['operation_id'],
            if (ref['children']?[i]['decision_sent'] == true)
              'decision_sent': true,
          },
      ],
    });
    combined = value;
    combinedUncertain = false;
  }

  Future<void> prepareCombined(List<Json> children) => _exclusive(() async {
    _requireAccess();
    final generation = _generation;
    if (reference != null ||
        combinedReference != null ||
        await _readCombinedReference() != null) {
      throw const CloudOwnerError('reference_required');
    }
    _current(generation);
    final choices = combinedChoices();
    if (children.length != 2 ||
        [0, 1].any(
          (i) =>
              children[i]['family'] != [4, 6][i] ||
              !choices[[4, 6][i]]!.any(
                (v) =>
                    v.length == children[i].length &&
                    v.keys.every((k) => v[k] == children[i][k]),
              ),
        )) {
      throw const CloudOwnerError('review_unavailable');
    }
    final nonce = base64Url
        .encode(List.generate(32, (_) => Random.secure().nextInt(256)))
        .replaceAll('=', '');
    final ref = <String, dynamic>{'client_nonce': nonce};
    await _saveCombinedReference(ref);
    combinedUncertain = true;
    try {
      await _retainCombined(
        (await _request(
          '/api/hud/operations/combined',
          method: 'POST',
          body: {'client_nonce': nonce, 'children': children},
        )).body,
      );
    } on CloudOwnerError catch (error) {
      if (error.notSubmitted) {
        await _saveCombinedReference({...ref, 'not_submitted': true});
        combinedUncertain = false;
      }
      rethrow;
    }
  });

  Future<void> _combinedStatus() async {
    _requireAccess();
    final ref = combinedReference;
    if (ref == null || ref['not_submitted'] == true) {
      throw const CloudOwnerError('reference_required');
    }
    combinedUncertain = true;
    final suffix = ref['parent_id'] != null
        ? '/${Uri.encodeComponent(ref['parent_id'])}'
        : '?client_nonce=${Uri.encodeQueryComponent(ref['client_nonce'])}';
    await _retainCombined(
      (await _request('/api/hud/operations/combined$suffix')).body,
    );
  }

  Future<void> combinedStatus() => _exclusive(_combinedStatus);

  bool canDecideCombined(int index, String decision) {
    if (![0, 1].contains(index) ||
        !operationsReady ||
        busy ||
        combinedUncertain ||
        combined == null ||
        combinedReference?['cancel_sent'] == true ||
        combinedReference?['children']?[index]['decision_sent'] == true) {
      return false;
    }
    final c = combined!['children'][index],
        expiry = c['review']['limits']['expires_at_ms'];
    return c['state'] == 'review_pending' &&
        ['approve', 'deny'].contains(decision) &&
        (c['allowed_actions'] as List).contains(decision) &&
        (decision != 'approve' ||
            expiry is int &&
                expiry > now().millisecondsSinceEpoch &&
                combined!['expires_at_ms'] > now().millisecondsSinceEpoch);
  }

  Future<void> decideCombined(
    int index,
    String decision, {
    required int revision,
    required String reviewDigest,
    String? confirmationMethod,
  }) async {
    if (!canDecideCombined(index, decision)) {
      throw const CloudOwnerError('review_unavailable');
    }
    await _exclusive(() async {
      await _combinedStatus();
      final c = combined!['children'][index];
      if (c['revision'] != revision ||
          c['review_digest'] != reviewDigest ||
          !(c['allowed_actions'] as List).contains(decision) ||
          combinedReference!['children'][index]['decision_sent'] == true ||
          combinedReference!['cancel_sent'] == true ||
          c['state'] != 'review_pending' ||
          decision == 'approve' &&
              (c['review']['limits']['expires_at_ms'] <=
                      now().millisecondsSinceEpoch ||
                  combined!['expires_at_ms'] <= now().millisecondsSinceEpoch)) {
        throw const CloudOwnerError('review_unavailable');
      }
      final marked = _map(jsonDecode(jsonEncode(combinedReference)));
      marked['children'][index]['decision_sent'] = true;
      await _saveCombinedReference(marked);
      combinedUncertain = true;
      await _request(
        '/api/hud/operations/${Uri.encodeComponent(c['operation_id'])}/decision',
        method: 'POST',
        body: {
          'revision': revision,
          'review_digest': reviewDigest,
          'decision': decision,
          'confirmation_method': ?confirmationMethod,
        },
      );
      await _combinedStatus();
    });
  }

  Future<void> cancelCombined() => _exclusive(() async {
    final ref = combinedReference;
    if (ref?['parent_id'] == null || ref?['cancel_sent'] == true) {
      throw const CloudOwnerError('reference_required');
    }
    await _saveCombinedReference({...ref!, 'cancel_sent': true});
    combinedUncertain = true;
    await _request(
      '/api/hud/operations/combined/${Uri.encodeComponent(ref['parent_id'])}/cancel',
      method: 'POST',
      body: {},
    );
    await _combinedStatus();
  });
  bool get canRemoveCombined =>
      !busy &&
      !combinedUncertain &&
      combinedReference != null &&
      (combinedReference!['not_submitted'] == true ||
          combined != null &&
              [
                'complete',
                'partial',
                'failed',
                'cancelled',
              ].contains(combined!['state']) &&
              (combined!['children'] as List).every(
                (c) =>
                    c['reconciliation_required'] == false &&
                    (c['may_have_executed'] != true ||
                        c['result']?['verified'] == true &&
                            c['result']?['durable_ack'] == true &&
                            c['result']?['ack_delivery_pending'] == false),
              ));
  Future<void> removeCombinedReference() async {
    if (!canRemoveCombined) throw const CloudOwnerError('reference_required');
    await _exclusive(() async {
      await store.write(_combinedKey, null);
      combinedReference = null;
      combined = null;
      combinedUncertain = false;
    });
  }
}
