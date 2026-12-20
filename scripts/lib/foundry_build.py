"""Spec 281. Public, digest-pinned inputs for the Linux amd64 qualification host.

The only Docker build contexts are newly materialized, allowlisted public files.
No runtime credentials, environment files or workspaces are build inputs.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
RELEASE = 'https://github.com/cisco-ai-defense/defenseclaw/releases/download/1.0.4/'
ARCHIVE = 'defenseclaw-1.0.4-linux-amd64.tar.gz'
WHEEL = 'defenseclaw-1.0.4-py3-none-any.whl'
CALC = 'subnetcalculator_mcp.py'
CALC_URL = ('https://raw.githubusercontent.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension/'
            '5178da6f83ebd894fa7331a62e1087ec9550751b/servers/' + CALC)
PUBLIC = {
    ARCHIVE: (RELEASE + ARCHIVE, 'e303e1b1f1fa926fd905bff6414b46e47e0d8433fca2365603c3607cc1eab0b3'),
    WHEEL: (RELEASE + WHEEL, 'afe978ced14375f52e88453eef43ec94b92a0400d4148ac622b1ff55c02c3fbb'),
    CALC: (CALC_URL, 'bfb8bb548aa7096c0b2324a3798c581ce917a26388aa6193ae66eb0708e7dd45'),
}
GATEWAY = '52e4b659963bb7dfe7b7aef66ef1b31f9f4258d9983b8ebc0a60f58c597b4ef7'
POLICY = '855b71de25f66ef072f6a3ac7b61b176c765b1327e17098520ede4741573e8fb'
AGENT = 'sha256:2a724937cb3e54e6b7e2d29d071e50a8a0fe85ca27d1ccb04d3021cee7d89962'
EXPECTED = {
    'agent_image': AGENT,
    'relay_image': 'sha256:aef361705afca19f9ec4626204db22138dc3c01c4bc6d2e23a6d769596da9f1b',
    'guard_image': 'sha256:283361e91cbc54f3ef87937eba8064b95f7590750d1b4138d6925489a306e119',
}
SKILL = 'workspace/skills/subnet-calculator/SKILL.md'
TEMPLATE = 'labs/foundry/guard-template.yaml'
SOURCES = {
    'labs/foundry/Dockerfile.guard': 'd54fb33870a1e836a6a57c7b20ae252d0bda6b7c0e7fd7f96efba948c74754c8',
    'labs/foundry/Dockerfile.relay': '229e2bba95d136da7b1f81e7c3c392d534c4c7e77910c428e6d0ef1ac4264e89',
    'scripts/protected-guard.py': '9092314c76bbe27de7df0aff386b2a9079bacc92b41805a4252d765270e16e6e',
    'scripts/lib/protected_provider.py': 'b280074fda386fc6ecd6b0adf1932a01a4a43ba11cac1d38bffadf47d3ad1917',
    'scripts/lib/protected_foundry.py': '912addd8b5c79d875e8c92c2cd19d4c4b78a6c9f9bde3575acd7eda4a0cb760e',
    'scripts/protected-inference.py': '004aaded94df91430465226528c749c662e1ec576134d7d61f5b91f2e229f0cf',
    SKILL: '2a3e6646fe744d6c8051d9e426544061b60bb85ef4f9910fb09f4a819521c150',
    TEMPLATE: 'ec491e2b45413a7d1d3c808aafad43976af41b02a441c8e1099b801d7a7dd6ab',
}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def verified(raw, expected):
    require(hashlib.sha256(raw).hexdigest() == expected, 'input_digest_mismatch')
    return raw


def source(name):
    path = ROOT / name
    require(path == path.resolve() and path.is_file() and not path.stat().st_mode & 0o022, 'unsafe_pinned_source')
    return verified(path.read_bytes(), SOURCES[name])


def create(path, raw):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(raw)
    path.chmod(0o600)


def fetch(dest):
    dest.mkdir(mode=0o700)
    for name, (url, expected) in PUBLIC.items():
        path = dest / name
        subprocess.run(['/usr/bin/curl', '-q', '--fail', '--silent', '--show-error', '--location',
                        '--proto', '=https', '--proto-redir', '=https', '--max-time', '300',
                        '--max-filesize', '150000000', '--output', path, url], check=True)
        verified(path.read_bytes(), expected)


def policies(archive):
    files = {}
    for entry in archive.infolist():
        prefix = 'defenseclaw/_data/'
        if not entry.filename.startswith(prefix + 'policies/') or entry.is_dir():
            continue
        name = entry.filename[len(prefix):]
        require(re.fullmatch(r'policies/[A-Za-z0-9_./-]+', name) and '..' not in Path(name).parts
                and name == str(Path(name)) and name not in files and entry.file_size <= 5242880
                and not stat.S_ISLNK(entry.external_attr >> 16), 'policy_path_refused')
        files[name] = archive.read(entry)
    manifest = [{'path': name, 'sha256': hashlib.sha256(files[name]).hexdigest()}
                for name in sorted(files, key=Path)]
    raw = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
    verified(raw, POLICY)
    return {**files, 'official-policy-manifest.json': raw}


def contexts(root, inputs):
    for name, (_, expected) in PUBLIC.items():
        path = inputs / name
        require(path == path.resolve() and path.is_file() and not path.stat().st_mode & 0o022,
                'unsafe_download')
        verified(path.read_bytes(), expected)
    with tarfile.open(inputs / ARCHIVE, mode='r:gz') as tar:
        entries = [item for item in tar if item.name == 'defenseclaw-gateway']
        require(len(entries) == 1 and entries[0].isfile() and entries[0].size <= 150000000,
                'gateway_archive_refused')
        binary = verified(tar.extractfile(entries[0]).read(), GATEWAY)
    with zipfile.ZipFile(inputs / WHEEL) as wheel:
        pack = policies(wheel)
    for role in ('guard', 'relay'):
        target = root / role
        target.mkdir(mode=0o700)
        create(target / 'Dockerfile', source('labs/foundry/Dockerfile.' + role))
        for name in SOURCES:
            if name.startswith('scripts/') and (role == 'relay') == (name == 'scripts/protected-inference.py'):
                create(target / name, source(name))
        if role == 'guard':
            create(target / 'defenseclaw-gateway', binary)
            for name, raw in pack.items():
                create(target / name, raw)
        # Fix the source timestamps and modes independently of the operator's checkout.
        for item in target.rglob('*'):
            item.chmod(0o755 if item.is_dir() else 0o644)
            os.utime(item, (0, 0))


def docker(*args):
    result = subprocess.run(['/usr/bin/docker', '--host=unix:///run/docker.sock', *args], check=True,
                            stdout=subprocess.PIPE, text=True, timeout=600)
    return result.stdout.strip()


def inspect(image):
    require(isinstance(image, str) and re.fullmatch('sha256:[a-f0-9]{64}', image), 'digest_required')
    details = json.loads(docker('image', 'inspect', image))[0]
    require(details['Id'] == image and details['Architecture'] == 'amd64' and details['Os'] == 'linux',
            'image_identity_changed')
    return image


def check_images(images):
    require(images == EXPECTED, 'unqualified_image_set')
    for image in EXPECTED.values():
        inspect(image)


def images(root):
    """Only the pinned agent is pulled. No binary, policy or image is published."""
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)
        fetch(work / 'downloads')
        contexts(work, work / 'downloads')
        ref = 'ghcr.io/openclaw/openclaw@' + AGENT
        try:
            inspect(AGENT)
        except subprocess.CalledProcessError:
            docker('pull', '--platform=linux/amd64', ref)
        result = {'agent_image': inspect(AGENT)}
        for role in ('relay', 'guard'):
            file = work / (role + '.tar')
            docker('buildx', 'build', '--no-cache', '--platform=linux/amd64', '--provenance=false', '--network=none',
                   f'--output=type=docker,dest={file},rewrite-timestamp=true',
                   '--build-arg=SOURCE_DATE_EPOCH=0', str(work / role))
            loaded = docker('image', 'load', '--input', str(file))
            prefix = 'Loaded image ID: '
            require(loaded.startswith(prefix), 'missing_image_id')
            result[role + '_image'] = inspect(loaded[len(prefix):])
        check_images(result)
        create(root / 'calc/servers' / CALC, verified((work / 'downloads' / CALC).read_bytes(), PUBLIC[CALC][1]))
        create(root / 'skill/subnet-calculator/SKILL.md', source(SKILL))
    return result
