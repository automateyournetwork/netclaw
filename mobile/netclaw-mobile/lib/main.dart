import 'dart:io';
import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

import 'cloud/owner_client.dart' show clearCloudSessions;
import 'ncfed/remove_device.dart';
import 'ncfed/app_lock.dart';
import 'ncfed/approval_client.dart';
// ignore: unused_import
import 'ncfed/ask_border_headless.dart';
import 'ncfed/background_refresh.dart';
// ignore: unused_import
import 'ncfed/border_health_headless.dart';
import 'ncfed/badge_lifecycle.dart';
import 'ncfed/capability_registration.dart';
import 'ncfed/capture_client.dart';
import 'catclaw/catclaw_client.dart';
import 'catclaw/catclaw_screen.dart';
import 'ncfed/person_confirmation.dart';
import 'ncfed/conversation_store.dart';
import 'ncfed/dashboard_data.dart';
import 'ncfed/device_deep_link.dart';
import 'ncfed/device_heartbeat.dart';
import 'ncfed/edge_ask_client.dart';
import 'ncfed/edge_client.dart';
import 'ncfed/edge_identity.dart';
import 'ncfed/endpoint_recovery.dart';
import 'ncfed/enrollment_qr_payload.dart';
import 'ncfed/enrollment_store.dart';
import 'ncfed/haptics.dart';
import 'ncfed/heartbeat.dart';
import 'ncfed/ask_live_activity.dart';
import 'ncfed/live_activity.dart';
import 'ncfed/widget_data.dart';
import 'ncfed/local_notifications.dart';
import 'ncfed/message_feed.dart';
import 'ncfed/notification_deep_link.dart';
import 'ncfed/pending_approval_store.dart';
// ignore: unused_import
import 'ncfed/pending_approvals_headless.dart';
import 'ncfed/push_message_ingest.dart';
import 'ncfed/push_registration.dart';
import 'ncfed/reconnect_supervisor.dart';
import 'ncfed/theme_preference.dart';
import 'ncfed/turn_reconciler.dart';
import 'ncfed/watch_relay.dart';
import 'screens/approvals_screen.dart';
import 'screens/capture_screen.dart';
import 'screens/chat_screen.dart';
import 'screens/cloud_owner_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/device_scan_screen.dart';
import 'screens/enrollment_screen.dart';
import 'screens/endpoint_recovery_screen.dart';
import 'screens/protected_device_screen.dart';
import 'ncfed/push_signature.dart';
import 'screens/feed_screen.dart';
import 'screens/onboarding_explainer_screen.dart';
import 'screens/settings_screen.dart';
import 'theme.dart';

/// Referenced only so [backgroundRefreshMain] (103/US3) stays part of the
/// compiled program's import graph -- native code invokes it by name via a
/// headless `FlutterEngine.run(withEntrypoint:)` when iOS grants a
/// `BGAppRefreshTask` window, never through a Dart call site. See
/// ncfed/background_refresh.dart.
final backgroundRefreshEntryPointKeepAlive = backgroundRefreshMain;

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  NetClawMobileApp.themeMode.value = await ThemePreference().load();
  runApp(const NetClawMobileApp());
}

/// 115/FR-008-FR-010: [themeMode] is the single app-wide source of truth for
/// the operator's Light/Dark/System choice. A static `ValueNotifier` (rather
/// than threading a constructor parameter through every intermediate widget
/// down to the Settings screen) since this app has no existing
/// Provider/Riverpod/Bloc dependency to build on (research.md R6) -- loaded
/// once from [ThemePreference] before the first frame (so there's no flash
/// of the wrong appearance), and updated directly by the Settings screen so
/// the whole app re-themes immediately, with no restart needed.
class NetClawMobileApp extends StatelessWidget {
  static final themeMode = ValueNotifier<ThemeMode>(ThemeMode.system);

  const NetClawMobileApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<ThemeMode>(
      valueListenable: themeMode,
      builder: (context, mode, _) => MaterialApp(
        title: 'NetClaw Mobile',
        debugShowCheckedModeBanner: false,
        theme: netclawTheme,
        darkTheme: netclawDarkTheme,
        themeMode: mode,
        home: AppLockGate(child: EnrollmentGate()),
      ),
    );
  }
}

enum _LockState { loading, locked, covered, unlocked }

/// 109/US4: gates ALL app content (both the enrollment flow and the
/// enrolled HomeShell) behind Face ID when the operator has turned the
/// Settings toggle on. A no-op wrapper when the preference is off/unset --
/// which every existing test and every device that never opts in continues
/// to see (FR-008's first acceptance scenario).
class AppLockGate extends StatefulWidget {
  final Widget child;

  /// Injectable so tests never touch the real secure-storage platform
  /// channel (109/research.md R4).
  final AppLockPreference? appLockPreference;

  /// Injectable so tests never touch the real biometric platform channel —
  /// mirrors `approval_confirmation.dart`'s own `authenticate` parameter.
  final Future<bool> Function(String reason)? authenticate;

  const AppLockGate({super.key, required this.child, this.appLockPreference, this.authenticate});

  @override
  State<AppLockGate> createState() => _AppLockGateState();
}

