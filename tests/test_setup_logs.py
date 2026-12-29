"""Component install output reaches a private, bounded, owned log (spec 153 FR-035)."""
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
from test_setup_plan import sample_plan


class ProcessLogTests(unittest.TestCase):
    def test_run_appends_stdout_and_stderr_to_a_private_log(self):
        from setup_process import run
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp).resolve() / 'component.log'
            script = 'import sys; print("out-line"); print("err-line", file=sys.stderr); sys.exit(3)'
            result = run([sys.executable, '-u', '-c', script], cwd=tmp, env={'PATH': os.defpath}, log=log)
            self.assertEqual(result['returncode'], 3)
            run([sys.executable, '-c', 'print("second")'], cwd=tmp, env={'PATH': os.defpath}, log=log)
            captured = run([sys.executable, '-u', '-c', script], cwd=tmp, env={'PATH': os.defpath}, log=log, capture=True)
            self.assertEqual(captured['stdout'], b'out-line\n')  # capture keeps stdout; stderr goes to the log
            self.assertEqual(log.read_text().splitlines(), ['out-line', 'err-line', 'second', 'err-line'])
            self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)

    def test_run_never_follows_a_log_symlink_and_discards_output_without_a_log(self):
        from setup_process import run
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = root / 'elsewhere'
            target.write_text('untouched')
            (root / 'component.log').symlink_to(target)
            with self.assertRaises(OSError):
                run([sys.executable, '-c', 'print(1)'], cwd=tmp, env={'PATH': os.defpath}, log=root / 'component.log')
            self.assertEqual(target.read_text(), 'untouched')
            self.assertEqual(run([sys.executable, '-c', 'print(1)'], cwd=tmp, env={'PATH': os.defpath})['stdout'], b'')
            self.assertEqual(sorted(p.name for p in root.iterdir()), ['component.log', 'elsewhere'])


class ComponentLogTests(unittest.TestCase):
    def setUp(self):
        from setup_deploy import Deployment
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.plan = sample_plan(str(self.root))
        self.claw = self.plan['claws'][0]
        self.recorded = []
        self.context = {'plan': self.plan, 'runId': 'run-test', 'planHash': 'd' * 64, 'lockFds': (),
                        'journal': {'effects': []}, 'writerStarted': lambda *a: None,
                        'artifactIntent': lambda key, items: self.recorded.extend((key, i) for i in items)}
        self.deploy = Deployment(ROOT, self.claw, self.context)
        self.deploy.home({'id': 'home'})

    def test_each_attempt_starts_fresh_and_the_bounded_log_is_an_owned_artifact(self):
        from setup_logs import LOG_LIMIT, component_log, record_log
        from setup_state import revision
        log = component_log(self.deploy, 'netbox')
        self.assertEqual(log, self.deploy.root / '.setup/logs/component-netbox.log')
        self.assertEqual(stat.S_IMODE(log.parent.stat().st_mode), 0o700)
        self.assertIsNone(record_log({'id': 'c'}, self.context, self.deploy, log))  # nothing ran yet
        log.write_bytes(b'x' * (LOG_LIMIT + 100) + b'\nlast line\n')
        record_log({'id': 'c'}, self.context, self.deploy, log)
        data = log.read_bytes()
        self.assertTrue(data.startswith(b'[earlier output omitted]\n'))
        self.assertTrue(data.endswith(b'last line\n'))
        self.assertLessEqual(len(data), LOG_LIMIT + 32)
        key, artifact = self.recorded[-1]
        self.assertEqual((key, artifact['path'], artifact['class'], artifact['owner']),
                         ('c', str(log), 'file', self.claw['id']))
        self.assertEqual(artifact['sha256'], revision(log))  # cleanup can remove it unchanged
        self.assertEqual(component_log(self.deploy, 'netbox'), log)
        self.assertFalse(log.exists())
        from setup_state import Conflict
        with self.assertRaises(Conflict):
            component_log(self.deploy, '../escape')

    def test_pyats_adapter_logs_every_install_command(self):
        from setup_harness import Harness
        from setup_state import guarded_write
        guarded_write(self.deploy.root / '.setup/python312', b'/fixture/owned-python\n')
        calls = []

        def execute(args, **kwargs):
            calls.append(kwargs.get('log'))
            if kwargs.get('log'):
                with open(kwargs['log'], 'ab') as handle:
                    handle.write(('ran ' + Path(args[0]).name + '\n').encode())
            return {'returncode': 1 if 'pip' in args else 0, 'stdout': b''}
        harness = Harness(ROOT, self.claw, self.context, self.deploy, execute=execute)
        with patch('setup_harness.shutil.which', side_effect=lambda name, **_: str(self.root / name)):
            self.assertFalse(harness.install_pyats({'id': 'pyats'}))
        log = self.deploy.root / '.setup/logs/component-pyats.log'
        self.assertEqual(calls, [log] * 4)
        self.assertEqual(log.read_text().splitlines(), ['ran uv', 'ran git', 'ran git', 'ran uv'])
        self.assertEqual(self.recorded[-1][1]['path'], str(log))  # recorded even though the install failed


if __name__ == '__main__':
    unittest.main()
