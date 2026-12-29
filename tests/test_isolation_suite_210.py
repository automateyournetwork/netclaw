"""Spec 210 T005: the isolation runner's own contract (contracts/isolation-manifest.md)."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('isolation_suite', ROOT / 'scripts/dev/isolation-suite.py')
iso = importlib.util.module_from_spec(spec)
spec.loader.exec_module(iso)


def manifest(tmp_path, mutate=None):
    (tmp_path / 't.py').write_text('def test_ok():\n    pass\n')
    cons = []
    for cid in iso.CONSIDERATIONS:
        tests = [{'runner': 'pytest', 'path': 't.py'}]
        if cid == 'sso-session-lifecycle':
            tests += [{'runner': 'pytest', 'path': 't.py', 'provider': p} for p in sorted(iso.SSO_PROVIDERS)]
        cons.append({'id': cid, 'title': cid, 'tests': tests})
    data = {'schemaVersion': 1, 'considerations': cons}
    if mutate:
        mutate(data)
    path = tmp_path / 'm.json'
    path.write_text(json.dumps(data))
    return path


def test_the_real_manifest_is_valid():
    data = iso.load_manifest(iso.MANIFEST, ROOT)
    assert [c['id'] for c in data['considerations']] == list(iso.CONSIDERATIONS)


def test_a_minimal_manifest_is_valid(tmp_path):
    iso.load_manifest(manifest(tmp_path), tmp_path)


@pytest.mark.parametrize('mutate,needle', [
    (lambda d: d['considerations'].pop(), 'missing'),
    (lambda d: d['considerations'].append(dict(d['considerations'][0])), 'duplicate'),
    (lambda d: d['considerations'][0].update(tests=[]), 'at least one test'),
    (lambda d: d['considerations'][0]['tests'][0].update(path='nope.py'), 'does not exist'),
    (lambda d: d['considerations'][0]['tests'][0].update(runner='bash'), 'invalid test ref'),
    (lambda d: d['considerations'][0]['tests'][0].update(extra=1), 'invalid test ref'),
    (lambda d: d['considerations'][0].update(ha_applicable=True), 'no ha test ref'),
    (lambda d: d['considerations'][-1]['tests'].pop(), 'no fake-provider test'),
    (lambda d: d['considerations'][0].update(live_receipts=['x.json']), 'live receipt missing'),
    (lambda d: d['considerations'][0].update(runtimes=['bsd']), 'runtimes'),
    (lambda d: d.update(schemaVersion=2), 'schemaVersion'),
])
def test_invalid_manifests_are_refused(tmp_path, mutate, needle):
    with pytest.raises(iso.ManifestError, match=needle):
        iso.load_manifest(manifest(tmp_path, mutate), tmp_path)


def result(**kw):
    return {'passed': 1, 'failed': 0, 'skipped': 0, 'returncode': 0, 'tail': '', **kw}


@pytest.mark.parametrize('res,ref,no_kc,expected', [
    (result(), {}, False, 'pass'),
    (result(skipped=1), {}, False, 'fail'),
    (result(passed=0), {}, False, 'fail'),
    (result(failed=1, returncode=1), {}, False, 'fail'),
    (result(returncode=2), {}, False, 'fail'),
    (result(passed=0), {'requires': 'keycloak'}, True, 'unqualified'),
    (result(skipped=1), {'requires': 'keycloak'}, False, 'fail'),
])
def test_skips_and_empty_runs_are_failures(res, ref, no_kc, expected):
    assert iso.outcome(res, ref, no_kc) == expected


def test_exit_codes():
    assert iso.exit_code({'considerations': [{'status': 'pass'}]}) == 0
    assert iso.exit_code({'considerations': [{'status': 'pass'}, {'status': 'unqualified'}]}) == 3
    assert iso.exit_code({'considerations': [{'status': 'unqualified'}, {'status': 'fail'}]}) == 1


def test_a_failing_test_fails_its_consideration_end_to_end(tmp_path):
    path = manifest(tmp_path)
    (tmp_path / 'bad.py').write_text('def test_leak():\n    assert False\n')
    (tmp_path / 'skip.py').write_text('import pytest\n@pytest.mark.skip\ndef test_s():\n    pass\n')
    data = json.loads(path.read_text())
    data['considerations'][0]['tests'] = [{'runner': 'pytest', 'path': 'bad.py'}]
    data['considerations'][1]['tests'] = [{'runner': 'pytest', 'path': 'skip.py'}]
    path.write_text(json.dumps(data))
    m = iso.load_manifest(path, tmp_path)
    report = iso.run(m, tmp_path, {'endpoint-authz', 'websocket-authz', 'concurrency'}, False, None, tmp_path, log=lambda *_: None)
    status = {c['id']: c['status'] for c in report['considerations']}
    assert status == {'endpoint-authz': 'fail', 'websocket-authz': 'fail', 'concurrency': 'pass'}
    assert iso.exit_code(report) == 1
    assert 'FAIL' in iso.markdown(report) and 'FIXTURE-ONLY' in iso.markdown(report)


def test_runtime_parametrized_refs_run_once_per_runtime(tmp_path):
    def mut(d):
        d['considerations'][0]['runtimes'] = ['openclaw', 'hermes']
        d['considerations'][0]['tests'][0]['runtime_param'] = True
    path = manifest(tmp_path, mut)
    (tmp_path / 't.py').write_text('import os\ndef test_rt():\n    assert os.environ["NETCLAW_ISOLATION_RUNTIME"] in ("openclaw", "hermes")\n')
    report = iso.run(iso.load_manifest(path, tmp_path), tmp_path, {'endpoint-authz'}, False, None, tmp_path, log=lambda *_: None)
    rows = report['considerations'][0]['tests']
    assert [r['runtime'] for r in rows] == ['openclaw', 'hermes'] and all(r['outcome'] == 'pass' for r in rows)


def test_declared_runtimes_are_exercised_by_a_runtime_param_ref():
    """Spec 210 T034: a consideration that declares runtimes has refs that actually read the runtime."""
    import json as _json
    manifest = _json.loads((Path(__file__).resolve().parents[1] / 'tests/isolation/considerations.json').read_text())
    declared = [c for c in manifest['considerations'] if c.get('runtimes')]
    assert {c['id'] for c in declared} >= {'endpoint-authz', 'border-not-admin'}
    for c in declared:
        assert set(c['runtimes']) == {'openclaw', 'hermes'}
        assert any(r.get('runtime_param') for r in c['tests']), c['id']