class _AppLockGateState extends State<AppLockGate> with WidgetsBindingObserver {
  late final AppLockPreference _pref = widget.appLockPreference ?? AppLockPreference();
  _LockState _state = _LockState.loading;
  bool _enabled = false;
  Duration _gracePeriod = defaultGracePeriod;
  // Volatile, deliberately never persisted (data-model.md) -- a killed and
  // relaunched process is always a cold start, which already requires auth
  // regardless of any grace period.
  DateTime? _lastForegroundedAt;
  bool _authenticating = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> _load() async {
    final enabled = await _pref.isEnabled();
    final gracePeriod = await _pref.gracePeriod();
    if (!mounted) return;
    setState(() {
      _enabled = enabled;
      _gracePeriod = gracePeriod;
      _state = enabled ? _LockState.locked : _LockState.unlocked;
    });
    if (enabled) _attemptUnlock();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!_enabled) return;
    switch (state) {
      // FR-009's own gotcha: cover content BEFORE backgrounding (inactive
      // fires first, ahead of the OS app-switcher snapshot), not after.
      case AppLifecycleState.inactive:
      case AppLifecycleState.paused:
      case AppLifecycleState.hidden:
        if (mounted && _state == _LockState.unlocked) {
          setState(() => _state = _LockState.covered);
        }
      case AppLifecycleState.resumed:
        if (_state == _LockState.covered) {
          if (requiresReauth(
              now: DateTime.now(), lastForegroundedAt: _lastForegroundedAt, gracePeriod: _gracePeriod)) {
            setState(() => _state = _LockState.locked);
            _attemptUnlock();
          } else {
            // Within the grace period -- no re-prompt (FR-009), and this
            // counts as fresh presence, so the window effectively renews.
            _lastForegroundedAt = DateTime.now();
            setState(() => _state = _LockState.unlocked);
          }
        }
      case AppLifecycleState.detached:
        break;
    }
  }

  Future<void> _attemptUnlock() async {
    if (_authenticating) return; // FR-010: never a second concurrent prompt
    _authenticating = true;
    final ok = await authenticateForAppLock('Unlock NetClaw', authenticate: widget.authenticate);
    _authenticating = false;
    if (!mounted) return;
    if (ok) {
      _lastForegroundedAt = DateTime.now();
      setState(() => _state = _LockState.unlocked);
    }
    // Failed/cancelled: FR-009's Acceptance Scenario 6 -- the lock screen
    // remains, no app content is ever exposed. The operator can retry via
    // the lock screen's own button (below).
  }

  @override
  Widget build(BuildContext context) {
    switch (_state) {
      case _LockState.loading:
        return const Scaffold(body: Center(child: CircularProgressIndicator()));
      case _LockState.locked:
        return Scaffold(
          body: Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.lock_outline, size: 48),
                const SizedBox(height: 16),
                const Text('NetClaw is locked'),
                const SizedBox(height: 16),
                ElevatedButton(onPressed: _attemptUnlock, child: const Text('Unlock')),
              ],
            ),
          ),
        );
      case _LockState.covered:
        // Deliberately blank -- this is what the OS app-switcher snapshot
        // captures, so it must not leak any app content (FR-009's gotcha).
        return const Scaffold(body: SizedBox.expand());
      case _LockState.unlocked:
        return widget.child;
    }
  }
}

/// Shows the enrollment flow first time through; on every later launch,
/// reconnects using the persisted enrollment instead (068 polish) — without
/// this, every cold start generated a fresh `memberId` and re-showed the QR
/// scanner, federating a brand-new edge member on every single launch
/// rather than reconnecting as the same one.
class EnrollmentGate extends StatefulWidget {
  /// Injectable so tests never touch the real `path_provider` platform
  /// channel (mirrors `VoiceTranscription`/`ReconnectSupervisor`'s existing
  /// injectable-function-with-production-default pattern).
  final Future<Directory> Function() documentsDirectory;

  /// Injectable for the same reason (105/FR-002 test coverage) — a test
  /// exercising the "already enrolled" branch must never let a real
  /// `EdgeClient.reconnect()` attempt an actual network connection, which
  /// would leak a live async operation past the test's own lifetime.
  final Future<EdgeClient> Function(
    EnrollmentQrPayload payload, {
    required String memberId,
    required String keyFingerprint,
    required EdgeIdentity identity,
  }) reconnect;

  /// Injectable so tests never touch the real haptic platform channel
  /// (109/research.md R4).
  final Haptics haptics;

  /// Native qualification feeds a decoded QR through the production callback.
  /// An ordinary app launch always uses the camera scanner.
  final EnrollmentScannerBuilder? scannerBuilder;
  final bool recoverConnection;

  EnrollmentGate({
    super.key,
    this.documentsDirectory = getApplicationDocumentsDirectory,
    this.reconnect = EdgeClient.reconnect,
    this.scannerBuilder,
    this.recoverConnection = false,
    Haptics? haptics,
  }) : haptics = haptics ?? Haptics();

  @override
  State<EnrollmentGate> createState() => _EnrollmentGateState();
}

enum _GateState { loading, reconnecting, reconnectFailed, needsEnrollment }

