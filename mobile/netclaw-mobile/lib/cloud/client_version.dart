// NetClaw 2.0 client/Border version gate (owner decision 2026-12-09).
//
// A 2.0 Border advertises `netclaw: {version, minimumClient}` in /api/runtime.
// An app older than minimumClient stops with `client_outdated` and offers an
// update. A Border that reports no version (1.x) or an older major still
// connects; the app shows a notice so the administrator can upgrade it.
import 'dart:io' show Platform;

/// Keep equal to the `version:` name in pubspec.yaml (a test enforces it).
const String kNetClawClientVersion = '2.0.0';

/// Fixed store listings. Never taken from a Border, so a Border cannot
/// redirect the update button.
final Uri kIosStoreUrl = Uri.parse('https://apps.apple.com/us/app/netclaw/id6800859524');
final Uri kAndroidStoreUrl = Uri.parse('https://play.google.com/store/apps/details?id=ca.automateyournetwork.netclaw.mobile');
Uri storeUpdateUrl() => Platform.isAndroid ? kAndroidStoreUrl : kIosStoreUrl;

List<int>? parseVersion(Object? value) {
  if (value is! String) return null;
  final m = RegExp(r'^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$').firstMatch(value);
  return m == null ? null : [for (var i = 1; i <= 3; i++) int.parse(m.group(i)!)];
}

int compareVersions(List<int> a, List<int> b) {
  for (var i = 0; i < 3; i++) {
    if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
  }
  return 0;
}

class BorderVersionResult {
  final bool clientOutdated;
  final String? notice;
  const BorderVersionResult({this.clientOutdated = false, this.notice});
}

BorderVersionResult borderVersionGate(Map<String, dynamic> runtime,
    {String client = kNetClawClientVersion}) {
  final info = runtime['netclaw'];
  final border = info is Map ? parseVersion(info['version']) : null;
  final minimum = info is Map ? parseVersion(info['minimumClient']) : null;
  final mine = parseVersion(client);
  if (mine == null) return const BorderVersionResult();
  if (border != null && minimum != null && compareVersions(mine, minimum) < 0) {
    return const BorderVersionResult(clientOutdated: true);
  }
  if (border == null || border[0] < mine[0]) {
    final what = border == null
        ? 'does not report a NetClaw version (1.x)'
        : 'runs NetClaw ${(info as Map)['version']}';
    return BorderVersionResult(
        notice: 'This Border $what. Multi-user sign-in and other '
            '${mine[0]}.0 features need a ${mine[0]}.0 Border. Ask your administrator to upgrade it.');
  }
  return const BorderVersionResult();
}
