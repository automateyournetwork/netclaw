import 'cluster_trust.dart';

/// The QR payload rendered by `netclaw risk token --edge`
/// (contracts/edge-enrollment-and-push.md §1).
class EnrollmentQrPayload {
  final String borderHost;
  final int borderPort;
  final String clawDomain;
  final String enrollmentToken;
  final String wsPath;
  final String? installationId;
  // Only populated from retained enrollment, never trusted from a scanned QR.
  final String? expectedDeviceSubject;
  final ClusterPin? clusterPin;
  final String? clusterNodeId;
  final String? clientNonce;
  final String? expectedEnrollmentGeneration;

  /// Edge Border (CatClaw): the Border will only admit this phone after a sign-in with the HOST PARENT DEVICE's
  /// (switch) account, so the app must ask for it after the scan. Absent on older Borders: enrollment is unchanged.
  final bool hostLogin;

  /// Display name of the switch the sign-in is for (shown on the sign-in screen). Untrusted text: only ever shown.
  final String? hostName;

  /// The Border is an Edge Border (CatClaw): the app exposes the CatClaw area.
  final bool catclaw;

  /// https origin of the Edge pages (/edge, /edge/viz, /chat); validated to be on the Border's own domain.
  final String? edgeOrigin;

  Uri get websocketUri =>
      Uri(scheme: 'wss', host: clawDomain, port: borderPort, path: wsPath);

  const EnrollmentQrPayload({
    required this.borderHost,
    required this.borderPort,
    required this.clawDomain,
    required this.enrollmentToken,
    this.wsPath = '/',
    this.installationId,
    this.expectedDeviceSubject,
    this.clusterPin,
    this.clusterNodeId,
    this.clientNonce,
    this.expectedEnrollmentGeneration,
    this.hostLogin = false,
    this.hostName,
    this.catclaw = false,
    this.edgeOrigin,
  });

  factory EnrollmentQrPayload.fromJson(Map<String, dynamic> json) {
    ClusterPin? pin;
    String? nodeId;
    if (json.containsKey('cluster')) {
      final cluster = Map<String, dynamic>.from(json['cluster'] as Map);
      nodeId = cluster.remove('node_id') as String?;
      pin = ClusterPin.fromJson(cluster);
      if (!clusterUuid(nodeId) || !clusterUuid(json['client_nonce'])) {
        throw const FormatException('Invalid cluster enrollment pins');
      }
    }
    return EnrollmentQrPayload(
      borderHost: json['border_host'] as String,
      borderPort: json['border_port'] as int,
      clawDomain: json['claw_domain'] as String,
      enrollmentToken: json['enrollment_token'] as String,
      wsPath: json['ws_path'] as String? ?? '/',
      installationId: json['installation_id'] as String?,
      clusterPin: pin,
      clusterNodeId: nodeId,
      clientNonce: json['client_nonce'] as String?,
      hostLogin: json['host_login'] == true,
      hostName: _cleanHostName(json['host_name']),
      catclaw: json['catclaw'] == true,
      edgeOrigin: json['edge_origin'] is String
          ? json['edge_origin'] as String
          : null,
    );
  }

  /// A display name is text from a QR: keep it short and printable, never trust it for anything else.
  static String? _cleanHostName(Object? v) {
    if (v is! String) return null;
    final t = v.replaceAll(RegExp(r'[^A-Za-z0-9._ -]'), '').trim();
    return t.isEmpty ? null : (t.length > 64 ? t.substring(0, 64) : t);
  }

  static EnrollmentQrPayload parse(String raw) {
    if (raw.length > 8192) throw const FormatException('QR is too large');
    final payload = EnrollmentQrPayload.fromJson(
      clusterDecode(raw) as Map<String, dynamic>,
    );
    verifyClawDomainBeforeDial(payload);
    verifyEdgeOrigin(payload);
    if (payload.enrollmentToken.isEmpty ||
        payload.enrollmentToken.length > 2048) {
      throw const FormatException('Invalid enrollment code');
    }
    return payload;
  }
}

/// Raised when a QR's `border_host` does not match its own `claw_domain`
/// (research D7) — the client refuses to dial at all in this case.
class ClawDomainMismatchException implements Exception {
  final String clawDomain;
  final String borderHost;
  ClawDomainMismatchException(this.clawDomain, this.borderHost);

  @override
  String toString() =>
      'claw_domain "$clawDomain" does not match border_host "$borderHost" — refusing to dial';
}

/// D7: the ONLY verification this client performs before dialing is that
/// the host it is about to open a TLS connection to is the QR's own
/// certified domain — it NEVER manually inspects the peer certificate.
/// Standard TLS hostname verification, performed automatically by the
/// platform TLS stack when the socket dials `wss://<claw_domain>:<port>`,
/// does the actual cryptographic check; an untrusted or mismatched
/// certificate simply fails to connect on its own. This function only
/// guards against the QR itself pointing `border_host` somewhere other
/// than the domain it claims to certify, so that case is refused before
/// any network call is attempted at all.
void verifyClawDomainBeforeDial(EnrollmentQrPayload payload) {
  final host = payload.clawDomain;
  if (host.isEmpty ||
      host.length > 253 ||
      !RegExp(r'^[A-Za-z0-9.-]+$').hasMatch(host) ||
      host.startsWith('.') ||
      host.endsWith('.') ||
      host.contains('..') ||
      payload.borderPort < 1 ||
      payload.borderPort > 65535 ||
      !['/', '/mobile/ws'].contains(payload.wsPath) ||
      (payload.wsPath != '/' && payload.installationId == null) ||
      (payload.clusterPin != null &&
          (payload.wsPath != '/mobile/ws' ||
              !clusterUuid(payload.clusterNodeId))) ||
      (payload.installationId != null &&
          !RegExp(
            r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$',
          ).hasMatch(payload.installationId!))) {
    throw const FormatException('Invalid Border destination');
  }
  if (payload.borderHost != payload.clawDomain) {
    throw ClawDomainMismatchException(payload.clawDomain, payload.borderHost);
  }
}

/// The Edge pages may only live on the Border's own domain over https: the app opens them in a WebView with a session
/// for THIS Border, so a QR must never point it anywhere else.
void verifyEdgeOrigin(EnrollmentQrPayload payload) {
  final origin = payload.edgeOrigin;
  if (origin == null) return;
  final uri = Uri.tryParse(origin);
  if (uri == null ||
      uri.scheme != 'https' ||
      uri.host != payload.clawDomain ||
      uri.userInfo.isNotEmpty ||
      (uri.path.isNotEmpty && uri.path != '/') ||
      uri.hasQuery ||
      uri.hasFragment) {
    throw const FormatException('Invalid Edge origin');
  }
}
