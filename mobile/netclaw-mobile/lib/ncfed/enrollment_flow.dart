import 'dart:io';

import 'edge_client.dart';
import 'edge_identity.dart';
import 'enrollment_qr_payload.dart';
import 'enrollment_store.dart';

/// Result of one enrollment attempt from a scanned QR payload — pulled out
/// of enrollment_screen.dart so the actual decision logic (parse → domain
/// check → dial → friendly error mapping) is unit-testable without needing
/// the `mobile_scanner` widget or a real network/platform channel for the
/// failure paths (T017).
sealed class EnrollmentOutcome {}

class EnrollmentSuccess extends EnrollmentOutcome {
  final EdgeClient client;
  final EnrollmentQrPayload payload;
  EnrollmentSuccess(this.client, this.payload);
}

class EnrollmentFailure extends EnrollmentOutcome {
  final String message;
  final bool pending;

  /// The Border refused the switch sign-in (wrong login, locked out, ...) and enrolled nothing; the same QR can be tried again
  /// with another login. False for every other failure.
  final bool hostLoginRetry;
  EnrollmentFailure(
    this.message, {
    this.pending = false,
    this.hostLoginRetry = false,
  });
}

/// The scanned code belongs to an Edge Border that admits a phone only after a sign-in with the HOST PARENT DEVICE's
/// (switch) account. Nothing was dialed yet: ask for the login, then call [attemptEnrollmentFromQr] again with it.
class EnrollmentNeedsHostLogin extends EnrollmentOutcome {
  final EnrollmentQrPayload payload;
  EnrollmentNeedsHostLogin(this.payload);
}

/// A switch username and password for ONE enrollment request. Held in memory only; never written to disk, never printed
/// (toString is redacted), and the caller should drop the reference as soon as the request returns.
class HostLoginCredentials {
  final String username;
  final String password;
  const HostLoginCredentials(this.username, this.password);

  @override
  String toString() => 'HostLoginCredentials(<redacted>)';
}

/// Plain-words text for each fixed refusal code the Border sends (host_login.py MESSAGES). Unknown code: generic.
String hostLoginMessage(String? code) => switch (code) {
  'host_login_denied' => 'The switch did not accept that username and password.',
  'host_login_locked' =>
    'Too many failed sign-ins. Wait a few minutes before trying again.',
  'host_login_unavailable' =>
    'The Border could not reach the switch to check the sign-in. Try again shortly.',
  'host_login_refused' =>
    'That switch account has no access, so it cannot enroll a phone.',
  'host_login_required' =>
    'This Border needs a sign-in with the switch account. Update NetClaw and scan the code again.',
  _ => 'The Border refused the switch sign-in.',
};

/// Parses `raw` as an enrollment QR payload and attempts enrollment.
/// Domain-mismatch (research D7) and single-use-token failures are caught
/// and mapped to a friendly message before any state changes — a
/// domain-mismatched payload never reaches `EdgeClient.enroll`'s network
/// call at all (`verifyClawDomainBeforeDial` throws first).
/// A never-null, human-distinguishable label for this device.
///
/// Every edge member used to enroll with `display_name: null`, because this is
/// the only caller of `EdgeClient.enroll` and it never passed one. Owner
/// attribution then had to be guessed from enrollment timestamps, which caused
/// a real misroute: a message intended for one operator's phone was delivered
/// to another's because the mesh carried no way to tell them apart.
///
/// Derived rather than prompted so it can never be skipped or left empty. The
/// memberId tail disambiguates two devices on the same platform (memberId is
/// `risk/<millis>`, so the tail is stable and unique per enrollment). An
/// operator-supplied name overrides it — see [attemptEnrollmentFromQr].
String defaultDeviceLabel(String memberId) {
  final platform = switch (Platform.operatingSystem) {
    'ios' => 'iPhone',
    'android' => 'Android',
    final other => other,
  };
  final tail = memberId.length >= 4
      ? memberId.substring(memberId.length - 4)
      : memberId;
  return '$platform · $tail';
}

