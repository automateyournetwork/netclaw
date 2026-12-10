import 'dart:convert';
import 'dart:async';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import 'approval_client.dart';
import 'approval_confirmation.dart';
import 'conversation_store.dart';
import 'local_notifications.dart';
import 'message_feed.dart';
import 'pending_open_intent.dart';
import 'push_signature.dart';

/// Finds the pushed message a notification's `data` payload refers to, by
/// `pushed_at` — `push_notify.py`'s FCM/APNs `data` field always includes
/// every field of the pushed content, including `pushed_at`
/// (`{k: str(v) for k, v in content.items()}`), so this is always present
/// for a notification NCFED itself sent. Pulled out as a pure function so
/// the matching logic is testable without Firebase (T032).
EdgeMessage? findMessageForNotificationData(
  List<EdgeMessage> messages,
  Map<String, dynamic> data,
) {
  final pushedAt = data['pushed_at'];
  if (pushedAt == null) return null;
  for (final m in messages) {
    if (m.pushedAt.toIso8601String() == pushedAt) return m;
  }
  return null;
}

/// Parses a locally-posted notification's JSON payload string
/// (contracts/watch-relay-extensions.md §4) into its `type`/`identifier` --
/// returns `null` for anything missing or unparseable rather than throwing,
/// since a malformed payload must never crash the tap handler.
Map<String, String>? parseLocalNotificationPayload(String? payload) {
  if (payload == null) return null;
  try {
    final decoded = jsonDecode(payload) as Map<String, dynamic>;
    final type = decoded['type'] as String?;
    final identifier = decoded['identifier'] as String?;
    if (type == null || identifier == null) return null;
    return {'type': type, 'identifier': identifier};
  } catch (_) {
    return null;
  }
}

/// Finds the conversation turn a chat notification's identifier (a
/// `taskId`) refers to -- the chat counterpart to
/// [findMessageForNotificationData].
ConversationTurn? findTurnForIdentifier(
  List<ConversationTurn> turns,
  String taskId,
) {
  for (final t in turns) {
    if (t.taskId == taskId) return t;
  }
  return null;
}

/// Notification-tap deep-linking (T032, extended by 073/FR-006/research D4):
/// when the operator taps a delivered notification -- Firebase remote push
/// (feed-only, the original path) OR a locally-posted one (feed/chat, new)
/// -- opens the app directly to the corresponding item, not just its tab.
class NotificationDeepLink {
  final MessageFeedStore store;
  final void Function(EdgeMessage message) openMessage;
  final ConversationStore? conversationStore;
  final void Function(ConversationTurn turn)? openChatTurn;

  /// Fires when a tapped notification's message never turned up (FR-003), so the
  /// caller can land the operator somewhere usable instead of leaving them
  /// wherever the app happened to open.
  final void Function()? onOpenTimedOut;

  late final PendingOpenIntent _intent;
  StreamSubscription<RemoteMessage>? _subscription;

  /// Spec 211 F-022: a tapped remote notification deep-links only when its
  /// data carries a valid Border signature for this enrollment. A tap only
  /// ever selects a message already in the feed (never adds one), but an
  /// unverified tap is still not allowed to steer the app; it just opens it.
  PushVerifier? verifier;
  bool _disposed = false;

  NotificationDeepLink({
    required this.store,
    required this.openMessage,
    this.conversationStore,
    this.openChatTurn,
    this.onOpenTimedOut,
    Duration? intentTimeout,
    PendingOpenIntent? intent,
  }) {
    _intent =
        intent ??
        PendingOpenIntent(
          onOpen: openMessage,
          onExpire: onOpenTimedOut,
          timeout: intentTimeout ?? PendingOpenIntent.defaultTimeout,
        );
  }

  /// Visible for wiring and tests. Callers should prefer [messageArrived].
  PendingOpenIntent get intent => _intent;

  Future<void> wire() async {
    if (_disposed) return;
    await _subscription?.cancel();
    if (_disposed) return;
    _subscription = FirebaseMessaging.onMessageOpenedApp.listen(_handleRemote);
    final initial = await FirebaseMessaging.instance.getInitialMessage();
    if (initial != null) await _handleRemote(initial);
  }

  Future<void> _handleRemote(RemoteMessage message) =>
      handleRemoteTapData(message.data);

  /// Visible for tests. Signature and member binding are checked; freshness
  /// and the nonce are not, because a notification may sit in the tray for
  /// hours and its push may already have been ingested in the foreground.
  Future<void> handleRemoteTapData(Map<String, dynamic> data) async {
    final check = verifier;
    if (check == null || _disposed) return;
    final PushVerification result;
    try {
      result = await check.verify(
        data,
        consumeNonce: false,
        checkFreshness: false,
      );
    } catch (_) {
      return;
    }
    if (result.verdict != PushVerdict.verified) return;
    await recordTap(result.content!['pushed_at']);
  }