class _EnrollmentGateState extends State<EnrollmentGate> {
  static const _identity = EdgeIdentity();
  final String _newMemberId = 'risk/${DateTime.now().millisecondsSinceEpoch}';
  EnrollmentStore? _store;
  StoredEnrollment? _retained;
  _GateState _state = _GateState.loading;
  // 105/US1: NOT persisted -- deliberately an "unenrolled-state" screen, not
  // a "seen once, never again" one (spec.md's own edge case). Resets to
  // false on every fresh launch/widget construction; only survives within
  // this same running session so re-showing it after e.g. cancelling out of
  // the QR scanner doesn't happen without a full relaunch.
  bool _explainerDismissed = false;
  late bool _showEndpointRecovery = widget.recoverConnection;
  String? _reconnectError;
  int _loadGeneration = 0;

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    final generation = ++_loadGeneration;
    bool current() => mounted && generation == _loadGeneration;
    final dir = await widget.documentsDirectory();
    final store = EnrollmentStore(dir);
    final stored = await store.load();
    if (!current()) return;
    _store = store;
    _retained = stored;
    if (stored == null) {
      setState(() => _state = _GateState.needsEnrollment);
      return;
    }
    if (_showEndpointRecovery) {
      setState(() => _state = _GateState.reconnectFailed);
      return;
    }
    setState(() => _state = _GateState.reconnecting);
    EdgeClient? connectedClient;
    try {
      final client = await widget.reconnect(
        stored.toPayload(),
        memberId: stored.memberId,
        keyFingerprint: stored.keyFingerprint,
        identity: _identity,
      );
      connectedClient = client;
      if (!current()) {
        await client.close();
        return;
      }
      if (stored.protectedOrigin != null &&
          client.protectedDevice?.origin != stored.protectedOrigin) {
        throw const FormatException('Protected Border origin changed');
      }
      final confirmed = StoredEnrollment(
        memberId: stored.memberId,
        keyFingerprint: stored.keyFingerprint,
        borderHost: stored.borderHost,
        borderPort: stored.borderPort,
        clawDomain: stored.clawDomain,
        wsPath: stored.wsPath,
        installationId: stored.installationId,
        deviceSubject: client.protectedDevice?.principal['subject'] as String?,
        endpointRevision: stored.endpointRevision,
        protectedOrigin: client.protectedDevice?.origin,
        clusterPin: client.clusterBinding?.pin,
        clusterNodeId: client.clusterBinding?.nodeId,
        clusterDescriptor: client.clusterBinding?.descriptor,
        enrollmentGeneration: client.protectedDevice?.enrollmentGeneration,
      );
      await store.replaceEndpoint(stored, confirmed, isCurrent: current);
      if (!mounted || generation != _loadGeneration) {
        await client.close();
        return;
      }
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => _enrolledHome(client, confirmed)),
      );
    } catch (e) {
      await connectedClient?.close();
      if (current()) {
        // Plausibly transient (timeout, connection_error, a dropped TLS
        // handshake, DNS failure) -- keep the persisted enrollment intact
        // so a later launch can still reconnect as the same device.
        setState(() {
          _reconnectError = recoveryFailureMessage(e);
          _state = _GateState.reconnectFailed;
        });
      }
    }
  }

  Widget _enrolledHome(EdgeClient client, StoredEnrollment? stored) {
    if (client.protectedDevice != null) {
      if (stored == null) {
        throw StateError('Protected enrollment was not retained');
      }
      return ProtectedDeviceScreen(
        edge: client,
        enrollment: stored,
        enrollmentStore: _store,
      );
    }
    return HomeShell(client: client, stored: stored, enrollmentStore: _store);
  }

  @override
  Widget build(BuildContext context) {
    if (_showEndpointRecovery && _retained != null && _store != null) {
      return EndpointRecoveryScreen(
        store: _store!,
        enrollment: _retained!,
        reconnect: widget.reconnect,
        onReconnect: () {
          _showEndpointRecovery = false;
          setState(() => _state = _GateState.reconnecting);
          _init();
        },
      );
    }
    if (_state == _GateState.needsEnrollment) {
      if (!_explainerDismissed) {
        return OnboardingExplainerScreen(
          onContinue: () => setState(() => _explainerDismissed = true),
        );
      }
      return EnrollmentScreen(
        memberId: _newMemberId,
        identity: _identity,
        store: _store,
        onRecoverPending: _init,
        scannerBuilder: widget.scannerBuilder,
        onEnrolled: (client, payload) async {
          final navigator = Navigator.of(
            context,
          ); // captured before the async gap below
          final stored = await _store!.load();
          if (!mounted) { await client.close(); return; }
          widget.haptics.enrollmentSucceeded();
          navigator.pushReplacement(
            MaterialPageRoute(builder: (_) => _enrolledHome(client, stored)),
          );
        },
      );
    }
    if (_state == _GateState.reconnectFailed) {
      return Scaffold(
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  _reconnectError ??
                      'Your enrollment and operation references are still saved.',
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 20),
                FilledButton(
                  onPressed: () {
                    setState(() => _state = _GateState.reconnecting);
                    _init();
                  },
                  child: const Text('Retry'),
                ),
                const SizedBox(height: 8),
                if (_retained != null && !_retained!.pending)
                  TextButton(
                    onPressed: () =>
                        setState(() => _showEndpointRecovery = true),
                    child: const Text('Change connection port'),
                  ),
                if (_retained == null)
                  TextButton(
                    onPressed: () =>
                        setState(() => _state = _GateState.needsEnrollment),
                    child: const Text('Enter enrollment details instead'),
                  ),
                if (_retained?.protected != true && _retained?.pending != true)
                  TextButton(
                    onPressed: () => Navigator.of(context).push(
                      MaterialPageRoute(
                        builder: (_) => const CloudOwnerScreen(),
                      ),
                    ),
                    child: const Text('Connect as cloud Border owner'),
                  ),
              ],
            ),
          ),
        ),
      );
    }
    return const Scaffold(body: Center(child: CircularProgressIndicator()));
  }
}

/// Chat + Feed + Approvals + Settings tabs, once enrolled and connected
/// (feature 066/067/068). `stored` is null only when the fingerprint wasn't
/// returned on enroll (defensive; shouldn't happen in practice) — in that
/// case reconnect/push simply aren't available for this session, same as
/// today's behavior, rather than crashing.
class HomeShell extends StatefulWidget {
  final EdgeClient client;
  final StoredEnrollment? stored;
  final EnrollmentStore? enrollmentStore;

  const HomeShell({
    super.key,
    required this.client,
    this.stored,
    this.enrollmentStore,
  });

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  late final BadgeLifecycleObserver _badgeLifecycleObserver =
      BadgeLifecycleObserver(_recomputeBadge);
  int _tab = 0;
  bool _connected = true;
  MessageFeedStore? _feedStore;
  EdgeAskClient? _askClient;
  ConversationStore? _conversationStore;
  ApprovalClient? _approvalClient;
  CapabilityRegistration? _capabilities;
  DeviceDeepLinkListener? _deepLinkListener;
  ReconnectSupervisor<void>? _reconnectSupervisor;
  DateTime? _highlightPushedAt;
  String? _highlightTaskId;
  int _unreadFeed = 0;
  PushStatus _pushStatus = PushStatus.unknown;
  LocalNotifications? _localNotifications;
  bool _localNotificationsPermissionDenied = false;
  NotificationDeepLink? _notificationDeepLink;
  StreamSubscription<RemoteMessage>? _foregroundPushSubscription;

  /// Spec 211 F-022: verifies Border-signed push data before it can reach the
  /// feed, the approvals or a notification deep link. Null until this
  /// enrollment's member id is known.
  PushVerifier? _pushVerifier;

  /// Pins the push-signing key the Border just sent in its authenticated
  /// in2n/enroll or in2n/hello reply. An older Border sends none, and pushes
  /// from it then stay generic notices.
  Future<void> _rememberPushSigningKey() async {
    final verifier = _pushVerifier;
    final key = PushSigningKey.fromBorder(widget.client.border);
    if (verifier == null || key == null) return;
    try {
      await verifier.trust.remember(key);
    } catch (e) {
      debugPrint('push signing key not stored: $e');
    }
  }

