import test from 'node:test';
import assert from 'node:assert/strict';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { parseArgs, buildReceipt, receiptName, tilde, BORDER_LABEL } from './cell.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const archive = path.join(os.homedir(), '.local/share/netclaw/r20a-unit/archive');
const base = ['--cell', 'T4a/keycloak/oidc-groups', '--run', 'r20a-unit', '--login', 'https://r20a-gcp-mr.example.test',
  '--installation', '11111111-2222-4333-8444-555555555555', '--ingress', 'gcp-passthrough-nlb',
  '--receipts', '/tmp/receipts', '--archive', archive];

test('arguments are validated and default to the audit action and the login origin', () => {
  const args = parseArgs(base);
  assert.equal(args.allowedAction, 'audit');
  assert.equal(args.revocation, 'none');
  assert.deepEqual(args.poll, [{ origin: 'https://r20a-gcp-mr.example.test', installation: args.installation }]);
  const many = parseArgs([...base, '--poll', 'https://a.example.test=x', '--poll', 'https://b.example.test:8443=y', '--headed']);
  assert.equal(many.headed, true);
  assert.deepEqual(many.poll.map(p => p.origin), ['https://a.example.test', 'https://b.example.test:8443']);
  for (const [flag, value, error] of [['--cell', 'T9/x', /cell id/], ['--run', 'r10-old', /r20a-/],
    ['--ingress', 'alb', /ingress/], ['--archive', '/tmp/somewhere', /archive/], ['--revocation', 'delete', /revocation/]]) {
    const argv = [...base];
    if (argv.includes(flag)) argv[argv.indexOf(flag) + 1] = value; else argv.push(flag, value);
    assert.throws(() => parseArgs(argv), error);
  }
});

test('the receipt carries cases and timings only, and matrix.py accepts it', () => {
  const args = parseArgs(base);
  const at = '2026-12-07T10:00:00.000Z';
  const observations = ['signin', 'current_user', 'allowed', 'denied', 'revocation']
    .map((c, i) => ({ case: c, at, status: 'pass', elapsed_ms: 1000 * (i + 1), display_name: 'Engineer Matrix' }));
  const file = path.join(archive, 'x.private.json');
  const receipt = buildReceipt(args, observations, file, 'ab'.repeat(32));
  assert.equal(receipt.private_archive, tilde(file));
  assert.ok(receipt.private_archive.startsWith('~/.local/share/netclaw/r20a-'));
  assert.equal(receipt.border, BORDER_LABEL);
  assert.ok(!JSON.stringify(receipt).includes('Engineer Matrix'));
  assert.equal(receiptName(args.cell), 'T4a__keycloak__oidc-groups.json');
  const check = `import json,sys,importlib.util
spec=importlib.util.spec_from_file_location('m',sys.argv[1]);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
r=json.loads(sys.argv[2]);cells=m.canonical(m.SPEC/'contracts/matrix-cell.md')
assert m.leaks(sys.argv[2])==[],m.leaks(sys.argv[2])
m.check_receipt(r['cell'],cells[r['cell']],r);print('ok')`;
  const out = execFileSync('python3', ['-I', '-c', check, path.join(HERE, 'matrix.py'), JSON.stringify(receipt)]).toString().trim();
  assert.equal(out, 'ok');
});
