// Spec 227: guided Microsoft Entra ID setup on a protected Border. The draft, staged credential
// and activation history stay in the Border's private SSO directory. Responses never carry a file
// path, a secret, a private key or a token.
import fs from 'node:fs';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { createHash, createPrivateKey, generateKeyPairSync, randomBytes, X509Certificate } from 'node:crypto';
import { strictJson } from './protected-client.js';
import { boundedFile, noSymlink } from './protected-assets.js';
import { hash, parseSsoDocument, providerEntry } from './sso-store.js';
import { readJsonForTest as httpsJson } from './sso-providers.js';
import * as M from './sso-entra-manifest.js';

const { WizardError } = M;
const fail = (code, extra = {}, status = 400) => { throw new WizardError(code, status, extra); };
const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const sha256 = value => createHash('sha256').update(value).digest('hex');
const LOGIN = 'https://login.microsoftonline.com';
export const TEST_VALIDITY_MS = 24 * 3600_000;
export const HISTORY_LIMIT = 10;
const ACTIONS = {
  status: [], start: ['providerId', 'label', '?replace'], load_active: ['providerId', '?replace'], discard: ['revision'],
  set_details: ['revision', '?tenantId', '?clientId', '?label'], import_manifest: ['revision', 'manifest'],
  import_export: ['document', '?replace'], credential: ['revision', 'method', '?secret'],
  set_mapping: ['revision', 'admission', 'mappings'], prepare: [], validate: ['revision'], test: ['revision'],
  activate: ['revision'], rollback: [], export: ['source', '?providerId'], enable_routes: [],
};
const HINTS = {
  authorize: 'Entra returned an error before the sign-in finished. Check user assignment, consent and the app’s supported account types.',
  discovery: 'The Border could not read the tenant’s OpenID configuration. Run Validate again.',
  token: 'Entra refused the code exchange. Check that the certificate or client secret is on this app and not expired, the client ID, and the Web redirect URI.',
  id_token: 'The ID token failed verification (signature, audience, nonce or age). Check the client ID and the Border clock.',
  tenant: 'The token came from another tenant. Sign in with an account from the configured tenant, or correct the tenant ID.',
  admission: 'Entra verified the account, but the admission rules refused it. Assign a mapped group or app role to this account, or change the mapping.',
  groups: 'The group overage lookup failed. Add the delegated Microsoft Graph User.Read permission and let the user consent.',
  entitlements: 'The mapped group and app-role evidence could not be read completely.',
  unavailable: 'Entra was unreachable or throttled. Try again in a minute.',
  input: 'The sign-in could not be completed. Start a new test.',
};

function body(command) {
  if (!object(command) || typeof command.action !== 'string' || !Object.hasOwn(ACTIONS, command.action)) fail('invalid_wizard_request');
  const spec = ACTIONS[command.action], allowed = new Set(['action', ...spec.map(k => k.replace('?', ''))]);
  if (Object.keys(command).some(k => !allowed.has(k)) || spec.some(k => !k.startsWith('?') && !Object.hasOwn(command, k))) fail('invalid_wizard_request');
  if (Object.hasOwn(command, 'revision') && !Number.isSafeInteger(command.revision)) fail('invalid_wizard_request');
  if (Object.hasOwn(command, 'replace') && typeof command.replace !== 'boolean') fail('invalid_wizard_request');
  return command;
}

function privateDir(dir) {
  fs.mkdirSync(dir, { mode: 0o700, recursive: true });
  noSymlink(dir);
  const stat = fs.lstatSync(dir);
  if (!stat.isDirectory() || stat.uid !== process.getuid() || (stat.mode & 0o777) !== 0o700) fail('private_directory_invalid', {}, 503);
  return dir;
}

/** Write, fsync and rename within one directory. The target is never partly written. */
export function writePrivateAtomic(file, data) {
  const dir = path.dirname(file), temp = path.join(dir, '.' + path.basename(file) + '.' + randomBytes(6).toString('hex'));
  noSymlink(dir);
  const fd = fs.openSync(temp, fs.constants.O_CREAT | fs.constants.O_EXCL | fs.constants.O_WRONLY | fs.constants.O_NOFOLLOW, 0o600);
  try { fs.writeSync(fd, data); fs.fsyncSync(fd); } catch (error) { fs.closeSync(fd); fs.rmSync(temp, { force: true }); throw error; }
  fs.closeSync(fd);
  fs.chmodSync(temp, 0o600);
  fs.renameSync(temp, file);
  try { const d = fs.openSync(dir, 'r'); fs.fsyncSync(d); fs.closeSync(d); } catch { /* best effort on platforms without dir fsync */ }
}

