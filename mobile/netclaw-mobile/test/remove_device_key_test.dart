import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:netclaw_mobile/ncfed/edge_identity.dart';
import 'package:netclaw_mobile/ncfed/remove_device.dart';

const _channel = MethodChannel('ca.automateyournetwork.netclaw/edge_identity');

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  tearDown(() => messenger.setMockMethodCallHandler(_channel, null));

  test('remove device clears every store, then deletes the key', () async {
    final order = <String>[];
    messenger.setMockMethodCallHandler(_channel, (call) async {
      order.add(call.method);
      return call.method == 'deleteKeyPair' ? true : null;
    });
    final deleted = await removeDeviceLocalState(
      clearStores: [
        () async => order.add('chat'),
        () async => order.add('feed'),
        () async => order.add('sessions'),
        () async => order.add('enrollment'),
      ],
    );
    expect(deleted, isTrue);
    expect(order, ['chat', 'feed', 'sessions', 'enrollment', 'deleteKeyPair']);
  });

  test('a failing store does not stop key deletion', () async {
    var keyCalls = 0;
    messenger.setMockMethodCallHandler(_channel, (call) async {
      if (call.method == 'deleteKeyPair') keyCalls++;
      return true;
    });
    final cleared = <String>[];
    final deleted = await removeDeviceLocalState(
      clearStores: [
        () async => throw StateError('disk'),
        () async => cleared.add('enrollment'),
      ],
    );
    expect(deleted, isTrue);
    expect(cleared, ['enrollment']);
    expect(keyCalls, 1);
  });

  test('a keystore error is reported, not thrown', () async {
    messenger.setMockMethodCallHandler(_channel, (call) async {
      throw PlatformException(code: 'EDGE_IDENTITY_ERROR');
    });
    expect(await removeDeviceLocalState(clearStores: const []), isFalse);
  });

  test('deleteKeyPair refuses a platform that does not confirm', () async {
    messenger.setMockMethodCallHandler(_channel, (call) async => null);
    expect(const EdgeIdentity().deleteKeyPair(), throwsStateError);
  });
}
