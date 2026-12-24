"""Spec 211 security-audit regressions for multivendor-cli-mcp; no devices.

F-002 (SoT scheme), F-013 (no empty password), F-019 (loud opt-out),
F-051 (SHA-1 RSA refused, live paramiko loopback), F-052 (empty tier does not
shadow), F-061 (marker must be a real key), F-069 (nested / SNMP secrets).
"""
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers/multivendor-cli-mcp'))
import credentials
from credentials import Credential, CredentialError
from inventory import live_sot
from inventory import sources as inv
from inventory.sources import Device
from tools import change, raw
import ssh_security


class SoTSchemeTests(unittest.TestCase):  # F-002
    def _load(self, url, extra=None):
        env = {'NETBOX_URL': url, 'NETBOX_TOKEN': 'fixture-token', **(extra or {})}
        with patch.dict(os.environ, env, clear=True), patch.object(live_sot, '_get') as get:
            get.side_effect = RuntimeError('reached network')
            try:
                live_sot._from_netbox()
            except inv.InventoryError as exc:
                return str(exc), get
        self.fail('expected InventoryError')

    def test_cleartext_remote_refused_before_any_request(self):
        msg, get = self._load('http://netbox.example')
        self.assertIn('https', msg)
        get.assert_not_called()

    def test_https_and_loopback_reach_transport(self):
        for url in ('https://netbox.example', 'http://127.0.0.1:8000'):
            msg, get = self._load(url)
            get.assert_called_once()
            self.assertIn('reached network', msg)

    def test_explicit_lab_opt_in(self):
        msg, get = self._load('http://netbox.lab', {'MULTIVENDOR_SOT_ALLOW_HTTP': 'true'})
        get.assert_called_once()

    def test_request_verifies_tls_and_does_not_follow_redirects(self):
        with patch('httpx.get') as get:
            live_sot._get('https://netbox.example/api/dcim/devices/', 'tok', {})
            self.assertIs(get.call_args.kwargs['verify'], True)
            self.assertIs(get.call_args.kwargs['follow_redirects'], False)


class CredentialTests(unittest.TestCase):  # F-013
    def test_username_without_password_or_key_fails_before_connect(self):
        device = Device('fixture', '127.0.0.1', 'arista_eos')
        with patch.dict(os.environ, {'MULTIVENDOR_USERNAME': 'fixture'}, clear=True), \
             patch('netmiko.ConnectHandler') as connect:
            result = change._send_config(device, 'hostname x', 2)
            self.assertFalse(result['ok'])
            self.assertIn('no password or key file', result['error'])
            connect.assert_not_called()

    def test_key_file_without_password_is_still_valid(self):
        cred = Credential(username='u', key_file='/fixture/key')
        self.assertIs(credentials.require_auth(cred), cred)
        with self.assertRaises(CredentialError):
            credentials.require_auth(Credential(username='u'))

    def test_raw_read_reports_auth_failed_without_connecting(self):
        device = Device('fixture', '127.0.0.1', 'frr')
        res = inv.Resolution([device], inv.Source.OPERATOR)
        with patch.dict(os.environ, {'MULTIVENDOR_USERNAME': 'fixture'}, clear=True), \
             patch.object(raw.inv, 'resolve', return_value=res), \
             patch('netmiko.ConnectHandler') as connect:
            result = raw.run_command('fixture', 'vtysh -c "show version"')
            self.assertEqual(result['status'], 'auth_failed')
            connect.assert_not_called()


