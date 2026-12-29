"""Spec 315: existing-installation observation (research R3/R4, data-model ExistingInstallation)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
sys.path.insert(0, str(ROOT / 'tests'))
import setup_existing
from setup_app_fixture import build


def no_services(argv):
    return ''


class ExistingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        setup_existing.OPENED.clear()

    def observe(self, home, apps, **kw):
        kw.setdefault('env', {'HOME': str(home)})
        kw.setdefault('platform_name', 'macos')
        kw.setdefault('runner', no_services)
        return setup_existing.observe(home=home, app_roots=[str(apps)], **kw)

    def only(self, records, kind):
        found = [r for r in records if r['kind'] == kind]
        self.assertEqual(len(found), 1, records)
        return found[0]

    def test_app_detected_without_cli_on_path_and_reserves_default_band(self):
        home, apps = build(self.root)
        record = self.only(self.observe(home, apps), 'openclaw-app')
        self.assertEqual(record['home'], str(home / '.openclaw'))
        self.assertEqual(record['cli'], str(home / '.openclaw/bin/openclaw'))
        self.assertEqual(record['appBundle']['bundleId'], 'ai.openclaw.mac')
        self.assertEqual(record['appBundle']['version'], '2026.12.21')
        self.assertEqual(record['profile'], 'default')
        self.assertEqual(record['gateway'], {'mode': 'local', 'port': None, 'remoteHost': None})
        self.assertEqual([(b['start'], b['end']) for b in record['reservedPorts']], [(18789, 18897), (18799, 18799)])
        self.assertEqual(record['managedBy'], 'none')

    def test_configured_port_moves_the_band(self):
        home, apps = build(self.root, 'port19100')
        record = self.only(self.observe(home, apps), 'openclaw-app')
        self.assertEqual(record['gateway']['port'], 19100)
        self.assertIn((19100, 19208), [(b['start'], b['end']) for b in record['reservedPorts']])

    def test_remote_mode_reads_only_the_host(self):
        home, apps = build(self.root, 'remote')
        record = self.only(self.observe(home, apps), 'openclaw-app')
        self.assertEqual(record['gateway'], {'mode': 'remote', 'port': None, 'remoteHost': 'gateway.example.net'})
        self.assertTrue(record['reservedPorts'])  # fail closed: the default band stays reserved

    def test_unparsable_and_oversized_fail_closed(self):
        for variant in ('unparsable', 'oversized'):
            with self.subTest(variant):
                root = self.root / variant
                home, apps = build(root, variant)
                record = self.only(self.observe(home, apps), 'openclaw-app')
                self.assertEqual(record['gateway']['mode'], 'unknown')
                self.assertIn((18789, 18897), [(b['start'], b['end']) for b in record['reservedPorts']])

    def test_unrecognized_bundle_is_still_an_untouchable_app(self):
        home, apps = build(self.root, bundle_id=False)
        record = self.only(self.observe(home, apps), 'unknown-openclaw')
        self.assertEqual(record['managedBy'], 'none')

    def test_app_never_opened_still_reserves_its_home_and_ports(self):
        home, apps = build(self.root, opened=False)
        record = self.only(self.observe(home, apps), 'openclaw-app')
        self.assertFalse((home / '.openclaw').exists())
        self.assertEqual(record['reservedPorts'][0]['start'], 18789)

    def test_secret_files_are_never_opened(self):
        home, apps = build(self.root)
        self.observe(home, apps)
        opened = [Path(p).name for p in setup_existing.OPENED]
        self.assertIn('openclaw.json', opened)
        for name in opened:
            self.assertNotRegex(name, r'(\.env|token|\.key|\.sock)')
        with self.assertRaises(PermissionError):
            setup_existing._read(home / '.openclaw/.env', 100)

    def test_kinds_for_cli_legacy_hermes_and_engine_homes(self):
        home = self.root / 'home'
        apps = self.root / 'no-apps'
        (home / '.openclaw').mkdir(parents=True)
        (home / '.openclaw/openclaw.json').write_text('{"gateway":{"mode":"local","port":18800}}')
        (home / '.openclaw-work').mkdir()
        (home / '.openclaw-work/netclaw-components.conf').write_text('pyats\n')
        (home / '.hermes').mkdir()
        (home / '.hermes/config.yaml').write_text('model: {}\n')
        engine_home = self.root / 'claws/one'
        engine_home.mkdir(parents=True)
        (engine_home / '.netclaw-setup-owner.json').write_text('{}')
        state = home / '.local/state/netclaw/setup/runs'
        state.mkdir(parents=True)
        (state / ('run-' + 'a' * 32 + '.json')).write_text(json.dumps({'plan': {'claws': [
            {'runtimeHome': str(engine_home), 'harness': 'openclaw', 'endpoints': {'gatewayPort': 18900, 'hudPort': 3001}}]}}))
        records = self.observe(home, apps)
        kinds = {r['kind']: r for r in records}
        self.assertEqual(kinds['openclaw-cli']['reservedPorts'][0], {'start': 18800, 'end': 18908, 'reason': 'gateway-and-derived'})
        self.assertEqual(kinds['netclaw-legacy']['profile'], 'work')
        self.assertIn('legacy-manifest', kinds['netclaw-legacy']['evidence'])
        self.assertEqual(kinds['hermes']['reservedPorts'], [])
        engine = kinds['netclaw-engine']
        self.assertEqual(engine['managedBy'], 'netclaw-engine')
        self.assertIn({'start': 3001, 'end': 3001, 'reason': 'endpoint'}, engine['reservedPorts'])

    def test_empty_or_missing_homes_without_app_are_not_reported(self):
        home = self.root / 'home'
        (home / '.openclaw').mkdir(parents=True)
        self.assertEqual(self.observe(home, self.root / 'no-apps'), [])

    def test_service_labels_are_names_only(self):
        home, apps = build(self.root)
        (home / 'Library/LaunchAgents').mkdir(parents=True)
        (home / 'Library/LaunchAgents/ai.openclaw.gateway.plist').write_text('decoy')
        def runner(argv):
            return '9222\t0\tapplication.ai.openclaw.mac.1.2\n-\t0\tcom.example.other\n'
        record = self.only(self.observe(home, apps, runner=runner), 'openclaw-app')
        self.assertEqual(record['serviceLabels'], ['ai.openclaw.gateway', 'application.ai.openclaw.mac.1.2'])
        self.assertNotIn('ai.openclaw.gateway.plist', [Path(p).name for p in setup_existing.OPENED])

    def test_conflicts_report_codes_only(self):
        home, apps = build(self.root)
        records = self.observe(home, apps)
        plan = {'claws': [{'runtimeHome': str(home / '.openclaw/netclaw'), 'endpoints': {'gatewayPort': 18791, 'hudPort': 3001}},
                          {'runtimeHome': str(self.root / 'elsewhere'), 'endpoints': {'gatewayPort': 18900, 'hudPort': 3021}}]}
        self.assertEqual(setup_existing.conflicts(plan, records), [
            {'pointer': '/claws/0/runtimeHome', 'code': 'home_belongs_to_existing_installation'},
            {'pointer': '/claws/0/endpoints', 'code': 'endpoint_reserved_by_existing_installation'}])
        parent = {'claws': [{'runtimeHome': str(home), 'endpoints': {'gatewayPort': 18900}}]}
        self.assertEqual(setup_existing.conflicts(parent, records)[0]['code'], 'home_belongs_to_existing_installation')

    def test_own_engine_home_does_not_block_its_resume(self):
        engine_home = self.root / 'claw'
        engine_home.mkdir()
        (engine_home / '.netclaw-setup-owner.json').write_text('{}')
        records = [{'kind': 'netclaw-engine', 'home': str(engine_home), 'managedBy': 'netclaw-engine',
                    'reservedPorts': [{'start': 18900, 'end': 19008, 'reason': 'gateway-and-derived'}]}]
        plan = {'claws': [{'runtimeHome': str(engine_home), 'endpoints': {'gatewayPort': 18900}}]}
        self.assertEqual(setup_existing.conflicts(plan, records), [])
        other = {'claws': [{'runtimeHome': str(self.root / 'new'), 'endpoints': {'gatewayPort': 18950}}]}
        self.assertEqual(setup_existing.conflicts(other, records)[0]['code'], 'endpoint_reserved_by_existing_installation')

    def test_cli_guard_and_summary(self):
        home, apps = build(self.root)
        env = {'HOME': str(home), 'PATH': os.defpath, 'NETCLAW_SETUP_APP_ROOTS': str(apps)}
        script = str(ROOT / 'scripts/lib/setup_existing.py')
        guard = subprocess.run([sys.executable, script, '--guard-home', str(home / '.openclaw')], env=env,
                               capture_output=True, text=True, timeout=20)
        self.assertEqual(guard.returncode, 3, guard.stderr)
        self.assertIn('scripts/netclaw setup', guard.stderr)
        ok = subprocess.run([sys.executable, script, '--guard-home', str(self.root / 'elsewhere')], env=env,
                            capture_output=True, text=True, timeout=20)
        self.assertEqual(ok.returncode, 0)
        summary = subprocess.run([sys.executable, script, '--summary'], env=env, capture_output=True, text=True, timeout=20)
        self.assertIn('OpenClaw app at', summary.stdout)
        self.assertIn('Left unchanged', summary.stdout)
        has = subprocess.run([sys.executable, script, '--has-existing'], env={**env, 'NETCLAW_SETUP_APP_ROOTS': ''},
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(has.returncode, 0)  # the app home still exists under HOME


if __name__ == '__main__':
    unittest.main()
