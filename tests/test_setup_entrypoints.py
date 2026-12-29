"""Spec 315: entry points: Python selection, `netclaw setup` routing and legacy refusals."""
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import subprocess
import sys
import tempfile
import termios
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
SELECT = ROOT / 'scripts/lib/python-select.sh'
BASE_PATH = '/usr/bin:/bin:/usr/sbin:/sbin'


def fake(path, ok):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('#!/bin/sh\nexit %d\n' % (0 if ok else 1))
    path.chmod(0o755)
    return path


class PythonSelect(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.bin = self.root / 'bin'
        self.bin.mkdir()

    def select(self, extra=None, search=''):
        env = {'PATH': str(self.bin) + ':' + BASE_PATH, 'HOME': str(self.root), 'NETCLAW_PYTHON_SEARCH_DIRS': search}
        env.update(extra or {})
        return subprocess.run(['/bin/bash', str(SELECT)], env=env, capture_output=True, text=True, timeout=20)

    def test_prefers_newest_supported_name_on_path(self):
        fake(self.bin / 'python3.11', True)
        fake(self.bin / 'python3.13', True)
        result = self.select()
        self.assertEqual(result.stdout.strip(), str(self.bin / 'python3.13'), result.stderr)

    def test_skips_old_python3_and_uses_search_dirs(self):
        fake(self.bin / 'python3', False)
        brew = fake(self.root / 'brew/python3.13', True)
        # Hide the host's real interpreters: only the stub directory is searched.
        env = {'PATH': str(self.bin) + ':/bin'}
        result = self.select(env, search=str(self.root / 'brew'))
        self.assertEqual(result.stdout.strip(), str(brew), result.stderr)

    def test_explicit_netclaw_python_must_be_supported(self):
        good = fake(self.root / 'pick/python', True)
        self.assertEqual(self.select({'NETCLAW_PYTHON': str(good)}).stdout.strip(), str(good))
        bad = fake(self.root / 'pick/old', False)
        fake(self.bin / 'python3.13', True)
        result = self.select({'NETCLAW_PYTHON': str(bad)})
        self.assertEqual(result.returncode, 2)
        self.assertIn('not Python 3.10', result.stderr)

    def test_uv_find_without_download(self):
        uv = self.bin / 'uv'
        target = fake(self.root / 'uvpy/python3.12', True)
        uv.write_text('#!/bin/sh\n[ "$UV_PYTHON_DOWNLOADS" = never ] || exit 9\n'
                      '[ "$1 $2 $3" = "python find >=3.10" ] && echo %s\n' % target)
        uv.chmod(0o755)
        result = self.select({'PATH': str(self.bin) + ':/bin'})
        self.assertEqual(result.stdout.strip(), str(target), result.stderr)

    def test_none_found_prints_hint_and_installs_nothing(self):
        fake(self.bin / 'python3', False)
        result = self.select({'PATH': str(self.bin) + ':/bin'})
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertIn('Python 3.10 or newer', result.stderr)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['bin'])


def tree(root):
    """Every path under root with its type, size and mtime (for change detection)."""
    found = {}
    for dirpath, dirs, files in os.walk(root):
        for name in dirs + files:
            path = Path(dirpath) / name
            info = path.lstat()
            found[str(path.relative_to(root))] = (info.st_mode, info.st_size, info.st_mtime_ns)
    return found


