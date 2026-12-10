import 'package:local_auth/local_auth.dart';

/// Spec 209 FR-034 / CLI-03, CLI-06, CLI-19: the one gate every protected
/// approval on this phone goes through, and the method it actually used.
///
/// Returns `'biometric'` when an enrolled biometric confirmed the person,
/// `'passcode'` when the phone has no enrolled biometric and its device
/// passcode confirmed them, or `null` when nothing was confirmed (cancelled,
/// failed or unavailable). A cancelled biometric never falls back to the
/// passcode, so the reported method is always the one the person used.
///
/// The Border records the method as a client-asserted attestation; it is
/// never used for authorization there.
class PersonConfirmer {
  const PersonConfirmer({this.hasBiometric, this.deviceSupported, this.authenticate});

  /// Test seams; the defaults ask `local_auth`.
  final Future<bool> Function()? hasBiometric;
  final Future<bool> Function()? deviceSupported;
  final Future<bool> Function(String reason, bool biometricOnly)? authenticate;

  Future<String?> confirm(String reason) async {
    final auth = LocalAuthentication();
    try {
      final biometric = hasBiometric != null
          ? await hasBiometric!()
          : await auth.canCheckBiometrics && (await auth.getAvailableBiometrics()).isNotEmpty;
      final ask = authenticate ??
          (String r, bool only) => auth.authenticate(localizedReason: r, biometricOnly: only);
      if (biometric) return await ask(reason, true) ? 'biometric' : null;
      final supported = deviceSupported != null ? await deviceSupported!() : await auth.isDeviceSupported();
      if (supported) return await ask(reason, false) ? 'passcode' : null;
    } catch (_) {
      // Unavailable or errored: nothing is sent, the same as a failed attempt.
    }
    return null;
  }
}
