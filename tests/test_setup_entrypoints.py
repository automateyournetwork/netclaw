"""Spec 315: entry points: Python selection, `netclaw setup` routing and legacy refusals."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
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


if __name__ == '__main__':
    unittest.main()