class NetclawSetupCLI(unittest.TestCase):
    """T016: `netclaw setup` commands over the real engine with synthetic effects."""

    def setUp(self):
        from test_setup_plan import sample_plan
        self.temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.plan = sample_plan(str(self.root))
        self.file = self.root / 'plan.json'
        self.file.write_text(json.dumps(self.plan))
        self.state = self.root / 'state'
        self.env = {'HOME': str(self.root), 'PATH': str(Path(sys.executable).parent) + ':' + BASE_PATH,
                    'PYTHONNOUSERSITE': '1', 'NETCLAW_SETUP_APP_ROOTS': str(self.root / 'Applications')}

    def args(self, *argv):
        return [sys.executable, str(ROOT / 'tests/fixtures/setup/frontend-engine.py'), 'setup',
                str(self.file), str(self.state), *argv]

    def setup(self, *argv):
        """No controlling terminal (new session, stdin from /dev/null)."""
        return subprocess.run(self.args(*argv), env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=60, start_new_session=True)

    def engine(self, *argv):
        code = ('import runpy,sys;from pathlib import Path;sys.path.insert(0,%r);import setup_engine;'
                'setup_engine.default_state_root=lambda:Path(%r);sys.argv=[%r]+sys.argv[1:];'
                'runpy.run_path(sys.argv[0],run_name="__main__")'
                % (str(ROOT / 'scripts/lib'), str(self.state), str(ROOT / 'scripts/setup-engine.py')))
        return subprocess.run([sys.executable, '-c', code, *argv], env=self.env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60, start_new_session=True)

    def store(self):
        sys.path.insert(0, str(ROOT / 'scripts/lib'))
        from setup_drafts import DraftStore
        return DraftStore(self.state)

    def on_terminal(self, argv, answer_review, secret=b''):
        master, slave = pty.openpty()

        def terminal():
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
        process = subprocess.Popen(self.args(*argv), stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=self.env, preexec_fn=terminal)
        os.close(slave)
        transcript = b''
        answered = asked_secret = False
        deadline = time.monotonic() + 60
        try:
            while process.poll() is None and time.monotonic() < deadline:
                if not select.select([master], [], [], .1)[0]:
                    continue
                try:
                    chunk = os.read(master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        break
                    raise
                transcript += chunk
                match = re.search(rb'Type (APPLY [a-f0-9]{12}) to proceed:', transcript)
                if match and not answered:
                    os.write(master, (match[1] if answer_review else b'no') + b'\n')
                    answered = True
                if not asked_secret and re.search(rb'\(blank: configure later\): $', transcript):
                    os.write(master, secret + b'\n')
                    asked_secret = True
                    transcript += b'\n'
            out, err = process.communicate(timeout=30)
        finally:
            os.close(master)
            if process.poll() is None:
                process.kill()
                process.wait()
        self.assertTrue(answered, (transcript + out + err).decode(errors='replace')[-3000:])
        return process.returncode, transcript, out.decode(), err.decode()

    def test_commands_map_to_engine_operations_and_exit_codes(self):
        for command in ('validate', 'explain'):
            result = self.setup(command, str(self.file), '--json')
            direct = self.engine(command, '--plan', str(self.file))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout), json.loads(direct.stdout))
        meta = self.store().save(self.plan)
        result = self.setup('validate', meta['ref'], '--json')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['hash'], meta['planHash'])
        listed = json.loads(self.setup('drafts', '--json').stdout)['drafts']
        self.assertEqual([d['ref'] for d in listed], [meta['ref']])
        for command in ('status', 'existing'):
            result = self.setup(command, '--json')
            self.assertEqual((result.returncode, json.loads(result.stdout)), (0, {'installations': []}), result.stderr)
        run = 'run-' + '0' * 32
        for ours, theirs in ((('status', run), ('status', '--run-id', run)),
                             (('verify', run), ('verify', '--run-id', run)),
                             (('report', run), ('report', '--run-id', run)),
                             (('cleanup', run, '--preview'), ('cleanup-preview', '--run-id', run))):
            with self.subTest(command=ours):
                result, direct = self.setup(*ours, '--json'), self.engine(*theirs)
                self.assertEqual(result.returncode, direct.returncode, result.stdout + result.stderr)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(json.loads(result.stdout), json.loads(direct.stdout))
        broken = self.root / 'broken.json'
        broken.write_text(json.dumps(dict(self.plan, shape='nonsense')))
        self.assertEqual(self.setup('validate', str(broken)).returncode, 2)
        for argv in (('add', 'netbox'), ('remove', 'netbox'), ('assistant', '--openclaw'), ('bogus',), ('review',)):
            with self.subTest(argv=argv):
                self.assertEqual(self.setup(*argv).returncode, 2)
        self.assertEqual(self.setup('--help').returncode, 0)
        self.assertFalse((self.root / 'claw').exists())

    def test_without_a_terminal_only_validates_and_explains(self):
        result = self.setup('--json')
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1])['code'], 'controlling_terminal_required')
        before = tree(self.root)
        result = self.setup('--plan', str(self.file), '--json')
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        events = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertIn('effects', json.dumps(events[0]))  # the explanation
        self.assertEqual(events[-1]['code'], 'controlling_terminal_required')
        changed = {p for p in set(before) | set(tree(self.root)) if before.get(p) != tree(self.root).get(p)}
        self.assertEqual({p for p in changed if not p.startswith('state')}, set())
        self.assertFalse((self.state / 'runs').exists() and any((self.state / 'runs').iterdir()))
        self.assertFalse((self.root / 'claw').exists())

    def test_review_refuses_a_stale_draft(self):
        meta = self.store().save(self.plan)
        body = self.state / 'drafts' / (meta['ref'] + '.json')
        changed = json.loads(body.read_text())
        changed['claws'][0]['capabilities']['components'] = ['netbox']
        body.write_text(json.dumps(changed))
        result = self.setup('review', meta['ref'], '--json')
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['code'], 'stale_plan')
        self.assertFalse((self.root / 'claw').exists())

    def test_declining_the_review_changes_nothing_outside_drafts(self):
        meta = self.store().save(self.plan)
        before = tree(self.root)
        code, transcript, out, err = self.on_terminal(['review', meta['ref'], '--json'], answer_review=False)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(json.loads(out.splitlines()[-1])['code'], 'review_cancelled')
        after = tree(self.root)
        changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
        self.assertEqual([p for p in changed if not p.startswith('state/drafts')], [], changed)
        self.assertIsNone(self.store().meta(meta['ref'])['reviewedRunId'])

    def test_approved_review_applies_and_records_the_run_on_the_draft(self):
        meta = self.store().save(self.plan)
        code, transcript, out, err = self.on_terminal(['review', meta['ref'], '--json'], answer_review=True)
        result = json.loads(out.splitlines()[-1])
        self.assertEqual((code, result['state']), (8, 'configuration_required'), out + err)  # blank secret
        self.assertEqual(result['planHash'], meta['planHash'])
        self.assertEqual(self.store().meta(meta['ref'])['reviewedRunId'], result['runId'])
        status = self.setup('status', result['runId'], '--json')
        self.assertEqual(json.loads(status.stdout.splitlines()[-1])['runId'], result['runId'], status.stderr)
        listed = json.loads(self.setup('status', '--json').stdout)['installations']
        self.assertEqual([r['home'] for r in listed], [self.plan['claws'][0]['runtimeHome']])


