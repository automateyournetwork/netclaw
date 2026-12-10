#!/usr/bin/env python3
"""Cross-user isolation gate (spec 210, contracts/isolation-manifest.md).

Runs every test that tests/isolation/considerations.json maps to an issue #310
security consideration and fails unless each consideration has passing tests.
A skipped or uncollected test is a failure. Keycloak-dependent tests may be
marked UNQUALIFIED locally with --no-keycloak (exit 3, never 0); CI never
passes that flag.

Exit codes: 0 all pass; 1 a consideration failed; 2 manifest invalid;
3 passed except UNQUALIFIED Keycloak tests (--no-keycloak).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'tests/isolation/considerations.json'
CONSIDERATIONS = (
    'endpoint-authz', 'websocket-authz', 'cross-user-retrieval', 'temp-files-terminals',
    'credentials-tokens', 'unauthorized-mcp', 'indirect-tool-access', 'retention-deletion',
    'concurrency', 'delegation-authority', 'border-not-admin', 'sso-session-lifecycle',
)
SSO_PROVIDERS = {'entra', 'google', 'github', 'apple', 'oidc'}
RUNNERS = {'pytest', 'node'}
REF_KEYS = {'runner', 'path', 'k', 'name', 'cwd', 'topology', 'provider', 'requires', 'runtime_param'}
RUNTIMES = ('openclaw', 'hermes')


class ManifestError(Exception):
    pass


def load_manifest(path: Path, root: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise ManifestError(f'manifest unreadable: {exc}') from None
    if data.get('schemaVersion') != 1 or not isinstance(data.get('considerations'), list):
        raise ManifestError('manifest schemaVersion must be 1 with a considerations list')
    ids = [c.get('id') for c in data['considerations']]
    if sorted(ids) != sorted(CONSIDERATIONS):
        missing = sorted(set(CONSIDERATIONS) - set(ids))
        extra = sorted(set(ids) - set(CONSIDERATIONS))
        dup = sorted({i for i in ids if ids.count(i) > 1})
        raise ManifestError(f'consideration ids must be exactly the 12: missing={missing} extra={extra} duplicate={dup}')
    for c in data['considerations']:
        cid = c['id']
        tests = c.get('tests')
        if not isinstance(tests, list) or not tests:
            raise ManifestError(f'{cid}: needs at least one test')
        for ref in tests:
            if not isinstance(ref, dict) or set(ref) - REF_KEYS or ref.get('runner') not in RUNNERS or not isinstance(ref.get('path'), str):
                raise ManifestError(f'{cid}: invalid test ref {ref!r}')
            if ref.get('topology', 'standalone') not in ('standalone', 'ha'):
                raise ManifestError(f'{cid}: topology must be standalone or ha: {ref!r}')
            base = root / ref.get('cwd', '.') / ref['path'].split('::', 1)[0]
            if not base.exists():
                raise ManifestError(f'{cid}: test path does not exist: {base.relative_to(root)}')
        if c.get('ha_applicable') and not any(r.get('topology') == 'ha' for r in tests):
            raise ManifestError(f'{cid}: ha_applicable but no ha test ref (FR-002)')
        for receipt in c.get('live_receipts', []):
            if not (root / receipt).exists():
                raise ManifestError(f'{cid}: live receipt missing: {receipt}')
        runtimes = c.get('runtimes')
        if runtimes is not None and (not isinstance(runtimes, list) or set(runtimes) - set(RUNTIMES) or not runtimes):
            raise ManifestError(f'{cid}: runtimes must be a subset of {RUNTIMES}')
    sso = next(c for c in data['considerations'] if c['id'] == 'sso-session-lifecycle')
    covered = {r.get('provider') for r in sso['tests']}
    if not SSO_PROVIDERS <= covered:
        raise ManifestError(f'sso-session-lifecycle: no fake-provider test for {sorted(SSO_PROVIDERS - covered)} (FR-002)')
    return data


def ref_key(ref: dict, runtime: str | None) -> str:
    return json.dumps([ref['runner'], ref.get('cwd', '.'), ref['path'], ref.get('k'), ref.get('name'), runtime], sort_keys=True)


def python_for(root: Path) -> str:
    env = os.environ.get('ISOLATION_PYTHON')
    if env:
        return env
    venv = root / '.contract-test-envs/n2n/bin/python'
    return str(venv) if venv.exists() else sys.executable


def run_pytest(ref: dict, root: Path, runtime: str | None, workdir: Path) -> dict:
    xml = workdir / f'junit-{abs(hash(ref_key(ref, runtime)))}.xml'
    cmd = [python_for(root), '-m', 'pytest', ref['path'], '-q', '-p', 'no:cacheprovider', '-rs', f'--junitxml={xml}']
    if ref.get('k'):
        cmd += ['-k', ref['k']]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(root), str(root / 'mcp-servers/protocol-mcp')]))
    if runtime:
        env['NETCLAW_ISOLATION_RUNTIME'] = runtime
    proc = subprocess.run(cmd, cwd=root / ref.get('cwd', '.'), env=env, capture_output=True, text=True)
    counts = {'passed': 0, 'failed': 0, 'skipped': 0}
    if xml.exists():
        for case in ET.parse(xml).getroot().iter('testcase'):
            if case.find('skipped') is not None:
                counts['skipped'] += 1
            elif case.find('failure') is not None or case.find('error') is not None:
                counts['failed'] += 1
            else:
                counts['passed'] += 1
    return {**counts, 'returncode': proc.returncode, 'tail': (proc.stdout + proc.stderr)[-2000:]}


TAP = re.compile(r'^# (pass|fail|skipped|todo|cancelled) (\d+)$', re.M)


def run_node(ref: dict, root: Path, runtime: str | None, workdir: Path) -> dict:
    cmd = [os.environ.get('ISOLATION_NODE', 'node'), '--test', '--test-reporter=tap']
    if ref.get('name'):
        cmd.append(f'--test-name-pattern={ref["name"]}')
    cmd.append(ref['path'])
    env = dict(os.environ)
    if runtime:
        env['NETCLAW_ISOLATION_RUNTIME'] = runtime
    proc = subprocess.run(cmd, cwd=root / ref.get('cwd', '.'), env=env, capture_output=True, text=True)
    found = {k: int(v) for k, v in TAP.findall(proc.stdout)}
    # With a name pattern, node reports the filtered-out tests as skipped; only real skips count.
    real_skips = len(re.findall(r'^\s*ok \d+ .*# SKIP(?! test name does not match pattern)', proc.stdout, re.M)) if ref.get('name') else found.get('skipped', 0)
    return {'passed': found.get('pass', 0), 'failed': found.get('fail', 0) + found.get('cancelled', 0),
            'skipped': real_skips + found.get('todo', 0), 'returncode': proc.returncode,
            'tail': (proc.stdout + proc.stderr)[-2000:]}


def outcome(result: dict, ref: dict, no_keycloak: bool) -> str:
    if no_keycloak and ref.get('requires') == 'keycloak':
        return 'unqualified'
    if result['returncode'] != 0 or result['failed']:
        return 'fail'
    if result['passed'] == 0:
        return 'fail'  # nothing collected or everything filtered out
    if result['skipped']:
        return 'fail'  # a skip is never a pass
    return 'pass'


def run(manifest: dict, root: Path, only: set[str] | None, no_keycloak: bool, runtimes: list[str] | None,
        workdir: Path, log=print) -> dict:
    cache: dict[str, dict] = {}
    report = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'commit': git_commit(root),
              'keycloak': not no_keycloak, 'considerations': []}
    for c in manifest['considerations']:
        if only and c['id'] not in only:
            continue
        rows = []
        for ref in c['tests']:
            kinds = [None]
            if ref.get('runtime_param') and c.get('runtimes'):
                kinds = [r for r in c['runtimes'] if not runtimes or r in runtimes]
            for runtime in kinds:
                key = ref_key(ref, runtime)
                if key not in cache:
                    if no_keycloak and ref.get('requires') == 'keycloak':
                        cache[key] = {'passed': 0, 'failed': 0, 'skipped': 0, 'returncode': 0, 'tail': 'not run: --no-keycloak'}
                    else:
                        log(f'  run {ref["runner"]} {ref["path"]}' + (f' [{runtime}]' if runtime else ''))
                        cache[key] = (run_pytest if ref['runner'] == 'pytest' else run_node)(ref, root, runtime, workdir)
                res = cache[key]
                rows.append({'ref': {k: v for k, v in ref.items()}, 'runtime': runtime,
                             'outcome': outcome(res, ref, no_keycloak),
                             'counts': {k: res[k] for k in ('passed', 'failed', 'skipped')},
                             **({'tail': res['tail']} if outcome(res, ref, no_keycloak) == 'fail' else {})})
        status = 'fail' if any(r['outcome'] == 'fail' for r in rows) else (
            'unqualified' if any(r['outcome'] == 'unqualified' for r in rows) else 'pass')
        if not any(r['outcome'] == 'pass' for r in rows):
            status = 'fail' if status == 'pass' else status
        report['considerations'].append({'id': c['id'], 'title': c['title'], 'status': status, 'tests': rows,
                                         'live_receipts': c.get('live_receipts', []),
                                         'evidence': 'live+fixture' if c.get('live_receipts') else 'FIXTURE-ONLY'})
    return report


def git_commit(root: Path) -> str:
    try:
        return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def markdown(report: dict) -> str:
    lines = ['# Cross-user isolation report', '', f'Commit `{report["commit"]}` · {report["generated_at"]} · Keycloak: {"yes" if report["keycloak"] else "NO (UNQUALIFIED)"}', '',
             '| Consideration | Status | Tests (pass/total) | Evidence |', '|---|---|---|---|']
    for c in report['considerations']:
        passed = sum(1 for t in c['tests'] if t['outcome'] == 'pass')
        ev = c['evidence'] + ''.join(f' [{Path(r).stem}]({r})' for r in c['live_receipts'][:3])
        lines.append(f'| {c["title"]} (`{c["id"]}`) | {c["status"].upper()} | {passed}/{len(c["tests"])} | {ev} |')
    failing = [(c['id'], t) for c in report['considerations'] for t in c['tests'] if t['outcome'] == 'fail']
    if failing:
        lines += ['', '## Failures', '']
        for cid, t in failing:
            lines += [f'### {cid}: `{t["ref"]["path"]}`' + (f' [{t["runtime"]}]' if t['runtime'] else ''), '', '```', t.get('tail', '')[-1500:], '```', '']
    return '\n'.join(lines) + '\n'


def exit_code(report: dict) -> int:
    statuses = {c['status'] for c in report['considerations']}
    if 'fail' in statuses:
        return 1
    if 'unqualified' in statuses:
        return 3
    return 0


def mutate(cid: str, root: Path, args) -> int:
    patch = root / 'tests/isolation/mutations' / f'{cid}.patch'
    if not patch.exists():
        print(f'no mutation for {cid}: {patch.relative_to(root)}', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix=f'isolation-mutate-{cid}-'))
    tree = tmp / 'tree'
    try:
        subprocess.run(['git', 'worktree', 'add', '--detach', str(tree), 'HEAD'], cwd=root, check=True, capture_output=True)
        # Uncommitted manifest/tests in the working copy are what we mean to test.
        subprocess.run(['rsync', '-a', '--exclude', '.git', '--exclude', 'node_modules', '--exclude', '.contract-test-envs',
                        '--exclude', '.claude', f'{root}/tests/', f'{tree}/tests/'], check=True)
        for nm in root.glob('**/node_modules'):
            rel = nm.relative_to(root)
            if 'node_modules' in rel.parts[:-1] or rel.parts[0] in ('.claude', '.git'):
                continue
            target = tree / rel
            if not target.exists() and target.parent.exists():
                target.symlink_to(nm, target_is_directory=True)
        venv = root / '.contract-test-envs'
        if venv.exists() and not (tree / '.contract-test-envs').exists():
            (tree / '.contract-test-envs').symlink_to(venv, target_is_directory=True)
        applied = subprocess.run(['git', 'apply', str(patch)], cwd=tree, capture_output=True, text=True)
        if applied.returncode:
            print(f'mutation does not apply: {applied.stderr.strip()}', file=sys.stderr)
            return 2
        manifest = load_manifest(tree / 'tests/isolation/considerations.json', tree)
        report = run(manifest, tree, {cid}, args.no_keycloak, args.runtime, tmp)
        status = report['considerations'][0]['status']
        verdict = 'caught' if status == 'fail' else 'missed'
        print(json.dumps({'consideration': cid, 'mutation': str(patch.relative_to(root)), 'verdict': verdict}))
        return 0 if verdict == 'caught' else 1
    finally:
        subprocess.run(['git', 'worktree', 'remove', '--force', str(tree)], cwd=root, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--manifest', type=Path, default=MANIFEST)
    ap.add_argument('--report', type=Path, help='directory for isolation-report.json and .md')
    ap.add_argument('--only', action='append', choices=CONSIDERATIONS)
    ap.add_argument('--no-keycloak', action='store_true', help='local only: Keycloak tests become UNQUALIFIED (exit 3)')
    ap.add_argument('--runtime', action='append', choices=RUNTIMES, help='limit runtime-parametrized cases')
    ap.add_argument('--mutate', choices=CONSIDERATIONS, help='apply the canonical leak and expect the gate to fail')
    ap.add_argument('--check', action='store_true', help='validate the manifest only')
    args = ap.parse_args(argv)
    try:
        manifest = load_manifest(args.manifest, ROOT)
    except ManifestError as exc:
        print(f'isolation manifest invalid: {exc}', file=sys.stderr)
        return 2
    if args.check:
        print(f'isolation manifest valid: {len(manifest["considerations"])} considerations, '
              f'{sum(len(c["tests"]) for c in manifest["considerations"])} test refs')
        return 0
    if args.mutate:
        return mutate(args.mutate, ROOT, args)
    with tempfile.TemporaryDirectory(prefix='isolation-') as tmp:
        report = run(manifest, ROOT, set(args.only) if args.only else None, args.no_keycloak, args.runtime, Path(tmp))
    md = markdown(report)
    if args.report:
        args.report.mkdir(parents=True, exist_ok=True)
        (args.report / 'isolation-report.json').write_text(json.dumps(report, indent=2) + '\n')
        (args.report / 'isolation-report.md').write_text(md)
    for c in report['considerations']:
        print(f'{c["status"].upper():12} {c["id"]}')
    code = exit_code(report)
    print({0: 'isolation gate: PASS', 1: 'isolation gate: FAIL', 3: 'isolation gate: UNQUALIFIED (Keycloak not run)'}[code])
    return code


if __name__ == '__main__':
    sys.exit(main())
