// Spec 209 T024: "Bind this phone" over the device-key channel and the
// "Remove this device" wipe of saved cloud sessions.
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/cloud/owner_client.dart';
import 'package:netclaw_mobile/ncfed/edge_client.dart';
import 'package:netclaw_mobile/ncfed/protected_device_client.dart';

class _Edge implements EdgeRpcSource {
  final calls = <(String, Map<String, dynamic>)>[];
  Object? failure;
  @override
  void on(String method, EdgeMethodHandler handler) {}
  @override
  Future<Map<String, dynamic>> call(
    String method,
    Map<String, dynamic> params, {
    Duration timeout = const Duration(seconds: 30),
  }) async {
    calls.add((method, params));
    if (failure != null) throw failure!;
    return {'subject': 'engineer', 'display_name': 'Engineer', 'bound_ms': 1};
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('bind presents the code with the installation over the edge channel', () async {
    final edge = _Edge();
    await bindThisPhone(edge, 'install-1', 'bind-code-1');
    expect(edge.calls.single.$1, 'n2n/edge/operations/bind');
    expect(edge.calls.single.$2, {'installation_id': 'install-1', 'ticket': 'bind-code-1'});
  });

  test('a refused bind surfaces the Border code', () async {
    final edge = _Edge()
      ..failure = EdgeClientException('-32000', 'refused', data: {'code': 'invalid_device_ticket', 'status': 403});
    await expectLater(
      bindThisPhone(edge, 'install-1', 'stale'),
      throwsA(isA<CloudOwnerError>().having((e) => e.code, 'code', 'invalid_device_ticket')),
    );
    expect(const CloudOwnerError('invalid_device_ticket').toString(), contains('not valid'));
    expect(const CloudOwnerError('device_unbound').toString(), contains('Bind it'));
  });

  test('Remove this device deletes every saved cloud session and nothing else', () async {
    FlutterSecureStorage.setMockInitialValues({
      'netclaw.cloud.v1.session.a': 'cookie',
      'netclaw.cloud.v1.pending-revoke.a': '{}',
      'netclaw.cloud.v1.profiles': '[]',
      'netclaw.app_lock.enabled': 'true',
    });
    const storage = FlutterSecureStorage();
    await clearCloudSessions(storage: storage);
    expect((await storage.readAll()).keys, ['netclaw.app_lock.enabled']);
  });
}