  @override
  void initState() {
    super.initState();
    final pushMember = widget.stored?.memberId ?? widget.client.clusterMemberId;
    if (pushMember != null) {
      _pushVerifier = PushVerifier(PushTrustStore(pushMember));
      unawaited(_rememberPushSigningKey());
    }
    WidgetsBinding.instance.addObserver(_badgeLifecycleObserver);
    getApplicationDocumentsDirectory().then((dir) async {
      if (!mounted) return;
      final feedStore = MessageFeedStore(dir);
      final conversationStore = ConversationStore(dir);
      final askClient = EdgeAskClient(widget.client, store: conversationStore);
      final approvalClient = ApprovalClient(widget.client);
      // Own these before the first await so disposal cannot miss them.
      _askClient = askClient;
      _approvalClient = approvalClient;
      // 103/US3: an approval may have arrived and been ACKed to the Border
      // during a headless BGAppRefreshTask window, where no live
      // ApprovalClient existed to hold it in memory -- PendingApprovalStore
      // is the durable holding pen for exactly that case. Drained once, here,
      // before anything else might reasonably act on approvals.
      PendingApprovalStore(dir).loadAndClear().then((pending) {
        for (final params in pending) {
          approvalClient.receiveApproval(params);
        }
      });
      final capabilities = CapabilityRegistration(widget.client);
      // 099/FR-017/FR-018: reacts to the SAME `currentPending` stream
      // regardless of which surface changed it -- in-app buttons,
      // notification actions (confirmAndResolve), and the watch (which
      // resolves through this exact ApprovalClient too, via WatchRelay) --
      // so the Live Activity starts/ends correctly no matter which one
      // acted. Aggregate, not per-approval: shows the first pending one.
      final liveActivity = LiveActivity();
      // 113/US2/FR-003: whatever approval id(s) drop out of the pending set
      // between one emission and the next were resolved (through ANY
      // surface -- in-app, notification, or watch) -- tell the activity so
      // it reflects that and dismisses, instead of only ever calling the
      // blunt `end()` when the whole list happens to empty out.
      var previousPendingIds = <int>{};
      approvalClient.pending.listen((pending) {
        final currentIds = pending.map((p) => p.approvalId).toSet();
        for (final resolvedId in previousPendingIds.difference(currentIds)) {
          liveActivity.update(approvalId: resolvedId, status: 'resolved');
        }
        previousPendingIds = currentIds;
        mirrorPendingCount(pending.length); // 114/FR-001
        if (pending.isNotEmpty) {
          liveActivity.start(approvalId: pending.first.approvalId, targetName: pending.first.targetName);
        } else {
          liveActivity.end();
        }
      });
      // 113/US3: the in-flight query Live Activity's full lifecycle, wired
      // here (not inside chat_screen.dart) for the same reason the approval
      // listener above is -- it must keep working while Chat isn't mounted.
      wireAskLiveActivity(store: conversationStore, askClient: askClient, liveActivity: liveActivity);

      // 073: real local notifications while the app process is alive,
      // distinct from feature 066's credential-blocked remote FCM/APNs path
      // below (_tryRegisterPush). Constructed (not yet initialize()'d) before
      // wireMessageFeed/wireHeartbeat/CaptureClient below, which only need the
      // object to exist -- see the race-window note on that block.
      final localNotifications = LocalNotifications();

      // 103/BORDER-FINDINGS: `_listen()` starts dispatching inbound
      // Border-initiated calls (n2n/edge/message, n2n/edge/heartbeat, capture
      // requests) the instant `widget.client` connects -- which already
      // happened, at latest, when `EnrollmentGate` handed us this client.
      // `EdgeClient._onMessage` silently drops any call with no registered
      // handler (no error reply), so the Border-side caller just times out
      // with no client-visible symptom. A live Border trace caught exactly
      // this: a queued-replay push arrived 86ms after a fresh handshake and
      // got no reply for the full 30s timeout, on a connection that had only
      // just been authenticated -- not a suspended/backgrounded app. The
      // previous code registered these handlers only after `await
      // localNotifications.initialize()` and `await
      // localNotifications.requestPermission()` below, the second of which
      // can block on a real user-facing permission dialog and so is
      // effectively unbounded. Moved up here, before either await, so the
      // race window shrinks to the sub-millisecond gap between this line and
      // the object constructions just above it.
      wireMessageFeed(
        widget.client,
        feedStore,
        onApproval: (params) {
          approvalClient.receiveApproval(params);
          final approval = approvalClient.currentPending
              .where((a) => a.approvalId == params['approval_id'])
              .toList();
          if (approval.isNotEmpty) {
            localNotifications.postApprovalNotification(
              identifier: approval.single.approvalId.toString(),
              targetName: approval.single.targetName,
              requestingAgent: approval.single.requestingAgent,
            );
          }
        },
        onMessage: (message) {
          // 103/US4: persisted regardless of `mounted` -- this durable-store
          // write is what the watch relay reads from, not a UI update, and
          // must not be skipped just because the app happens to be
          // backgrounded when a heartbeat lands.
          if (looksLikeDeviceHeartbeat(message)) {
            final status = DeviceHeartbeatStatus.fromMessage(message);
            DeviceHeartbeatStore(dir).save(status);
            mirrorHealth(status); // 114/FR-001
          }
          // Spec 107/US1: the feed just gained a message, so a notification tap
          // still waiting for one may now be satisfiable. This is the signal that
          // makes the pending-intent approach work without polling — replay lands
          // seconds after a cold-start tap, and this is where that arrival is
          // already observed. Late-bound through the field on purpose:
          // `wireMessageFeed` is deliberately registered before the deep link is
          // constructed (see the race comment above), so this must not capture a
          // local that does not exist yet.
          _notificationDeepLink?.messageArrived();
          if (!mounted) return;
          // Don't badge the tab the operator is already looking at.
          if (_tab != 2) { // Feed (099/FR-012: shifted by Dashboard at index 0)
            setState(() => _unreadFeed++);
            localNotifications.postFeedNotification(
              identifier: message.pushedAt.toIso8601String(),
              preview: message.contentType == MessageContentType.text
                  ? message.content
                  : 'New ${message.contentType.name} message',
              badgeCount: combinedBadgeCount(
                unreadFeed: feedStore.unreadCount,
                unreadChat: conversationStore.unreadCount,
              ),
            );
          }
          _recomputeBadge();
        },
      );
      wireHeartbeat(widget.client);
      CaptureClient(
        askClient: askClient,
        capture: (type) => CaptureScreen.capture(context, type),
      ).wire(widget.client);
      // feature 072: answers Apple Watch companion-app requests using these
      // SAME instances -- the watch has no connection of its own (FR-011).
      // Registered before `await capabilities.register()` below: that's a
      // network round trip to the Border, and the watch relay must not wait
      // on it -- a slow/hung Border registration must not leave the watch's
      // native side waiting on a Dart handler that was never wired up.
      final watchRelay = WatchRelay(
          approvalClient: approvalClient,
          askClient: askClient,
          feedStore: feedStore,
          conversationStore: conversationStore,
          heartbeatStore: DeviceHeartbeatStore(dir));
      const MethodChannel('ca.automateyournetwork.netclaw/watch_relay')
          .setMethodCallHandler((call) => watchRelay.handle(
                call.method,
                (call.arguments as Map?)?.cast<String, dynamic>() ?? {},
              ));

      final notificationDeepLink = NotificationDeepLink(
        store: feedStore,
        conversationStore: conversationStore,
        openMessage: (message) {
          if (!mounted) return;
          setState(() {
            _tab = 2; // Feed (099/FR-012: shifted by Dashboard at index 0)
            _highlightPushedAt = message.pushedAt;
          });
        },
        openChatTurn: (turn) {
          if (!mounted) return;
          setState(() {
            _tab = 1; // Chat (099/FR-012: shifted by Dashboard at index 0)
            _highlightTaskId = turn.taskId;
          });
        },
        // Spec 107/FR-003: the tapped message never turned up within the bound.
        // Land the operator on the Feed rather than leaving them wherever the app
        // happened to open — they tapped a notification about a message, so the
        // feed is the least surprising place to be, and spec 106 means the
        // message will appear there whenever it does arrive.
        onOpenTimedOut: () {
          if (!mounted) return;
          setState(() => _tab = 2); // Feed
        },
      );
      notificationDeepLink.verifier = _pushVerifier;
      _notificationDeepLink = notificationDeepLink;
      await localNotifications.initialize(
        onResponse: (response) => mounted ? handleNotificationResponse(
          response,
          approvalClient: approvalClient,
          deepLink: notificationDeepLink,
        ) : Future<void>.value(),
      );
      if (!mounted) return;
      final permissionGranted = await localNotifications.requestPermission();
      if (mounted) {
        setState(() {
          _localNotifications = localNotifications;
          _notificationDeepLink = notificationDeepLink;
          _localNotificationsPermissionDenied = !permissionGranted;
        });
      }

      conversationStore.onCompleted = (turn) {
        if (!mounted) return;
        if (_tab != 1) { // Chat (099/FR-012: shifted by Dashboard at index 0)
          localNotifications.postChatNotification(
            identifier: turn.taskId,
            preview: turn.answerText ?? 'Answer ready.',
            badgeCount: combinedBadgeCount(
              unreadFeed: feedStore.unreadCount,
              unreadChat: conversationStore.unreadCount,
            ),
          );
        }
        _recomputeBadge();
      };

      if (!mounted) return;
      await capabilities.register();
      if (!mounted) return;
      setState(() {
        _feedStore = feedStore;
        _askClient = askClient;
        _conversationStore = conversationStore;
        _approvalClient = approvalClient;
        _capabilities = capabilities;
      });
      // T022: a cold-start-from-link and a foreground-tap both land on
      // ChatScreen with the auto-submitted request visible.
      _deepLinkListener = DeviceDeepLinkListener(
        handler: DeviceDeepLinkHandler(askClient),
        onSubmitted: (taskId, text) async {
          await conversationStore.addPending(taskId, text);
          if (mounted) setState(() => _tab = 1); // Chat (099/FR-012: shifted by Dashboard at index 0)
        },
        // 113/FR-001: the pending-approval Live Activity's Approve/Deny
        // buttons open this exact link (research.md R2) -- foregrounds to
        // Approvals only, never resolves anything itself.
        onOpenApprovals: () {
          if (mounted) _selectTab(3);
        },
        // 113/FR-008: the in-flight query Live Activity's tap target
        // (research.md R3) -- mirrors NotificationDeepLink's own
        // openChatTurn wiring above exactly.
        onOpenChatTask: (taskId) {
          if (!mounted) return;
          final turn = findTurnForIdentifier(conversationStore.turns, taskId);
          if (turn == null) return;
          setState(() {
            _tab = 1; // Chat (099/FR-012: shifted by Dashboard at index 0)
            _highlightTaskId = turn.taskId;
          });
        },
        // 114/US2: a health-related widget tap (research.md R3).
        onOpenDashboard: () {
          if (mounted) _selectTab(0);
        },
        // 114/US3: the Control Center control's tap target (research.md
        // R2) -- opens Chat with no specific turn highlighted.
        onOpenChat: () {
          if (mounted) _selectTab(1);
        },
        // Spec 209 CLI-02: a link from outside the app never runs a turn by itself.
        confirmDeviceRequest: (deviceId) async {
          if (!mounted) return false;
          return await _confirm(
            'Ask the Border about $deviceId?',
            'A link asked NetClaw to check the status of $deviceId. Nothing is sent unless you choose Ask.',
            'Ask',
          );
        },
      );
      _deepLinkListener!.start();
      _wireReconnect();
      _tryRegisterPush();
      // 099/FR-001: reconcile the OS badge to the true unread count on cold
      // launch too, not just on the reactive arrival/acknowledge triggers
      // above -- otherwise a badge left stale by a push delivered while the
      // app was fully closed never self-corrects until the next new arrival.
      _recomputeBadge();
    });
  }