class SshTransportTests(unittest.TestCase):
    def test_strict_opt_out_is_loud(self):  # F-019
        ssh_security._WARNED = False
        buf = io.StringIO()
        with patch.dict(os.environ, {'MULTIVENDOR_SSH_STRICT': 'false'}, clear=True), redirect_stderr(buf):
            self.assertIs(ssh_security.strict(), False)
        self.assertIn('WARNING', buf.getvalue())
        with patch.dict(os.environ, {'MULTIVENDOR_SSH_STRICT': 'garbage'}, clear=True):
            self.assertIs(ssh_security.strict(), True)

    def test_sha1_rsa_disabled_by_default_with_opt_in(self):  # F-051
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(ssh_security.options()['disabled_algorithms'],
                             {'keys': ['ssh-rsa'], 'pubkeys': ['ssh-rsa']})
        with patch.dict(os.environ, {'MULTIVENDOR_SSH_ALLOW_SHA1_RSA': 'true'}, clear=True):
            self.assertNotIn('disabled_algorithms', ssh_security.options())

    def _negotiate(self, client_disabled, sha1_only_server=True):
        """Real paramiko handshake over loopback against a server that can only
        sign its host key with SHA-1 RSA. Returns the negotiated host-key type
        or the exception the client raised."""
        import paramiko
        host_key = paramiko.RSAKey.generate(2048)
        lsock = socket.socket()
        lsock.bind(('127.0.0.1', 0))
        lsock.listen(1)
        port = lsock.getsockname()[1]

        def serve():
            conn, _ = lsock.accept()
            t = paramiko.Transport(conn, disabled_algorithms=(
                {'keys': ['rsa-sha2-256', 'rsa-sha2-512']} if sha1_only_server else None))
            t.add_server_key(host_key)
            try:
                t.start_server(server=paramiko.ServerInterface())
            except Exception:
                pass
            finally:
                threading.Event().wait(0.5)
                t.close()

        th = threading.Thread(target=serve, daemon=True)
        th.start()
        csock = socket.create_connection(('127.0.0.1', port), timeout=5)
        client = paramiko.Transport(csock, disabled_algorithms=client_disabled)
        try:
            client.start_client(timeout=5)
            return client.host_key_type
        except Exception as exc:  # noqa: BLE001
            return exc
        finally:
            client.close()
            lsock.close()
            th.join(2)

    def test_live_sha1_only_peer_refused_by_default(self):  # F-051
        with patch.dict(os.environ, {}, clear=True):
            refused = self._negotiate(ssh_security.options().get('disabled_algorithms'))
        self.assertIsInstance(refused, Exception)
        with patch.dict(os.environ, {'MULTIVENDOR_SSH_ALLOW_SHA1_RSA': 'true'}, clear=True):
            allowed = self._negotiate(ssh_security.options().get('disabled_algorithms'))
        self.assertEqual(allowed, 'ssh-rsa')

    def test_live_same_rsa_key_still_works_over_sha2(self):  # F-051 no regression
        with patch.dict(os.environ, {}, clear=True):
            negotiated = self._negotiate(ssh_security.options().get('disabled_algorithms'),
                                         sha1_only_server=False)
        self.assertIn(negotiated, ('rsa-sha2-512', 'rsa-sha2-256'))


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_marker_in_comment_is_not_a_cache(self):  # F-061
        op = self.dir / 'hand.yaml'
        op.write_text('# _netclaw_generated is written by the server, not here\n'
                      'r1:\n  hostname: 192.0.2.1\n  platform: frr\n')
        self.assertFalse(inv.is_generated(op))
        self.assertEqual([d.name for d in inv.load_operator(op)], ['r1'])
        with self.assertRaises(inv.InventoryError):
            inv.load_generated(op)
        from inventory import generated
        with self.assertRaises(inv.InventoryError):
            generated.render([], op)
        self.assertIn('r1:', op.read_text())

    def test_rendered_cache_still_recognised(self):  # F-061
        gen = self.dir / 'gen.yaml'
        from inventory import generated
        generated.render([Device('r1', '192.0.2.1', 'frr')], gen)
        self.assertTrue(inv.is_generated(gen))
        self.assertEqual([d.name for d in inv.load_generated(gen)], ['r1'])

    def test_empty_cache_does_not_shadow_operator_inventory(self):  # F-052
        gen = self.dir / 'gen.yaml'
        gen.write_text('_netclaw_generated: true\n')
        op = self.dir / 'op.yaml'
        op.write_text('r1:\n  hostname: 192.0.2.1\n  platform: frr\n')
        env = {'MULTIVENDOR_GENERATED_PATH': str(gen), 'MULTIVENDOR_INVENTORY_PATH': str(op)}
        with patch.dict(os.environ, env, clear=True):
            res = inv.resolve()
            self.assertEqual(res.source, inv.Source.OPERATOR)
            self.assertEqual([d.name for d in res.devices], ['r1'])
            self.assertIn('generated: file holds no devices', res.fallback_reason)
            # An empty inventory is still loadable when the tier is named explicitly.
            self.assertEqual(inv.resolve('generated').devices, [])
            op.write_text('{}')
            with self.assertRaises(inv.InventoryError):
                inv.resolve()

    def test_nested_and_snmp_secrets_rejected(self):  # F-069
        for record in ({'hostname': 'h', 'auth': {'password': 'x'}},
                       {'hostname': 'h', 'snmp_community': 'public'},
                       {'hostname': 'h', 'extra': [{'psk': 'x'}]}):
            path = self.dir / 'op.json'
            path.write_text(json.dumps({'r1': record}))
            with self.assertRaises(inv.InventoryError, msg=record):
                inv.load_operator(path)
        path.write_text(json.dumps({'r1': {'hostname': 'h', 'credential_ref': 'site-a'}}))
        self.assertEqual(inv.load_operator(path)[0].credential_ref, 'site-a')


if __name__ == '__main__':
    unittest.main()
