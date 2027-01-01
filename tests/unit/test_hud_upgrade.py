"""The scoped upgrader must not perform an implicit install or modify runtime state."""
import os
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/upgrade-hud.sh'


def test_help_and_invalid_install_do_not_require_runtime_or_mutate_home(tmp_path):
    env = {**os.environ, 'HOME': str(tmp_path)}
    before = list(tmp_path.iterdir())
    help_result = subprocess.run(['bash', str(SCRIPT), '--help'], env=env, text=True, capture_output=True)
    assert help_result.returncode == 0
    assert '--check' in help_result.stdout and '--apply' in help_result.stdout
    refused = subprocess.run(['bash', str(SCRIPT), '--install-deps'], env=env, text=True, capture_output=True)
    assert refused.returncode == 2
    assert 'requires --apply' in refused.stderr
    assert list(tmp_path.iterdir()) == before


def test_missing_entry_stops_before_any_install_or_build(tmp_path):
    env = {**os.environ, 'HOME': str(tmp_path / 'home')}
    result = subprocess.run(['bash', str(SCRIPT), '--repo', str(tmp_path), '--apply'], env=env, text=True, capture_output=True)
    assert result.returncode != 0
    assert 'Missing HUD source' in result.stderr or 'Missing prerequisite' in result.stderr or 'Node.js 22+' in result.stderr
    assert not (tmp_path/'home').exists()


def test_check_refuses_broken_ssh_runtime_without_installing(tmp_path):
    # Simulate a working frontend toolchain and a failing SSH shutdown probe.
    node = tmp_path / 'node'
    node.write_text('#!/bin/sh\ncase "$1" in */check-ssh-runtime.mjs) exit 1;; esac\nexit 0\n')
    node.chmod(0o755)
    npm = tmp_path / 'npm'
    npm.write_text('#!/bin/sh\ntouch "$HOME/npm-called"\nexit 1\n')
    npm.chmod(0o755)
    env = {**os.environ, 'HOME': str(tmp_path), 'PATH': str(tmp_path) + os.pathsep + os.environ['PATH']}
    result = subprocess.run(['bash', str(SCRIPT), '--check'], env=env, text=True, capture_output=True)
    assert result.returncode == 1
    assert 'HUD SSH client failed' in result.stderr
    assert 'prerequisites ready' not in result.stdout
    assert not (tmp_path / 'npm-called').exists()
