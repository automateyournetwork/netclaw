import 'catclaw_models.dart';

/// Decides when the CatClaw colour turning red deserves a notification. Pure, so it is testable without a plugin.
/// A notification fires on the change TO red (not on every poll while it stays red), and again only after the colour has left
/// red. The very first reading after the app starts counts as a change only when [notifyIfFirstIsRed] is true.
class CatClawColourWatcher {
  CatClawColour? _last;
  final bool notifyIfFirstIsRed;
  CatClawColourWatcher({this.notifyIfFirstIsRed = true});

  /// Returns the notification text when this reading should raise one, else null.
  ({String title, String body})? observe(CatClawVerdict v) {
    final before = _last;
    _last = v.colour;
    if (v.colour != CatClawColour.red) return null;
    if (before == CatClawColour.red) return null;
    if (before == null && !notifyIfFirstIsRed) return null;
    return (title: '${v.name} turned red', body: v.reason);
  }
}