def wizard_host():
    sys.path.insert(0, str(ROOT / 'scripts/lib'))
    from setup_observation import host_identity
    try:
        host_identity()
        return True
    except Exception:
        return False


class InstallRouting(unittest.TestCase):
    """T019/T020: no-argument install.sh routing, the legacy notice and --help (FR-005, FR-007, FR-008)."""

    NOTICE = "New installations use 'scripts/netclaw setup'."
    REFUSED = 'controlling_terminal_required'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.home = self.root / 'home'
        self.home.mkdir()
        self.env = {'HOME': str(self.home), 'PATH': str(Path(sys.executable).parent) + ':' + BASE_PATH,
                    'NETCLAW_PYTHON': sys.executable, 'NETCLAW_SETUP_APP_ROOTS': str(self.root / 'Applications')}

    def route(self, **extra):
        """Source plan-cli.sh and call the router; LEGACY means it returned to the old menu."""
        script = 'source "$1"; netclaw_setup_route; echo LEGACY'
        return subprocess.run(['/bin/bash', '-c', script, 'route', str(ROOT / 'scripts/lib/plan-cli.sh')],
                              env=dict(self.env, **extra), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=60, start_new_session=True)

    def assert_legacy(self, result, notice):
        self.assertEqual(result.stdout.strip().splitlines()[-1:], ['LEGACY'], result.stdout + result.stderr)
        self.assertEqual(self.NOTICE in result.stderr, notice, result.stderr)
        self.assertNotIn(self.REFUSED, result.stdout)

    def test_clean_host_goes_to_the_wizard_or_keeps_the_menu_on_unsupported_hosts(self):
        result = self.route()
        if wizard_host():
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
            self.assertIn(self.REFUSED, result.stdout)  # the wizard ran and needs a terminal
            self.assertNotIn('LEGACY', result.stdout)
        else:
            self.assert_legacy(result, notice=False)
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), [])

    def test_existing_installation_keeps_the_menu_with_the_notice(self):
        claw = self.home / '.openclaw'
        claw.mkdir(mode=0o700)
        (claw / 'openclaw.json').write_text('{"gateway": {"port": 18789}}')
        self.assert_legacy(self.route(), notice=True)

    @unittest.skipUnless(sys.platform == 'darwin', 'OpenClaw.app detection is macOS-only')
    def test_openclaw_app_keeps_the_menu_with_the_notice(self):
        from setup_app_fixture import build
        home, apps = build(self.root / 'app')
        result = self.route(HOME=str(home), NETCLAW_SETUP_APP_ROOTS=str(apps))
        self.assert_legacy(result, notice=True)

    def test_overrides_and_missing_python_keep_the_menu(self):
        self.assert_legacy(self.route(NETCLAW_LEGACY_MENU='1'), notice=False)
        old = self.root / 'old-python'
        old.write_text('#!/bin/sh\nexit 1\n')
        old.chmod(0o755)
        self.assert_legacy(self.route(NETCLAW_PYTHON=str(old)), notice=False)

    @unittest.skipUnless(wizard_host(), 'the wizard supports macOS and WSL2 Ubuntu only')
    def test_install_sh_without_arguments_starts_the_wizard(self):
        result = subprocess.run(['/bin/bash', str(ROOT / 'scripts/install.sh')], env=self.env,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                                start_new_session=True)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn(self.REFUSED, result.stdout)
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), [])

    def test_netclaw_setup_subcommand_and_install_help(self):
        result = subprocess.run(['/bin/bash', str(ROOT / 'scripts/netclaw'), 'setup', '--help'], env=self.env,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('netclaw setup review REF', result.stdout)
        result = subprocess.run(['/bin/bash', str(ROOT / 'scripts/install.sh'), '--help'], env=self.env,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        for flag in ('--emit-plan FILE', '--validate-plan FILE', '--explain-plan FILE', '--plan FILE'):
            self.assertIn(flag, result.stdout)
        self.assertIn('netclaw setup', result.stdout)


if __name__ == '__main__':
    unittest.main()