Future<EnrollmentOutcome> attemptEnrollmentFromQr(
  String raw, {
  required String memberId,
  required EdgeIdentity identity,

  /// Optional operator-supplied device name. When null or blank, a derived
  /// label is sent instead — the Border must never receive a null again.
  String? displayName,
  EnrollmentStore? store,

  /// The host parent device login, once the user has typed it (see [EnrollmentNeedsHostLogin]).
  HostLoginCredentials? hostLogin,
  Future<EdgeClient> Function(
    EnrollmentQrPayload, {
    required String memberId,
    required EdgeIdentity identity,
    String? displayName,
  })?
  enroll,

  /// Test seam for the host-login variant (kept separate so every existing `enroll` stand-in keeps its signature).
  Future<EdgeClient> Function(
    EnrollmentQrPayload, {
    required String memberId,
    required EdgeIdentity identity,
    String? displayName,
    ({String username, String password})? hostLogin,
  })?
  enrollWithHostLogin,
}) async {
  var submitted = false;
  String? preparedFingerprint;
  try {
    final payload = EnrollmentQrPayload.parse(raw);
    // Nothing is dialed, saved or sent until the person has signed in to the switch.
    if (payload.hostLogin && hostLogin == null) {
      return EnrollmentNeedsHostLogin(payload);
    }
    final label = (displayName == null || displayName.trim().isEmpty)
        ? defaultDeviceLabel(memberId)
        : displayName.trim();
    String? fingerprint;
    if (store != null) {
      if (await store.load() != null) {
        return EnrollmentFailure(
          'An enrollment is already retained. Reconnect to the same device before scanning another code.',
          pending: true,
        );
      }
      fingerprint = await identity.publicKeyFingerprint();
      preparedFingerprint = fingerprint;
      await store.save(
        StoredEnrollment(
          memberId: memberId,
          keyFingerprint: fingerprint,
          borderHost: payload.borderHost,
          borderPort: payload.borderPort,
          clawDomain: payload.clawDomain,
          wsPath: payload.wsPath,
          installationId: payload.installationId,
          clusterPin: payload.clusterPin,
          clusterNodeId: payload.clusterNodeId,
          clientNonce: payload.clientNonce,
          catclaw: payload.catclaw,
          edgeOrigin: payload.edgeOrigin,
          hostName: payload.hostName,
          pending: true,
        ),
      );
    }
    submitted = store != null;
    final login = payload.hostLogin ? hostLogin : null; // never sent to a Border that did not ask for it
    final client = login == null
        ? await (enroll ?? EdgeClient.enroll)(
            payload,
            memberId: memberId,
            identity: identity,
            displayName: label,
          )
        : await (enrollWithHostLogin ?? EdgeClient.enroll)(
            payload,
            memberId: memberId,
            identity: identity,
            displayName: label,
            hostLogin: (
              username: login.username,
              password: login.password,
            ),
          );
    try {
      if (store != null) {
        if (client.enrollFingerprint != fingerprint) {
          throw const FormatException('Border returned a different device key');
        }
        await store.save(
          StoredEnrollment(
            memberId: memberId,
            keyFingerprint: fingerprint!,
            borderHost: payload.borderHost,
            borderPort: payload.borderPort,
            clawDomain: payload.clawDomain,
            wsPath: payload.wsPath,
            installationId: payload.installationId,
            deviceSubject:
                client.protectedDevice?.principal['subject'] as String?,
            protectedOrigin: client.protectedDevice?.origin,
            clusterPin: client.clusterBinding?.pin,
            clusterNodeId: client.clusterBinding?.nodeId,
            clusterDescriptor: client.clusterBinding?.descriptor,
            enrollmentGeneration: client.protectedDevice?.enrollmentGeneration,
            catclaw: payload.catclaw,
            edgeOrigin: payload.edgeOrigin,
            hostName: payload.hostName,
          ),
        );
      }
      return EnrollmentSuccess(client, payload);
    } catch (_) {
      await client.close();
      rethrow;
    }
  } on EdgeEnrollmentNotSentException {
    // The code never left the phone, so drop the pending record and let the
    // person scan again instead of stranding them on an unconfirmed enrollment.
    if (store != null && preparedFingerprint != null) {
      final retained = await store.load();
      if (retained?.pending == true &&
          retained?.memberId == memberId &&
          retained?.keyFingerprint == preparedFingerprint) {
        await store.clear();
      }
    }
    return EnrollmentFailure(
      'Could not reach the Border. If your phone asked about the local network, allow it, then scan the QR code again.',
    );
  } on ClawDomainMismatchException catch (e) {
    return EnrollmentFailure(
      'This QR points at the wrong Border.\n${e.toString()}',
    );
  } on EdgeClientException catch (e) {
    final hostLoginCode = e.data?['host_login_code'];
    if (hostLoginCode is String) {
      // The Border refused BEFORE enrolling anything (and without spending the code): the pending record is removed so the
      // same QR can be retried with another login. Proof of "not enrolled" is the Border's own fixed code, not a guess.
      if (store != null && preparedFingerprint != null) {
        final retained = await store.load();
        if (retained?.pending == true &&
            retained?.memberId == memberId &&
            retained?.keyFingerprint == preparedFingerprint) {
          await store.clear();
        }
      }
      return EnrollmentFailure(
        hostLoginMessage(hostLoginCode),
        hostLoginRetry: hostLoginCode != 'host_login_required',
      );
    }
    if (submitted) {
      final proof = e.data;
      if (store != null &&
          proof?['admission'] == 'not_enrolled' &&
          proof?['code'] == 'enrollment_refused' &&
          proof?['status'] == 400 &&
          proof?['member_id'] == memberId &&
          proof?['key_fingerprint'] == preparedFingerprint) {
        final retained = await store.load();
        if (retained?.pending == true &&
            retained?.memberId == memberId &&
            retained?.keyFingerprint == preparedFingerprint) {
          await store.clear();
          return EnrollmentFailure(
            'This enrollment code expired or was already used. Generate a new QR code and scan it.',
          );
        }
      }
      return EnrollmentFailure(
        'Enrollment is unconfirmed. Check the retained device; do not scan or reuse this code.',
        pending: true,
      );
    }
    final msg = e.message.toLowerCase();
    return EnrollmentFailure(
      msg.contains('token')
          ? 'This enrollment code has expired or already been used — ask for a new QR code.'
          : 'Could not enroll: ${e.message}',
    );
  } catch (_) {
    return EnrollmentFailure(
      submitted
          ? 'Enrollment is unconfirmed. Check the retained device; nothing will be resent.'
          : 'Could not read or enroll with that QR code.',
      pending: submitted,
    );
  }
}