  /// Combined badge (073/FR-008): unacknowledged Feed + unacknowledged Chat,
  /// recomputed on every new arrival (here) and every acknowledge/delete
  /// (wired alongside those actions once built) so it never drifts stale.
  Future<void> _recomputeBadge() async {
    final feedStore = _feedStore;
    final conversationStore = _conversationStore;
    final notifications = _localNotifications;
    if (feedStore == null || conversationStore == null || notifications == null) return;
    await notifications.setBadgeCount(
      combinedBadgeCount(
        unreadFeed: feedStore.unreadCount,
        unreadChat: conversationStore.unreadCount,
      ),
    );
    mirrorUnreadCount(feedStore.unreadCount); // 114/FR-001
  }

  /// Auto-redials on a dropped connection (068 polish, ports 066's
  /// `ReconnectSupervisor` from a tested-in-isolation class into the actual
  /// running app) — reuses the SAME `EdgeClient` object via
  /// `reconnectInPlace`, so nothing built above (askClient, feedStore's
  /// wiring, capture/approval handlers) needs to be rebuilt after a drop.
  void _wireReconnect() {
    final stored = widget.stored;
    if (stored == null) return; // no persisted identity to redial with
    final supervisor = ReconnectSupervisor<void>(
      dial: () => widget.client.reconnectInPlace(
        stored.toPayload(),
        memberId: stored.memberId,
        keyFingerprint: stored.keyFingerprint,
      ),
      onConnected: (_) {
        debugPrint('[edge-diag] reconnected ${DateTime.now().toIso8601String()}');
        if (mounted) setState(() => _connected = true);
        unawaited(_rememberPushSigningKey()); // spec 211 F-022
        // A reconnect is the moment to collect anything that finished while we
        // were away: `ask_result` is best-effort and is simply not sent when no
        // channel is live, and the Border never re-pushes spontaneously.
        _reconcileAfterReconnect();
      },
      // Revoked mid-session: the pinned identity is gone and no amount of
      // retrying brings it back. Retain the enrollment and operation references
      // and show the refusal; recovery never enrolls another identity.
      onUnrecoverable: _handleRevoked,
      onDiscardedConnection: (_) => widget.client.close(),
      initiallyConnected: true,
    );
    widget.client.onDisconnected = () {
      debugPrint('[edge-diag] disconnected ${DateTime.now().toIso8601String()}');
      supervisor.notifyDisconnected();
      if (mounted) setState(() => _connected = false);
    };
    supervisor.run(); // permanent retry loop; stopped in dispose()
    _reconnectSupervisor = supervisor;
  }

