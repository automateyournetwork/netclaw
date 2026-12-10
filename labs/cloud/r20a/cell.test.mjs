import test from 'node:test';
import assert from 'node:assert/strict';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { parseArgs, buildReceipt, receiptName, tilde, resolverRules, poll, BORDER_LABEL } from './cell.mjs';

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

test('names resolve only inside the run, and a local account signs in without a provider', () => {
  const args = parseArgs([...base, '--resolve', 'r20a-ha1.example.test=127.0.0.1', '--resolve', 'R20A-HA2.example.test=127.0.0.1',
    '--local-account', 'engineer', '--local-password-file', '/tmp/pw']);
  assert.deepEqual(args.resolve, { 'r20a-ha1.example.test': '127.0.0.1', 'r20a-ha2.example.test': '127.0.0.1' });
  assert.deepEqual(resolverRules(args.resolve),
    ['--host-resolver-rules=MAP r20a-ha1.example.test 127.0.0.1,MAP r20a-ha2.example.test 127.0.0.1,EXCLUDE localhost']);
  assert.deepEqual(resolverRules(parseArgs(base).resolve), []);
  assert.throws(() => parseArgs([...base, '--resolve', 'host-only']), /host=ipv4/);
  assert.throws(() => parseArgs([...base, '--local-account', 'engineer']), /go together/);
  assert.throws(() => parseArgs([...base, '--local-account', 'e', '--local-password-file', '/tmp/pw', '--revocation', 'logout']), /provider sign-in/);
});

test('a group cell names the enrollment anchor it will accept', () => {
  const anchor = 'ab'.repeat(32);
  const args = parseArgs([...base, '--cluster', 'c:g', '--cluster-anchor', anchor]);
  assert.equal(args.clusterAnchor, anchor);
  assert.throws(() => parseArgs([...base, '--cluster', 'c:g']), /go together/);
  assert.throws(() => parseArgs([...base, '--cluster', 'c:g', '--cluster-anchor', 'short']), /sha256/);
});

test('the outsider case needs a headed provider sign-in in its own profile, and an aws cell may be direct', () => {
  // W1 2026-12-07: GitHub's denied person is a real outsider account; AWS refused load balancers.
  const headed = [...base, '--headed', '--profile', '/tmp/r20a-member'];
  assert.equal(parseArgs([...headed, '--outsider-profile', '/tmp/r20a-outsider']).outsiderProfile, '/tmp/r20a-outsider');
  assert.throws(() => parseArgs([...base, '--outsider-profile', '/tmp/r20a-outsider']), /outsider-profile/);
  assert.throws(() => parseArgs([...headed, '--outsider-profile', '/tmp/r20a-member']), /own profile/);
  assert.throws(() => parseArgs([...headed, '--outsider-profile', '/tmp/o', '--local-account', 'e', '--local-password-file', '/tmp/p']),
    /outsider-profile/);
  const direct = [...base];
  direct[direct.indexOf('--ingress') + 1] = 'aws-instance-direct';
  assert.equal(parseArgs(direct).ingress, 'aws-instance-direct');
});

test('the revocation poll reaches a mapped name with SNI, Host and the renamed session cookie', async () => {
  // W0 (2026-12-06): the host map was shadowed by the promise's resolve(), so every poll of a
  // name without a public record failed and the revocation case could not pass.
  const fs = await import('node:fs');
  const https = await import('node:https');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'r20a-poll-'));
  execFileSync('openssl', ['req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes', '-days', '1',
    '-subj', '/CN=r20a-ha1.example.test', '-addext', 'subjectAltName=DNS:r20a-ha1.example.test',
    '-keyout', path.join(dir, 'k.pem'), '-out', path.join(dir, 'c.pem')], { stdio: 'ignore' });
  const cert = fs.readFileSync(path.join(dir, 'c.pem'));
  let seen;
  const server = https.createServer({ cert, key: fs.readFileSync(path.join(dir, 'k.pem')) }, (req, res) => {
    seen = { host: req.headers.host, cookie: req.headers.cookie, cluster: req.headers['x-netclaw-cluster-id'], sni: req.socket.servername };
    res.writeHead(401).end();
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const { port } = server.address();
  try {
    const inst = '22222222-2222-4333-8444-555555555555';
    const status = await poll(`https://r20a-ha1.example.test:${port}`, inst, '__Host-nc_owner_11111111-2222-4333-8444-555555555555',
      'v', [cert], ['c', 'g'], { 'r20a-ha1.example.test': '127.0.0.1' });
    assert.equal(status, 401);
    assert.deepEqual(seen, { host: `r20a-ha1.example.test:${port}`, cookie: `__Host-nc_owner_${inst}=v`, cluster: 'c', sni: 'r20a-ha1.example.test' });
    const unmapped = await poll(`https://r20a-ha1.example.test:${port}`, inst, '__Host-nc_owner_x', 'v', [cert], null, {});
    assert.match(String(unmapped), /^error:/);
  } finally {
    server.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('entra-group is an accepted revocation mode and still needs a provider sign-in', () => {
  const base = ['--cell', 'T2/entra/entra-groups', '--run', 'r20a-20261208-f70f', '--login', 'https://r20a-ha.example:48462',
    '--installation', '7cc6e96e-e0bf-4fdf-881e-58873ff391ee', '--ingress', 'loopback', '--receipts', '/tmp/r', '--archive', os.homedir() + '/.local/share/netclaw/r20a-x/a'];
  assert.equal(parseArgs([...base, '--revocation', 'entra-group', '--revocation-group', 'r20a-operators']).revocation, 'entra-group');
  assert.throws(() => parseArgs([...base, '--revocation', 'entra-group', '--local-account', 'e', '--local-password-file', '/tmp/p']));
});
