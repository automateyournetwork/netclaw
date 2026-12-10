import 'edge_identity.dart';

/// Local half of "Remove this device" (spec 105 US2, spec 209 CLI-04,
/// spec 210 T027). Every step runs even if an earlier one fails, so a
/// keystore error never leaves the previous user's chat or enrollment
/// behind. The enrollment key is deleted last, after the enrollment record
/// that references it. Returns whether the key was deleted.
Future<bool> removeDeviceLocalState({
  required List<Future<void> Function()> clearStores,
  EdgeIdentity identity = const EdgeIdentity(),
}) async {
  for (final clear in clearStores) {
    try {
      await clear();
    } catch (_) {
      // Keep going: the remaining stores and the key must still be removed.
    }
  }
  try {
    await identity.deleteKeyPair();
    return true;
  } catch (_) {
    return false;
  }
}