  /// Records that the operator tapped a notification naming the message with
  /// this `pushed_at`, and resolves immediately if we already have it.
  ///
  /// Spec 107, research R1. This replaced a single `store.load()` +
  /// [findMessageForNotificationData] read, which could not win the race against
  /// the message's own arrival: a replayed message does not land until after
  /// channel auth plus the Border's ~3s replay settle, and a cold app launch from
  /// a tap finishes well inside that. The read therefore *always* missed on a
  /// cold start, so the tap opened nothing and the operator had to go find the
  /// message themselves once it appeared seconds later.
  ///
  /// A tap that names nothing records nothing — opening the app without a tap
  /// must never force a message open (FR-011).
  Future<void> recordTap(String? pushedAt) async {
    if (_disposed || pushedAt == null || pushedAt.isEmpty) return;
    _intent.record(pushedAt);
    await store.load();
    if (!_disposed) _intent.tryResolve(store.messages);
  }

  /// Call whenever the feed gains a message, from any delivery path. Resolves a
  /// pending tap if this is the message it was waiting for; otherwise a no-op.
  void messageArrived() => _intent.tryResolve(store.messages);

  void dispose() {
    _disposed = true;
    _subscription?.cancel();
    _intent.dispose();
  }

  /// Handles a tap on a locally-posted notification -- the counterpart to
  /// [wire]'s Firebase remote-tap handling, fed by
  /// `flutter_local_notifications`' `onDidReceiveNotificationResponse`
  /// instead. An `approval` payload has nothing further to deep-link to:
  /// tapping the banner already opens the app, and approvals render as a
  /// live list with no per-item "open" concept (FR-006 covers Feed/Chat
  /// only).
  Future<void> handleLocalNotificationTap(String? payload) async {
    if (_disposed) return;
    final parsed = parseLocalNotificationPayload(payload);
    if (parsed == null) return;
    switch (parsed['type']) {
      case 'feed':
        // Spec 107, research R6: converged onto the SAME intent the remote path
        // uses, rather than keeping a second mechanism for one behavior. This
        // path was already correct — a local notification is only ever posted for
        // a message the app has already stored, so its single read always
        // succeeded — and it stays correct here, resolving immediately inside
        // [recordTap]. Convergence means the next change to tap behavior is made
        // once, not twice.
        await recordTap(parsed['identifier']);
      case 'chat':
        final convoStore = conversationStore;
        if (convoStore == null) return;
        await convoStore.load();
        final turn = findTurnForIdentifier(
          convoStore.turns,
          parsed['identifier']!,
        );
        if (!_disposed && turn != null) openChatTurn?.call(turn);
    }
  }
}

/// Routes a locally-posted notification's response (099/FR-014/015/016,
/// research.md R1) -- an authenticated Approve/Deny action tap resolves via
/// [confirmAndResolve] (the SAME path the in-app buttons use, per
/// `contracts/notification-actions.md`); any other tap deep-links via
/// [NotificationDeepLink]. Extracted out of `_HomeShellState` (main.dart)
/// as a top-level function -- it never touched instance state to begin
/// with, just parameters, so pulling it out cost nothing and makes the
/// routing testable without mounting `HomeShell`.
Future<void> handleNotificationResponse(
  NotificationResponse response, {
  required ApprovalClient approvalClient,
  required NotificationDeepLink deepLink,
  // Threaded through to confirmAndResolve exactly like ApprovalsScreen
  // already does (approval_client_test.dart) -- production never passes
  // this (real Face ID/Touch ID always runs), tests inject it to tell
  // "routed here and failed auth" apart from "never routed here at all".
  Future<bool> Function(String reason)? authenticate,
}) async {
  final actionId = response.actionId;
  if (actionId == approveActionId || actionId == denyActionId) {
    final parsed = parseLocalNotificationPayload(response.payload);
    final identifier = parsed?['identifier'];
    if (identifier == null) return;
    final approvalId = int.tryParse(identifier);
    if (approvalId == null) return;
    final approval = approvalClient.currentPending
        .where((a) => a.approvalId == approvalId)
        .toList();
    final targetName = approval.isNotEmpty
        ? approval.single.targetName
        : 'this request';
    await confirmAndResolve(
      client: approvalClient,
      approvalId: approvalId,
      targetName: targetName,
      action: actionId == approveActionId ? 'approve' : 'deny',
      authenticate: authenticate,
    );
    return;
  }
  await deepLink.handleLocalNotificationTap(response.payload);
}
