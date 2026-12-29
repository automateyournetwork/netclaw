"""Builds a fake OpenClaw.app host tree for spec 315 tests (not a test module)."""
import json
import os
from pathlib import Path
import shutil
import socket

FIXTURE = Path(__file__).resolve().parent / 'fixtures/setup/openclaw-app'


def build(root, variant='local', bundle_id=True, opened=True):
    """Create <root>/Applications/OpenClaw.app and <root>/home/.openclaw. Returns (home, apps)."""
    root = Path(root)
    apps = root / 'Applications'
    home = root / 'home'
    (apps).mkdir(parents=True, exist_ok=True)
    shutil.copytree(FIXTURE / 'OpenClaw.app', apps / 'OpenClaw.app')
    if not bundle_id:
        (apps / 'OpenClaw.app/Contents/Info.plist').write_text('not a plist')
    home.mkdir(parents=True, exist_ok=True)
    if not opened:
        return home, apps
    app_home = home / '.openclaw'
    shutil.copytree(FIXTURE / 'home-openclaw', app_home)
    os.chmod(app_home, 0o700)
    config = json.loads((app_home / 'openclaw.json').read_text())
    if variant == 'port19100':
        config['gateway']['port'] = 19100
    elif variant == 'remote':
        config['gateway'] = {'mode': 'remote', 'remote': {'url': 'wss://gateway.example.net:443/ws'}}
    if variant == 'unparsable':
        (app_home / 'openclaw.json').write_text('{"gateway": ')
    elif variant == 'oversized':
        (app_home / 'openclaw.json').write_text(json.dumps(config) + ' ' * (1024 * 1024 + 1))
    else:
        (app_home / 'openclaw.json').write_text(json.dumps(config))
    # Decoys that must never be opened.
    (app_home / '.env').write_text('ANTHROPIC_API_KEY=decoy-must-not-be-read\n')
    (app_home / 'mac-control.token').write_text('decoy-token\n')
    (app_home / 'config-journal-fingerprint.key').write_text('decoy-key\n')
    sock = socket.socket(socket.AF_UNIX)
    try:
        sock.bind(str(app_home / 'exec-approvals.sock'))
    except OSError:
        pass  # path too long for AF_UNIX on some hosts; the name rule is still tested
    finally:
        sock.close()
    return home, apps