  /// Best-effort FCM/APNs token registration (066 US3) — safe to attempt
  /// with no real Firebase project configured: any failure here just means the
  /// push-notification fallback isn't available, never something that blocks
  /// or crashes the rest of the app.
  ///
  /// Notification-tap deep-linking (T032) is wired here too, and only on the
  /// success path — `NotificationDeepLink` calls into `FirebaseMessaging`,
  /// which throws if `initializeApp` didn't succeed.
  ///
  /// The outcome is recorded in [_pushStatus] rather than discarded. This used
  /// to be one bare `catch` that logged everything at the same level, so a
  /// genuinely broken push setup looked exactly like an unconfigured build —
  /// and since the app works fine without push, nobody would notice.
  Future<void> _tryRegisterPush() async {
    PushStatus status;
    try {
      await Firebase.initializeApp();
      status = await PushRegistration(widget.client).registerCurrentToken();
      if (status == PushStatus.registered) {
        await _wireNotificationDeepLink();
        _wireForegroundPushIngest();
      }
    } catch (e, stack) {
      status = classifyPushError(e);
      if (status == PushStatus.failed) {
        // Configured but broken: a real defect, not an expected absence.
        FlutterError.reportError(FlutterErrorDetails(
          exception: e,
          stack: stack,
          library: 'netclaw push',
          context: ErrorDescription('registering for push notifications'),
        ));
      } else {
        debugPrint('push disabled: no Firebase project in this build ($e)');
      }
    }
    if (mounted) setState(() => _pushStatus = status);
  }

  /// Tapping a delivered REMOTE push (or cold-starting from one) jumps to the
  /// Feed tab with the referenced message scrolled into view and
  /// highlighted. Reuses the SAME `NotificationDeepLink` instance the local
  /// notification handler already uses (073) — `.wire()` just adds the
  /// Firebase remote-tap listener on top of it, rather than constructing a
  /// second, parallel dispatcher.
  Future<void> _wireNotificationDeepLink() async {
    await _notificationDeepLink?.wire();
  }