// A certificate is public; spec 205 also reads it without the private-file rule.
const certificateBytes = file => boundedFile(file, 32_768);
function certificateMeta(file) {
  const cert = new X509Certificate(certificateBytes(file));
  return { sha1: cert.fingerprint.replaceAll(':', '').toUpperCase(), sha256: cert.fingerprint256.replaceAll(':', '').toLowerCase(),
    notAfter: new Date(cert.validTo).toISOString(), notBefore: new Date(cert.validFrom).toISOString(), subject: cert.subject.replace(/\n/g, ', ') };
}

const run = (file, args, timeout) => new Promise((resolve, reject) => {
  execFile(file, args, { timeout, windowsHide: true, env: { PATH: process.env.PATH ?? '/usr/bin:/bin' } },
    (error, _stdout, _stderr) => error ? reject(error) : resolve());
});

export function createSsoWizard({ installation, sso, origin, cluster, request = httpsJson, now = Date.now,
  audit = (event, detail) => process.stderr.write(JSON.stringify({ audit: event, at_ms: Date.now(), ...detail }) + '\n'), openssl = 'openssl' }) {
  const loginOrigin = sso?.loginOrigin ?? origin;
  const base = () => privateDir(path.join(installation.home, 'netclaw-hud', 'sso'));
  const wizardDir = () => privateDir(path.join(base(), 'wizard'));
  const historyDir = () => privateDir(path.join(wizardDir(), 'history'));
  const draftFile = () => path.join(wizardDir(), 'draft.json');
  const staged = new Map();
  let queue = Promise.resolve();
  const serial = work => { const next = queue.then(work, work); queue = next.catch(() => {}); return next; };

  function readDraft() {
    const file = draftFile();
    if (!fs.existsSync(file)) return null;
    return strictJson(boundedFile(file, 256 * 1024, true).toString('utf8'));
  }
  const saveDraft = draft => writePrivateAtomic(draftFile(), JSON.stringify(draft));
  const inWizard = file => typeof file === 'string' && path.dirname(file) === wizardDir();
  function dropStaged(credential) {
    if (!credential || credential.origin === 'active') return;
    for (const key of ['keyFile', 'certificateFile', 'secretFile']) if (inWizard(credential[key])) fs.rmSync(credential[key], { force: true });
  }
  function current(revision) {
    const draft = readDraft();
    if (!draft) fail('no_draft', {}, 409);
    if (revision !== draft.revision) fail('draft_revision_changed', { revision: draft.revision }, 409);
    return draft;
  }
  function commit(draft, actor, event, detail = {}) {
    draft.revision += 1;
    draft.updatedAt = now();
    saveDraft(draft);
    if (event) audit(event, { actor, provider: draft.providerId, ...detail });
    return draft;
  }

  // ---------------------------------------------------------------- active configuration
  function activeDocument() {
    if (!sso?.configFile) return null;
    const bytes = boundedFile(sso.configFile, 64 * 1024, true);
    return { bytes, doc: strictJson(bytes.toString('utf8')) };
  }
  function activeRows() {
    try { return activeDocument()?.doc.providers ?? []; } catch { return []; }
  }
  function history() {
    if (!installation.home || !fs.existsSync(path.join(installation.home, 'netclaw-hud', 'sso', 'wizard', 'history'))) return [];
    return fs.readdirSync(historyDir()).filter(n => /^\d{8}T\d{6}\d{3}Z-[a-z][a-z0-9_-]{0,31}\.json$/.test(n)).sort().reverse()
      .map(n => ({ id: n.slice(0, -5), providerId: n.slice(20, -5), at_ms: Date.parse(n.slice(0, 4) + '-' + n.slice(4, 6) + '-' + n.slice(6, 8) + 'T' + n.slice(9, 11) + ':' + n.slice(11, 13) + ':' + n.slice(13, 15) + '.' + n.slice(15, 18) + 'Z') }));
  }
  const stamp = () => new Date(now()).toISOString().replace(/[-:.]/g, '').replace(/^(\d{8}T\d{6})(\d{3})Z$/, '$1$2Z');

  // ---------------------------------------------------------------- digests and projection
  function credentialPart(c) {
    if (!c) return null;
    return c.method === 'secret' ? ['secret', c.origin, c.secretFile] : ['certificate', c.origin, c.keyFile, c.certificateFile, c.certificate?.sha256 ?? null];
  }
  const configDigest = d => sha256(JSON.stringify([loginOrigin, d.providerId, d.label, d.tenantId, d.clientId, credentialPart(d.credential), d.admission, d.mappings]));
  const validationDigest = d => sha256(configDigest(d) + JSON.stringify(d.manifest));
  const testCurrent = d => d.test?.ok === true && d.test.digest === configDigest(d) && now() - d.test.at_ms < TEST_VALIDITY_MS;
  const validationCurrent = d => d.validation?.ok === true && d.validation.digest === validationDigest(d);
  function publicCredential(c) {
    if (!c) return null;
    const ready = (c.method === 'secret' ? [c.secretFile] : [c.keyFile, c.certificateFile]).every(f => { try { return fs.lstatSync(f).isFile(); } catch { return false; } });
    return { method: c.method, origin: c.origin, ready, ...(c.certificate ? { certificate: { ...c.certificate } } : {}) };
  }
  function state(draft = readDraft()) {
    const projected = draft && {
      providerId: draft.providerId, label: draft.label, source: draft.source, tenantId: draft.tenantId, clientId: draft.clientId,
      manifest: draft.manifest, imported: draft.imported ?? null, credential: publicCredential(draft.credential),
      admission: draft.admission, mappings: draft.mappings, validation: draft.validation, test: draft.test,
      urls: M.entraUrls(loginOrigin, draft.providerId), configDigest: configDigest(draft),
      validationCurrent: validationCurrent(draft), testCurrent: testCurrent(draft),
      activatable: Boolean(sso) && validationCurrent(draft) && testCurrent(draft),
    };
    return { revision: draft?.revision ?? 0, loginOrigin, routes: Boolean(sso), cluster: Boolean(cluster),
      active: activeRows().map(p => ({ id: p.id, label: p.label, kind: p.kind })), history: history(), draft: projected };
  }

  // ---------------------------------------------------------------- draft construction
  function fresh(previous, providerId, label, source) {
    if (!M.validProviderId(providerId)) fail('invalid_provider_id');
    if (!M.validLabel(label)) fail('invalid_label');
    if (previous) dropStaged(previous.credential);
    return { schemaVersion: 1, revision: previous?.revision ?? 0, createdAt: now(), updatedAt: now(), providerId, label, source,
      tenantId: null, clientId: null, manifest: null, imported: null, credential: null,
      admission: { mode: 'tenant', jit: true }, mappings: [], validation: null, test: null };
  }
  function replaceable(replace) {
    const previous = readDraft();
    if (previous && replace !== true) fail('draft_exists', {}, 409);
    return previous;
  }
  function rowFor(draft, credential = draft.credential) {
    if (!draft.tenantId || !draft.clientId || !credential) fail('draft_incomplete', {}, 409);
    return M.deriveRow(draft, credential);
  }

  async function generateCertificate(draft) {
    const dir = wizardDir(), tag = randomBytes(9).toString('base64url');
    const keyFile = path.join(dir, 'draft-' + tag + '.key.pem'), certificateFile = path.join(dir, 'draft-' + tag + '.cert.pem');
    const { privateKey } = generateKeyPairSync('rsa', { modulusLength: 3072 });
    writePrivateAtomic(keyFile, privateKey.export({ type: 'pkcs8', format: 'pem' }));
    try {
      await run(openssl, ['req', '-x509', '-new', '-key', keyFile, '-sha256', '-days', '365', '-subj',
        '/CN=NetClaw ' + draft.providerId + ' SSO', '-out', certificateFile], 30_000);
      fs.chmodSync(certificateFile, 0o600);
      const meta = certificateMeta(certificateFile);
      if (!new X509Certificate(certificateBytes(certificateFile)).checkPrivateKey(createPrivateKey(boundedFile(keyFile, 32_768, true)))) throw Error();
      return { method: 'certificate', origin: 'generated', keyFile, certificateFile, certificate: meta };
    } catch (error) {
      fs.rmSync(keyFile, { force: true }); fs.rmSync(certificateFile, { force: true });
      fail(error?.code === 'ENOENT' ? 'openssl_unavailable' : 'certificate_generation_failed', {}, 503);
    }
  }

  // ---------------------------------------------------------------- validation
  async function validate(draft) {
    const checks = [];
    const add = (id, status, message, fix) => checks.push({ id, status, message, ...(fix ? { fix } : {}) });
    const m = draft.manifest, urls = M.entraUrls(loginOrigin, draft.providerId);
    const groups = draft.mappings.filter(x => x.kind === 'group'), roles = draft.mappings.filter(x => x.kind === 'role');
    if (!draft.tenantId) add('tenant', 'fail', 'No tenant ID.', 'Copy the Directory (tenant) ID from the app’s Overview page in Entra.');
    else if (draft.tenantId === M.CONSUMER_TENANT && draft.admission.mode !== 'prelinked')
      add('tenant', 'fail', 'This is the personal Microsoft account tenant.', 'Use prelinked admission for personal accounts, or use your organization’s tenant ID.');
    else add('tenant', 'pass', 'Issuer ' + M.entraIssuer(draft.tenantId) + '.');
    if (!draft.clientId) add('client_id', 'fail', 'No client ID.', 'Import the manifest, or copy the Application (client) ID from the app’s Overview page.');
    else add('client_id', 'pass', 'Client ID ' + draft.clientId + '.');

    const c = draft.credential;
    if (!c) add('credential', 'fail', 'No credential.', 'Generate a certificate (recommended) or enter a client secret.');
    else if (c.method === 'secret') {
      let ok = false;
      try { ok = boundedFile(c.secretFile, 8192, true).length > 0; } catch { ok = false; }
      const expired = m?.passwordCredentials?.length && m.passwordCredentials.every(p => p.endDateTime && Date.parse(p.endDateTime) < now());
      if (!ok) add('credential', 'fail', 'The stored client secret is missing or not private.', 'Enter the client secret again.');
      else if (expired) add('credential', 'warn', 'Every client secret in the imported manifest has expired.', 'Create a new client secret in Entra and enter it here.');
      else add('credential', 'pass', 'Client secret stored on the Border (0600). Prefer a certificate for production.');
    } else {
      try {
        const cert = new X509Certificate(certificateBytes(c.certificateFile));
        const key = createPrivateKey(boundedFile(c.keyFile, 32_768, true));
        const meta = certificateMeta(c.certificateFile);
        if (key.asymmetricKeyType !== 'rsa' || key.asymmetricKeyDetails?.modulusLength < 2048 || !cert.checkPrivateKey(key))
          add('credential', 'fail', 'The certificate does not match an RSA key of at least 2048 bits.', 'Generate a new certificate.');
        else if (Date.parse(meta.notAfter) <= now() || Date.parse(meta.notBefore) > now())
          add('credential', 'fail', 'The certificate is not valid now (valid ' + meta.notBefore + ' to ' + meta.notAfter + ').', 'Generate a new certificate and upload it to Entra.');
        else {
          const uploaded = m ? m.keyCredentials.some(k => typeof k.customKeyIdentifier === 'string' && (k.customKeyIdentifier.toUpperCase() === meta.sha1
            || Buffer.from(k.customKeyIdentifier, 'base64').toString('hex').toUpperCase() === meta.sha1)) : null;
          const soon = Date.parse(meta.notAfter) - now() < 30 * 86_400_000;
          if (uploaded === false) add('credential', 'warn', 'Certificate ' + meta.sha1 + ' is not in the imported manifest.', 'Upload the certificate under Certificates & secrets, then import the manifest again.');
          else if (soon) add('credential', 'warn', 'The certificate expires on ' + meta.notAfter + '.', 'Generate a new certificate soon and upload it.');
          else add('credential', 'pass', 'Certificate ' + meta.sha1 + (uploaded ? ', present in the manifest.' : '.'));
        }
      } catch { add('credential', 'fail', 'The certificate or key file is missing or not private.', 'Generate a new certificate.'); }
    }

    let row = null;
    if (draft.tenantId && draft.clientId && c) {
      try { row = rowFor(draft); providerEntry(row, loginOrigin, { request }); add('provider_config', 'pass', 'The spec 205 Entra adapter accepts this provider.'); }
      catch { add('provider_config', 'fail', 'The spec 205 Entra adapter refused this provider row.', 'Check the tenant ID, client ID, credential and mappings above.'); }
    } else add('provider_config', 'not_checked', 'Complete the tenant ID, client ID and credential first.');

    if (draft.tenantId) {
      const issuer = M.entraIssuer(draft.tenantId);
      try {
        const doc = await request(issuer + '/.well-known/openid-configuration');
        const endpoints = [doc?.authorization_endpoint, doc?.token_endpoint, doc?.jwks_uri];
        const method = c?.method === 'secret' ? 'client_secret_post' : 'private_key_jwt';
        if (!object(doc) || doc.issuer !== issuer) add('discovery', 'fail', 'Discovery returned a different issuer. Expected ' + issuer + '.', 'Check the tenant ID. Use the tenant GUID, not a domain name.');
        else if (!endpoints.every(u => { try { return new URL(u).origin === LOGIN; } catch { return false; } }))
          add('discovery', 'fail', 'Discovery lists endpoints outside ' + LOGIN + '.', 'This Border only accepts Entra public cloud endpoints.');
        else if (!Array.isArray(doc.token_endpoint_auth_methods_supported) || !doc.token_endpoint_auth_methods_supported.includes(method))
          add('discovery', 'fail', 'The tenant does not advertise ' + method + '.', 'Use the other credential type.');
        else {
          const jwks = await request(doc.jwks_uri);
          if (!Array.isArray(jwks?.keys) || !jwks.keys.length) add('discovery', 'fail', 'The tenant published no signing keys.', 'Run Validate again later.');
          else add('discovery', 'pass', 'Tenant discovery, issuer, endpoints, ' + method + ' and ' + jwks.keys.length + ' signing keys verified.');
        }
      } catch (error) {
        if (['sso_upstream_unavailable', 'sso_upstream_throttled'].includes(error?.message))
          add('discovery', 'fail', 'The Border could not reach ' + LOGIN + '.', 'Check DNS, the outbound proxy and HTTPS from the Border host.');
        else add('discovery', 'fail', 'Entra returned no OpenID configuration for this tenant ID.', 'Check the Directory (tenant) ID.');
      }
    } else add('discovery', 'not_checked', 'Enter the tenant ID first.');

    if (!m) {
      for (const id of ['redirect_uri', 'signout_uri', 'logout_url', 'sign_in_audience'])
        add(id, id === 'redirect_uri' ? 'warn' : 'not_checked', id === 'redirect_uri' ? 'Not checked without a manifest. The test sign-in proves it.' : 'Import the manifest to check this.',
          id === 'redirect_uri' ? 'Register ' + urls.callback + ' under Authentication → Web.' : undefined);
    } else {
      if (m.webRedirectUris.includes(urls.callback)) add('redirect_uri', 'pass', urls.callback + ' is a Web redirect URI.');
      else if (m.otherRedirectUris.some(r => r.url === urls.callback)) add('redirect_uri', 'fail', 'The callback is registered under a SPA or mobile platform.', 'Remove it there and add ' + urls.callback + ' under Authentication → Web.');
      else add('redirect_uri', 'fail', 'The callback is not registered.', 'Add ' + urls.callback + ' under Authentication → Web, then import the manifest again.');
      if (m.webRedirectUris.includes(urls.signedOut)) add('signout_uri', 'pass', urls.signedOut + ' is registered for the post-logout return.');
      else add('signout_uri', 'warn', 'The sign-out return is not registered. Sign-out from Entra will end on a generic Microsoft page.', 'Add ' + urls.signedOut + ' as a Web redirect URI.');
      if (m.logoutUrl && m.logoutUrl !== urls.signedOut) add('logout_url', 'warn', 'The front-channel logout URL points elsewhere. NetClaw does not use it.', 'Clear the Front-channel logout URL.');
      else add('logout_url', 'pass', 'No foreign front-channel logout URL.');
      if (!m.signInAudience || m.signInAudience === 'AzureADMyOrg') add('sign_in_audience', 'pass', 'Single tenant.');
      else add('sign_in_audience', 'warn', 'The app accepts ' + m.signInAudience + '. NetClaw still admits only the configured tenant.', 'Prefer "Accounts in this organizational directory only".');
    }

    if (!m) add('claims', groups.length || roles.length ? 'warn' : 'pass', groups.length || roles.length ? 'Not checked without a manifest. The test sign-in shows the claims.' : 'No group or role claims needed.');
    else {
      const problems = [], notes = [];
      if (groups.length) {
        const g = m.groupMembershipClaims;
        if (!g.length || g.includes('None') && g.length === 1) problems.push('groupMembershipClaims is None; set it to SecurityGroup');
        else if (g.length === 1 && g[0] === 'ApplicationGroup') notes.push('only groups assigned to the app are sent; assign each mapped group to the enterprise app');
        else if (g.length === 1 && g[0] === 'DirectoryRole') problems.push('groupMembershipClaims is DirectoryRole only; set it to SecurityGroup');
      }
      for (const r of roles) {
        const found = m.appRoles.find(a => a.value === r.id);
        if (!found) problems.push('app role ' + r.id + ' is not defined');
        else if (!found.isEnabled) problems.push('app role ' + r.id + ' is disabled');
        else if (!found.allowedMemberTypes.includes('User')) problems.push('app role ' + r.id + ' does not allow users');
      }
      if (problems.length) add('claims', 'fail', 'Claims: ' + problems.join('; ') + '.', 'Update the manifest (see Prepare) and import it again.');
      else if (notes.length) add('claims', 'warn', 'Claims: ' + notes.join('; ') + '.');
      else add('claims', 'pass', 'The manifest sends the claims the mappings need.');
    }
    if (!groups.length) add('permissions', 'pass', 'No API permission needed beyond openid and profile.');
    else if (!m) add('permissions', 'warn', 'Not checked without a manifest.', 'Add delegated Microsoft Graph User.Read for the group overage lookup.');
    else if (m.graphDelegatedScopes.includes(M.GRAPH_SCOPES['User.Read'])) add('permissions', 'pass', 'Delegated Microsoft Graph User.Read is present for the group overage lookup.');
    else add('permissions', 'warn', 'User.Read is missing. A person in more than 200 groups would be refused.', 'Add delegated Microsoft Graph User.Read (no admin consent needed).');

    const notes = [];
    if (draft.admission.mode === 'tenant' && draft.admission.jit) notes.push('every user in the tenant can sign in and receives an Operator account');
    if (draft.mappings.some(x => x.resourceRole === 'Administrator')) notes.push('a mapping grants the R17 resource Administrator role (every resource action)');
    if (notes.length) add('mappings', 'warn', 'Mappings: ' + notes.join('; ') + '.', 'Prefer mapped admission with a dedicated group or app role.');
    else add('mappings', 'pass', draft.admission.mode === 'prelinked' ? 'Only identities an administrator linked can sign in.' : 'Admission is limited to the mapped ' + (groups.some(x => x.admit) ? 'groups.' : 'app roles.'));
    return { digest: validationDigest(draft), at_ms: now(), ok: !checks.some(x => x.status === 'fail'), checks };
  }

  // ---------------------------------------------------------------- activation and rollback
  function swap(nextProviders) {
    const live = sso.providers;
    for (const [id, entry] of nextProviders) {
      const kept = live.get(id);
      if (!kept || kept.policyKey !== entry.policyKey || kept.clientId !== entry.clientId) live.set(id, entry);
    }
    for (const id of [...live.keys()]) if (!nextProviders.has(id)) live.delete(id);
  }
  function installDocument(doc, previousBytes, providerId, exactBytes = null) {
    const text = exactBytes ?? JSON.stringify(doc, null, 1);
    if (Buffer.byteLength(text) > 64 * 1024) fail('activation_invalid', { reason: 'too_large' }, 409);
    let parsed;
    try { parsed = parseSsoDocument(doc, { cluster, origin, request }); } catch { fail('activation_invalid', { reason: 'configuration_refused' }, 409); }
    if (previousBytes) {
      writePrivateAtomic(path.join(historyDir(), stamp() + '-' + providerId + '.json'), previousBytes);
      for (const old of history().slice(HISTORY_LIMIT)) fs.rmSync(path.join(historyDir(), old.id + '.json'), { force: true });
    }
    writePrivateAtomic(sso.configFile, text);
    swap(parsed.providers);
  }

  async function activate(draft, actor) {
    if (!sso?.configFile) fail('routes_required_for_activation', {}, 409);
    if (!validationCurrent(draft)) fail('validation_required', {}, 409);
    if (draft.test?.digest !== configDigest(draft) || draft.test?.ok !== true) fail('test_required', {}, 409);
    if (now() - draft.test.at_ms >= TEST_VALIDITY_MS) fail('test_expired', {}, 409);
    const active = activeDocument();
    const c = draft.credential, tag = stamp();
    const promoted = [];
    let credential = c;
    if (c.origin !== 'active') {
      const copy = (file, suffix) => {
        const target = path.join(base(), draft.providerId + '-' + tag + suffix);
        writePrivateAtomic(target, boundedFile(file, 32_768, true));
        promoted.push(target);
        return target;
      };
      credential = c.method === 'secret' ? { ...c, secretFile: copy(c.secretFile, '.secret') }
        : { ...c, keyFile: copy(c.keyFile, '.key.pem'), certificateFile: copy(c.certificateFile, '.cert.pem') };
    }
    const row = rowFor(draft, credential);
    const rows = [...active.doc.providers];
    const at = rows.findIndex(p => p.id === row.id);
    if (at >= 0) rows[at] = row; else rows.push(row);
    try { installDocument({ ...active.doc, providers: rows }, active.bytes, draft.providerId); }
    catch (error) { for (const f of promoted) fs.rmSync(f, { force: true }); throw error; }
    staged.clear();
    dropStaged(c);
    fs.rmSync(draftFile(), { force: true });
    audit('sso_wizard_activate', { actor, provider: draft.providerId, credential: c.method });
  }

  function rollback(actor) {
    if (!sso?.configFile) fail('routes_required_for_activation', {}, 409);
    const [entry] = history();
    if (!entry) fail('no_history', {}, 409);
    const file = path.join(historyDir(), entry.id + '.json');
    const bytes = boundedFile(file, 64 * 1024, true);
    let doc;
    try { doc = strictJson(bytes.toString('utf8')); } catch { fail('activation_invalid', { reason: 'history_unreadable' }, 409); }
    installDocument(doc, null, entry.providerId, bytes);   // byte-for-byte the saved file
    fs.rmSync(file, { force: true });
    staged.clear();
    audit('sso_wizard_rollback', { actor, provider: entry.providerId, entry: entry.id });
  }

  // ---------------------------------------------------------------- test sign-in result (called by sso-routes)
  function recordTest(result) {
    return serial(() => {
      const draft = readDraft();
      if (!draft || result.digest !== configDigest(draft)) return;
      let test;
      if (result.ok) {
        const ev = Array.isArray(result.identity?.entitlements) ? result.identity.entitlements : [];
        const present = (kind, id) => ev.some(e => e.kind === kind && e.id === id && e.present === true);
        const roles = draft.mappings.filter(m => m.kind === 'role').map(m => ({ id: m.id, present: present('role', m.id) }));
        const groupsSeen = draft.mappings.filter(m => m.kind === 'group').map(m => ({ id: m.id, present: present('group', m.id) }));
        const resourceRoles = [...new Set(draft.mappings.filter(m => m.resourceRole && present(m.kind, m.id)).map(m => m.resourceRole))];
        test = { digest: result.digest, at_ms: now(), ok: true, observed: {
          displayName: typeof result.identity.displayName === 'string' ? result.identity.displayName.slice(0, 96) : '',
          subjectDigest: sha256(String(result.identity.subject)).slice(0, 12), tenantMatched: true, admitted: true,
          account: draft.admission.mode === 'prelinked' ? 'An existing linked account is required.' : draft.admission.jit
            ? 'A new Operator account is created on first sign-in (JIT); an existing link is used if present.' : 'Only an existing linked account can sign in.',
          roles, groups: groupsSeen, resourceRoles } };
      } else {
        const stage = ['sso_upstream_unavailable', 'sso_upstream_throttled'].includes(result.code) ? 'unavailable' : Object.hasOwn(HINTS, result.stage) ? result.stage : 'input';
        test = { digest: result.digest, at_ms: now(), ok: false, stage, code: result.code, hint: HINTS[stage],
          ...(result.providerError ? { providerError: result.providerError } : {}) };
      }
      draft.test = test;
      saveDraft(draft);
      audit('sso_wizard_test_result', { actor: result.actor, provider: draft.providerId, ok: test.ok, ...(test.stage ? { stage: test.stage } : {}) });
    });
  }
  if (sso) sso.wizard = { staged, record: recordTest };

  // ---------------------------------------------------------------- actions
  async function handle(command, { actor, startTest }) {
    const b = body(command);
    return serial(async () => {
      switch (b.action) {
      case 'status': return { state: state() };
      case 'start': {
        const draft = fresh(replaceable(b.replace), b.providerId, b.label, 'new');
        commit(draft, actor, 'sso_wizard_start', { source: 'new' });
        return { state: state(draft) };
      }
      case 'load_active': {
        const previous = replaceable(b.replace);
        const row = activeRows().find(p => p.id === b.providerId);
        if (!row) fail('active_provider_not_found', {}, 404);
        const from = M.rowToDraft(row);
        const draft = fresh(previous, b.providerId, from.label, 'active');
        const norm = M.normalizeMapping(from.admission, from.mappings);
        Object.assign(draft, { tenantId: from.tenantId, clientId: from.clientId, ...norm,
          credential: { ...from.credential, origin: 'active', ...(from.credential.method === 'certificate' ? { certificate: certificateMeta(from.credential.certificateFile) } : {}) } });
        commit(draft, actor, 'sso_wizard_start', { source: 'active' });
        return { state: state(draft) };
      }
      case 'discard': {
        const draft = current(b.revision);
        dropStaged(draft.credential);
        fs.rmSync(draftFile(), { force: true });
        staged.clear();
        audit('sso_wizard_discard', { actor, provider: draft.providerId });
        return { state: state(null) };
      }
      case 'set_details': {
        const draft = current(b.revision);
        if (!['tenantId', 'clientId', 'label'].some(k => Object.hasOwn(b, k))) fail('invalid_wizard_request');
        if (Object.hasOwn(b, 'tenantId')) draft.tenantId = M.guid(b.tenantId) ?? fail('invalid_tenant_id');
        if (Object.hasOwn(b, 'clientId')) {
          const id = M.guid(b.clientId) ?? fail('invalid_client_id');
          if (draft.manifest && draft.manifest.appId !== id) fail('client_id_conflict', {}, 409);
          draft.clientId = id;
        }
        if (Object.hasOwn(b, 'label')) draft.label = M.validLabel(b.label) ? b.label : fail('invalid_label');
        commit(draft, actor);
        return { state: state(draft) };
      }
      case 'import_manifest': {
        const draft = current(b.revision);
        const record = M.parseManifest(b.manifest, { loginOrigin, providerId: draft.providerId });
        if (draft.clientId && draft.clientId !== record.appId) fail('client_id_conflict', {}, 409);
        draft.clientId = record.appId;
        draft.manifest = record;
        if (draft.source === 'new') draft.source = 'manifest';
        commit(draft, actor, 'sso_wizard_import', { format: record.format });
        return { state: state(draft) };
      }
      case 'import_export': {
        const previous = replaceable(b.replace);
        const x = M.parseExport(b.document);
        const draft = fresh(previous, x.providerId, x.label, 'export');
        Object.assign(draft, { tenantId: x.tenantId, clientId: x.clientId, admission: x.admission, mappings: x.mappings,
          imported: { loginOrigin: x.loginOrigin, sameLoginOrigin: x.loginOrigin === loginOrigin, credential: x.credential } });
        commit(draft, actor, 'sso_wizard_import', { format: M.EXPORT_FORMAT });
        return { state: state(draft) };
      }
      case 'credential': {
        const draft = current(b.revision);
        let credential;
        if (b.method === 'generate' && !Object.hasOwn(b, 'secret')) credential = await generateCertificate(draft);
        else if (b.method === 'secret') {
          if (typeof b.secret !== 'string' || !b.secret.length || b.secret.length > 1024 || /[\x00-\x1f\x7f]/.test(b.secret)) fail('invalid_secret');
          const file = path.join(wizardDir(), 'draft-' + randomBytes(9).toString('base64url') + '.secret');
          writePrivateAtomic(file, b.secret);
          credential = { method: 'secret', origin: 'entered', secretFile: file };
        } else fail('invalid_wizard_request');
        dropStaged(draft.credential);
        draft.credential = credential;
        commit(draft, actor, 'sso_wizard_credential', { method: credential.method });
        return { state: state(draft) };
      }
      case 'set_mapping': {
        const draft = current(b.revision);
        Object.assign(draft, M.normalizeMapping(b.admission, b.mappings));
        commit(draft, actor, 'sso_wizard_mapping', { mode: draft.admission.mode, count: draft.mappings.length });
        return { state: state(draft) };
      }
      case 'prepare': {
        const draft = readDraft() ?? fail('no_draft', {}, 409);
        const groups = !draft.mappings.length || draft.mappings.some(m => m.kind === 'group');
        const c = draft.credential;
        const certificate = c?.method === 'certificate' ? { pem: certificateBytes(c.certificateFile).toString('utf8'), ...certificateMeta(c.certificateFile),
          filename: 'netclaw-' + draft.providerId + '-sso.pem' } : null;
        return { urls: M.entraUrls(loginOrigin, draft.providerId), manifest: M.manifestFragment({ loginOrigin, providerId: draft.providerId, groups }),
          permissions: M.requiredPermissions({ groups }), appRoles: M.APP_ROLES, certificate,
          bindings: draft.tenantId && draft.clientId ? M.deriveBindings(draft, now()) : [] };
      }
      case 'validate': {
        const draft = current(b.revision);
        draft.validation = await validate(draft);
        commit(draft, actor, 'sso_wizard_validate', { ok: draft.validation.ok, failed: draft.validation.checks.filter(x => x.status === 'fail').map(x => x.id) });
        return { state: state(draft) };
      }
      case 'test': {
        const draft = current(b.revision);
        if (!sso || !startTest) fail('sso_routes_not_enabled', {}, 409);
        if (!validationCurrent(draft)) fail('validation_required', {}, 409);
        const digest = configDigest(draft);
        const entry = providerEntry(rowFor(draft), sso.loginOrigin, { request });
        const provider = { ...entry, policyKey: hash(entry.policyKey + '\u0000wizard\u0000' + digest) };
        staged.clear();
        staged.set(draft.providerId, provider);
        const started = await startTest(provider, { digest, actor });
        audit('sso_wizard_test_started', { actor, provider: draft.providerId });
        return started;
      }
      case 'activate': {
        const draft = current(b.revision);
        await activate(draft, actor);
        return { activated: true, providerId: draft.providerId, restartRequired: false, state: state(null) };
      }
      case 'rollback': rollback(actor); return { restored: true, state: state() };
      case 'export': {
        let source;
        if (b.source === 'draft' && !Object.hasOwn(b, 'providerId')) {
          source = readDraft() ?? fail('no_draft', {}, 409);
          if (!source.tenantId || !source.clientId) fail('draft_incomplete', {}, 409);
        } else if (b.source === 'active' && M.validProviderId(b.providerId)) {
          const row = activeRows().find(p => p.id === b.providerId) ?? fail('active_provider_not_found', {}, 404);
          const from = M.rowToDraft(row);
          source = { providerId: row.id, ...from, ...M.normalizeMapping(from.admission, from.mappings),
            credential: { method: from.credential.method, ...(from.credential.method === 'certificate' ? { certificate: certificateMeta(from.credential.certificateFile) } : {}) } };
        } else fail('invalid_wizard_request');
        const document = M.buildExport({ ...source, loginOrigin }, now());
        audit('sso_wizard_export', { actor, provider: source.providerId, source: b.source });
        return { document, filename: 'netclaw-entra-' + source.providerId + '-' + new Date(now()).toISOString().slice(0, 10) + '.json' };
      }
      case 'enable_routes': {
        if (sso) fail('sso_already_enabled', {}, 409);
        if (cluster) fail('cluster_requires_operator', {}, 409);
        const file = path.join(installation.home, 'netclaw-hud', 'sso.json');
        if (fs.existsSync(file)) fail('sso_file_exists', { next: ['python3 scripts/enterprise-setup.py hud-config --home ' + installation.home, 'Restart the protected HUD.'] }, 409);
        const keyFile = path.join(base(), 'grants.key');
        if (!fs.existsSync(keyFile)) writePrivateAtomic(keyFile, randomBytes(32));
        writePrivateAtomic(file, JSON.stringify({ schemaVersion: 1, loginOrigin: origin, keyFile, providers: [] }, null, 1));
        audit('sso_wizard_enable_routes', { actor });
        return { written: true, next: ['python3 scripts/enterprise-setup.py hud-config --home ' + installation.home, 'Restart the protected HUD.'] };
      }
      default: return fail('invalid_wizard_request');
      }
    });
  }
  return { handle, recordTest, staged, configDigest, validationDigest };
}