  /// Spec 107/US2: record a pushed message straight from its payload, so it is
  /// readable without waiting for — or even having — a live channel.
  ///
  /// The sender has always included the full content beside the banner; nothing
  /// consumed it until now, which is why a push to a disconnected device drew a
  /// notification and left the feed empty.
  ///
  /// Safe only because [MessageFeedStore.append] deduplicates: this message will
  /// also arrive over the live channel when the Border replays it, and without
  /// dedup the operator would see two of everything.
  ///
  /// Foreground only, deliberately. Background execution for a data-carrying push
  /// is at the OS's discretion on both platforms, so treating it as a delivery
  /// guarantee would reintroduce the silent-loss class spec 106 removed. Spec 106's
  /// queue-and-replay stays the guarantee; this is an acceleration of it, and a
  /// push that arrives while backgrounded still lands in the feed via replay.
  void _wireForegroundPushIngest() {
    final store = _feedStore;
    if (store == null) return;
    _foregroundPushSubscription?.cancel();
    _foregroundPushSubscription = FirebaseMessaging.onMessage.listen((remote) async {
      if (!mounted) return;
      final outcome = await ingestPushPayload(
        remote.data,
        store: store,
        verifier: _pushVerifier,
        onApproval: (params) => _approvalClient?.receiveApproval(params),
        onMessage: (_) {
          _notificationDeepLink?.messageArrived();
          if (!mounted) return;
          if (_tab != 2) setState(() => _unreadFeed++);
          _recomputeBadge();
        },
      );
      if (outcome == PushIngestOutcome.rejected) {
        // Not fatal: the Border still replays it over the live channel.
        debugPrint('push payload not usable; awaiting replay instead');
      } else if (outcome == PushIngestOutcome.unverified) {
        // Spec 211 F-022: an unsigned push (older Border) is only a hint. Its
        // content is never shown; the live channel replays the real message.
        if (!mounted) return;
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(const SnackBar(
          content: Text('New activity on your Border. It appears here once NetClaw syncs.'),
        ));
      } else if (outcome == PushIngestOutcome.refused) {
        debugPrint('push payload refused: Border signature did not verify');
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(_badgeLifecycleObserver);
    _reconnectSupervisor?.stop();
    _deepLinkListener?.dispose();
    _notificationDeepLink?.dispose();
    _foregroundPushSubscription?.cancel();
    const MethodChannel('ca.automateyournetwork.netclaw/watch_relay').setMethodCallHandler(null);
    unawaited(widget.client.close().catchError((Object error) {
      debugPrint('edge client close failed: $error');
    }));
    _askClient?.dispose();
    _approvalClient?.dispose();
    super.dispose();
  }

  /// The single tab-switch-plus-mark-read implementation, shared by the
  /// bottom navigation AND the Dashboard's Unread/Pending tap-through
  /// (109/US7, research.md R7) -- one place, so both callers agree on what
  /// "opening Feed" means by construction, not by two implementations kept
  /// in sync by hand.
  void _selectTab(int index) => setState(() {
        _tab = index;
        // Opening the Feed is what marks it read; clear the badge and the
        // one-shot notification highlight together. Indices shifted by one
        // (099/FR-012) now that Dashboard occupies index 0.
        if (index == 2) {
          _unreadFeed = 0;
          _highlightPushedAt = null;
        }
        if (index == 1) _highlightTaskId = null;
      });

  /// Edge Border (CatClaw) only: a stored enrollment from a QR flagged `catclaw` (or a Border whose /api/runtime says so).
  bool get _isCatClaw => widget.stored?.catclaw == true && widget.stored?.edgeOrigin != null;

  Future<void> _openCatClaw() async {
    final stored = widget.stored;
    if (stored == null || stored.edgeOrigin == null) return;
    final client = CatClawClient(
      origin: stored.edgeOrigin!,
      memberId: stored.memberId,
      sign: const EdgeIdentity().sign,
    );
    final profile = await client.profile(storedFlag: true);
    if (!mounted) return;
    await Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => CatClawScreen(
        client: client,
        profile: profile,
        borderName: stored.hostName ?? 'CatClaw',
        // Turning red posts a local notification while the app is running. Delivery while the app is closed needs a
        // Border-side push on the colour change (designed, not built: see docs/EDGE-MOBILE.md).
        notify: (title, body) => _localNotifications?.postFeedNotification(
          identifier: 'catclaw-red-${DateTime.now().millisecondsSinceEpoch}',
          preview: '$title: $body',
          badgeCount: _unreadFeed,
        ),
        // Anything that changes the switch: the same fresh biometric/passcode confirmation approvals use.
        confirm: () async => await const PersonConfirmer().confirm('Allow changes to the switch from this phone') != null,
      ),
    ));
  }

  Future<void> _scanDevice() async {
    if (_askClient == null || _conversationStore == null) return;
    await Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => DeviceScanScreen(
        handler: DeviceDeepLinkHandler(_askClient!),
        onSubmitted: (taskId) {
          Navigator.of(context).pop();
        },
      ),
    ));
  }

  // 099/FR-012: Dashboard is index 0, the default landing tab -- everything
  // else shifted one slot right of what it was before this feature.
  static const _titles = ['Dashboard', 'Chat', 'Feed', 'Approvals', 'Settings'];

  @override
  Widget build(BuildContext context) {
    if (_feedStore == null ||
        _askClient == null ||
        _conversationStore == null ||
        _approvalClient == null ||
        _capabilities == null) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    final pages = [
      DashboardScreen(
        snapshot: buildDashboardSnapshot(
                border: widget.client.border,
          connected: _connected,
          stored: widget.stored,
          feedStore: _feedStore,
          conversationStore: _conversationStore,
          approvalClient: _approvalClient,
        ),
        onOpenFeed: () => _selectTab(2),
        onOpenChat: () => _selectTab(1),
        onOpenApprovals: () => _selectTab(3),
      ),
      ChatScreen(
        askClient: _askClient!,
        store: _conversationStore!,
        highlightTaskId: _highlightTaskId,
        onChanged: _recomputeBadge,
      ),
      FeedScreen(
        store: _feedStore!,
        highlightPushedAt: _highlightPushedAt,
        onChanged: _recomputeBadge,
      ),
      ApprovalsScreen(approvalClient: _approvalClient!),
      SettingsScreen(
        capabilities: _capabilities!,
        pushStatus: _pushStatus,
        localNotificationsPermissionDenied: _localNotificationsPermissionDenied,
        onRemoveDevice: _handleRemoveDevice,
        onRecoverConnection: widget.stored == null ? null : _recoverConnection,
      ),
    ];
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_tab]),
        actions: [
          if (!_connected)
            const Padding(
              padding: EdgeInsets.symmetric(horizontal: 12),
              child: Center(
                child: SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
              ),
            ),
          if (_isCatClaw)
            IconButton(tooltip: 'CatClaw', icon: const Icon(Icons.pets), onPressed: _openCatClaw),
          IconButton(icon: const Icon(Icons.qr_code_scanner), onPressed: _scanDevice),
          IconButton(tooltip: 'Cloud Border owner', icon: const Icon(Icons.cloud_outlined),
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const CloudOwnerScreen()))),
          _buildOverflowMenu(),
        ],
      ),
      // IndexedStack, not `pages[_tab]`. Indexing keeps only the selected page
      // in the tree, so switching tabs DISPOSES the previous page's State —
      // which reset the chat's scroll position (and re-ran its load + stale-turn
      // reconciliation) every single time you came back to it. IndexedStack
      // keeps all four mounted and just changes which is painted.
      body: IndexedStack(index: _tab, children: pages),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: _selectTab,
        destinations: [
          const NavigationDestination(icon: Icon(Icons.dashboard_outlined), label: 'Dashboard'),
          const NavigationDestination(icon: Icon(Icons.chat), label: 'Chat'),
          NavigationDestination(
            // Without this the operator has no way to know a Border push
            // arrived — messages land silently in the Feed while they sit on
            // Chat. Observed with a real tester: a push delivered successfully
            // and went unnoticed entirely.
            icon: Badge(
              isLabelVisible: _unreadFeed > 0,
              label: Text('$_unreadFeed'),
              child: const Icon(Icons.notifications),
            ),
            label: 'Feed',
          ),
          const NavigationDestination(icon: Icon(Icons.verified_user), label: 'Approvals'),
          const NavigationDestination(icon: Icon(Icons.settings), label: 'Settings'),
        ],
      ),
    );
  }

  /// Pull in the outcome of any turn that finished while this device was
  /// disconnected. Driven by the reconnect supervisor rather than by widget
  /// construction, so it keeps working now that IndexedStack keeps every tab
  /// mounted for the lifetime of the session.
  Future<void> _reconcileAfterReconnect() async {
    final askClient = _askClient;
    final store = _conversationStore;
    if (askClient == null || store == null) return; // not wired up yet
    await reconcileStaleTurns(askClient, store,
        onChanged: () { if (mounted) setState(() {}); });
  }

  /// Preserve the refused identity and its operation references. Returning to
  /// the gate displays the authenticated refusal without another enrollment.
  Future<void> _handleRevoked() async {
    _reconnectSupervisor?.stop();
    await widget.client.close();
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      // 109/FR-009: re-wrapped in AppLockGate, not a bare EnrollmentGate --
      // otherwise a device with app-lock enabled would be left unprotected
      // for the rest of the session after a Border-initiated revocation.
      MaterialPageRoute(
        builder: (_) => AppLockGate(
          child: EnrollmentGate(
            documentsDirectory: widget.enrollmentStore == null
                ? getApplicationDocumentsDirectory
                : () async => widget.enrollmentStore!.directory,
          ),
        ),
      ),
    );
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text(
          'This Border refused the device key. Saved enrollment and operations are preserved.',
        ),
        duration: Duration(seconds: 6),
      ),
    );
  }

  Future<void> _recoverConnection() async {
    _reconnectSupervisor?.stop();
    widget.client.onDisconnected = null;
    await widget.client.close();
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(
        builder: (_) => AppLockGate(
          child: EnrollmentGate(
            recoverConnection: true,
            documentsDirectory: widget.enrollmentStore == null
                ? getApplicationDocumentsDirectory
                : () async => widget.enrollmentStore!.directory,
          ),
        ),
      ),
    );
  }

  /// 105/US2/FR-005/FR-006: the operator-initiated counterpart to
  /// retained-revocation path above: explicit removal clears enrollment,
  /// triggered from Settings and entirely local
  /// (no Border round trip of any kind, so it works even if the Border is
  /// unreachable).
  ///
  /// Spec 209 CLI-04: also ends this phone's named-account binding at the
  /// Border when it is reachable (best effort, 5 s), and clears the previous
  /// user's chat, feed and saved cloud sessions so a handed-over or
  /// re-enrolled phone keeps nothing of theirs. Spec 210 T027 also deletes
  /// the device identity key from the platform keystore.
  Future<void> _handleRemoveDevice() async {
    var unbound = false;
    final installation = widget.stored?.installationId;
    if (installation != null && !widget.client.isClosed) {
      try {
        await widget.client.call(
          'n2n/edge/operations/unbind',
          {'installation_id': installation},
          timeout: const Duration(seconds: 5),
        );
        unbound = true;
      } catch (_) {
        // Unreachable, or a Border without named accounts: removal proceeds locally.
      }
    }
    // Spec 210 T027: the device identity key is deleted too (CLI-04).
    final keyDeleted = await removeDeviceLocalState(
      clearStores: [
        () async => _conversationStore?.clear(includeInProgress: true),
        () async => _feedStore?.clear(),
        clearCloudSessions,
        () async =>
            EnrollmentStore(await getApplicationDocumentsDirectory()).clear(),
      ],
    );
    if (!mounted) return;
    if (!keyDeleted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Removed from this phone, but its device key could not be deleted. Reinstall the app to remove it.',
          ),
          duration: Duration(seconds: 8),
        ),
      );
    } else if (!unbound && installation != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Removed from this phone. The Border could not be reached; ask an administrator to remove this phone there.',
          ),
          duration: Duration(seconds: 8),
        ),
      );
    }
    Navigator.of(context).pushReplacement(
      // 109/FR-009: same reasoning as _handleRevoked above.
      MaterialPageRoute(builder: (_) => AppLockGate(child: EnrollmentGate())),
    );
  }

  /// Per-tab destructive actions, behind a confirmation. Both clears are
  /// on-device only — the Border keeps its own GAIT audit trail either way.
  Widget _buildOverflowMenu() {
    return PopupMenuButton<String>(
      onSelected: (v) {
        if (v == 'clear_chat') _confirmClearChat();
        if (v == 'clear_feed') _confirmClearFeed();
      },
      itemBuilder: (context) => [
        if (_tab == 1) // Chat (099/FR-012: shifted by Dashboard at index 0)
          const PopupMenuItem(value: 'clear_chat', child: Text('Clear chat history')),
        if (_tab == 2) // Feed (099/FR-012: shifted by Dashboard at index 0)
          const PopupMenuItem(value: 'clear_feed', child: Text('Clear all messages')),
      ],
    );
  }

  Future<bool> _confirm(String title, String body, String action) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: Text(body),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: Text(action)),
        ],
      ),
    );
    return ok ?? false;
  }

  Future<void> _confirmClearChat() async {
    final store = _conversationStore;
    if (store == null) return;
    // In-progress requests are now KEPT rather than destroyed. This dialog used
    // to warn that a running request's answer "will no longer appear here" —
    // i.e. it described the data loss instead of preventing it. Reported by a
    // tester as a bug, and rightly so: clearing history should not silently
    // discard work the Border is still doing.
    final extra = store.hasInProgressTurns
        ? '\n\nRequests still in progress will be kept so their answers can '
            'still arrive.'
        : '';
    if (!await _confirm('Clear chat history?',
        'Deletes finished requests from this phone. Your Border keeps its own '
        'audit record.$extra',
        'Clear')) {
      return;
    }
    await store.clear();
    if (mounted) setState(() {});
  }

  Future<void> _confirmClearFeed() async {
    final store = _feedStore;
    if (store == null) return;
    if (!await _confirm('Clear all messages?',
        'Deletes every message your Border has pushed to this phone. They '
        'cannot be retrieved again from here.',
        'Clear')) {
      return;
    }
    await store.clear();
    if (mounted) {
      setState(() {
        _unreadFeed = 0;
        _highlightPushedAt = null;
      });
    }
  }
}
