import React, { useEffect, useRef, useState } from 'react';
import { ADMISSION_MODES, CHECK_LABELS, RESOURCE_ROLE_CHOICES, STATUS_LABELS, blankMapping, certificateDer, cleanMappings,
  editorRows, nextStep, pretty, wizardMessage } from './sso-wizard-model.js';

// Spec 227: guided Microsoft Entra ID setup. The Border keeps the draft, checks every value again,
// and never returns a secret; this screen only presents what it returns.

function download(content, filename, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement('a');
  a.href = url; a.download = filename; a.rel = 'noopener';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function Copy({ value, label = 'Copy' }) {
  const [done, setDone] = useState(false);
  return <button type="button" onClick={async () => { try { await navigator.clipboard.writeText(value); setDone(true); setTimeout(() => setDone(false), 1500); } catch { /* clipboard denied */ } }}>{done ? 'Copied' : label}</button>;
}
function Value({ label, value }) {
  return <div className="sso-value"><dt>{label}</dt><dd><code>{value}</code> <Copy value={value}/></dd></div>;
}
const readFile = file => file.size > 160 * 1024 ? Promise.reject(Object.assign(Error('The file is too large.'), { code: 'manifest_too_large' })) : file.text();

function Checks({ validation }) {
  if (!validation) return null;
  return <table aria-label="Validation results"><thead><tr><th>Check</th><th>Result</th><th>Details</th></tr></thead><tbody>
    {validation.checks.map(c => <tr key={c.id} className={'check-' + c.status}><td>{CHECK_LABELS[c.id] ?? c.id}</td><td>{STATUS_LABELS[c.status]}</td>
      <td>{c.message}{c.fix && <><br/><strong>Fix:</strong> {c.fix}</>}</td></tr>)}
  </tbody></table>;
}

function TestResult({ test, current }) {
  if (!test) return <p>No test sign-in yet.</p>;
  const when = new Date(test.at_ms).toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
  return <section aria-label="Test sign-in result">
    <p role="status">{test.ok ? 'Test sign-in succeeded' : 'Test sign-in failed'} at {when}{current ? '' : ' (for an earlier draft; test again)'}.</p>
    {test.ok ? <dl>
      <dt>Signed in as</dt><dd>{test.observed.displayName} (subject digest {test.observed.subjectDigest})</dd>
      <dt>NetClaw account</dt><dd>{test.observed.account}</dd>
      {test.observed.roles.length > 0 && <><dt>Mapped app roles</dt><dd>{test.observed.roles.map(r => r.id + (r.present ? ' (held)' : ' (not held)')).join(', ')}</dd></>}
      {test.observed.groups.length > 0 && <><dt>Mapped groups</dt><dd>{test.observed.groups.map(g => g.id + (g.present ? ' (member)' : ' (not a member)')).join(', ')}</dd></>}
      <dt>R17 roles that would apply</dt><dd>{test.observed.resourceRoles.length ? test.observed.resourceRoles.join(', ') : 'None'} (after the bindings are applied in Named access)</dd>
    </dl> : <p>Stage: <strong>{test.stage}</strong>{test.code ? ' (' + test.code + (test.providerError ? ', ' + test.providerError : '') + ')' : ''}. {test.hint}</p>}
  </section>;
}

export default function EntraSsoWizard({ api, principal }) {
  const [state, setState] = useState(null), [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [prep, setPrep] = useState(null), [start, setStart] = useState({ providerId: 'entra', label: 'Microsoft' });
  const [manifest, setManifest] = useState(''), [details, setDetails] = useState({ tenantId: '', clientId: '', label: '' });
  const [admission, setAdmission] = useState({ mode: 'tenant', jit: true }), [rows, setRows] = useState([]);
  const secretRef = useRef(null), live = useRef(true);
  const call = command => api.ssoWizard(principal.subject, command);
  const adopt = value => {
    if (!live.current || !value?.state) return value;
    const s = value.state; setState(s);
    if (s.draft) {
      setDetails({ tenantId: s.draft.tenantId ?? '', clientId: s.draft.clientId ?? '', label: s.draft.label });
      setAdmission(s.draft.admission); setRows(editorRows(s.draft.mappings));
    } else setPrep(null);
    return value;
  };
  const run = async (work, success) => {
    if (busy) return;
    setBusy(true); setError(''); setNotice('');
    try { await work(); if (success) setNotice(success); }
    catch (failure) {
      setError(wizardMessage(failure));
      if (failure?.details?.code === 'draft_revision_changed') { try { adopt(await call({ action: 'status' })); } catch { /* shown above */ } }
    } finally { if (live.current) setBusy(false); }
  };
  const revision = () => state?.revision ?? 0;
  const act = (command, success) => run(async () => adopt(await call(command)), success);
  const actRev = (command, success) => act({ ...command, revision: revision() }, success);
  const refreshPrep = () => run(async () => setPrep(await call({ action: 'prepare' })));
  useEffect(() => { live.current = true; act({ action: 'status' }); return () => { live.current = false; }; }, []);

  if (!state) return <section aria-label="Single sign-on"><h3>Single sign-on</h3>{error ? <p role="alert">{error}</p> : <p>Loading…</p>}</section>;
  const d = state.draft;
  const entraActive = state.active.filter(p => p.kind === 'entra');
  return <section aria-label="Single sign-on"><h3>Single sign-on · Microsoft Entra ID</h3>
    <p className="muted">The Border checks every value. It never changes your Entra tenant and asks for no admin-consent permission. Until you activate, the current sign-in configuration stays in use.</p>
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <p><strong>Next:</strong> {nextStep(state)}</p>

    <section aria-label="Active configuration"><h4>Active on this Border</h4>
      {state.active.length ? <ul>{state.active.map(p => <li key={p.id}>{p.label} ({p.kind}, <code>{p.id}</code>)
        {p.kind === 'entra' && <> <button disabled={busy} onClick={() => run(async () => { const x = await call({ action: 'export', source: 'active', providerId: p.id }); download(pretty(x.document), x.filename); }, 'Export downloaded.')}>Export</button></>}</li>)}</ul>
        : <p>{state.routes ? 'Sign-in routes are on, with no provider yet.' : 'Single sign-on is not enabled on this Border.'}</p>}
      {!state.routes && <><button disabled={busy || state.cluster} onClick={() => run(async () => { const x = await call({ action: 'enable_routes' }); setNotice('Base SSO file written. On the Border host: ' + x.next.join(' Then: ')); })}>Enable sign-in routes</button>
        {state.cluster && <p className="muted">An HA group adds its first provider on each Border with <code>scripts/enterprise-setup.py add-provider</code>.</p>}</>}
      {state.history.length > 0 && <p>Last change: {state.history[0].id} ({state.history[0].providerId}). <button disabled={busy} onClick={() => {
        if (window.confirm('Restore the SSO configuration saved before ' + state.history[0].id + '? Sign-ins in progress for the changed provider must start again.')) act({ action: 'rollback' }, 'Previous configuration restored.');
      }}>Roll back</button></p>}
    </section>

    {!d ? <section aria-label="Start"><h4>Start</h4>
      <fieldset disabled={busy}><legend>New Entra draft</legend>
        <label>Provider ID<input value={start.providerId} maxLength={32} onChange={e => setStart({ ...start, providerId: e.target.value })}/></label>
        <label>Button label<input value={start.label} maxLength={80} onChange={e => setStart({ ...start, label: e.target.value })}/></label>
        <button onClick={() => act({ action: 'start', ...start }, 'Draft started.')}>New Entra draft</button>
      </fieldset>
      {entraActive.length > 0 && <fieldset disabled={busy}><legend>Edit an active provider</legend>{entraActive.map(p =>
        <button key={p.id} onClick={() => act({ action: 'load_active', providerId: p.id }, 'Active configuration loaded into a draft.')}>Load {p.label}</button>)}</fieldset>}
      <fieldset disabled={busy}><legend>Import a NetClaw export</legend>
        <input type="file" accept="application/json,.json" aria-label="NetClaw export file" onChange={e => { const f = e.target.files?.[0]; if (f) run(async () => adopt(await call({ action: 'import_export', document: await readFile(f) })), 'Export imported. Add a credential for this Border.'); }}/>
      </fieldset>
    </section> : <>
      <section aria-label="Registration values"><h4>1 · Register in Entra</h4>
        <dl><Value label="Web redirect URI (sign-in)" value={d.urls.callback}/><Value label="Web redirect URI (sign-out return)" value={d.urls.signedOut}/></dl>
        <p className="muted">Register both under <em>Authentication → Web</em>. Leave the front-channel logout URL empty. Draft <code>{d.providerId}</code>, source {d.source}.</p>
        <button disabled={busy} onClick={refreshPrep}>Show manifest, permissions and certificate</button>
        {prep && <>
          <h5>Required permissions</h5>
          <table><thead><tr><th>API</th><th>Permission</th><th>Type</th><th>Admin consent</th><th>Purpose</th></tr></thead><tbody>
            {prep.permissions.map(p => <tr key={p.permission}><td>{p.api}</td><td>{p.permission}</td><td>{p.type}</td><td>{p.adminConsent ? 'Yes' : 'No'}</td><td>{p.purpose}</td></tr>)}</tbody></table>
          <h5>Manifest fragment (Microsoft Graph format)</h5>
          <p className="muted">Merge these properties into the app's manifest. The six app roles have fixed IDs, so applying them again changes nothing.</p>
          <pre>{pretty(prep.manifest)}</pre>
          <Copy value={pretty(prep.manifest)} label="Copy manifest fragment"/> <button onClick={() => download(pretty(prep.manifest), 'netclaw-' + d.providerId + '-manifest-fragment.json')}>Download</button>
          {prep.certificate && <><h5>Certificate to upload</h5>
            <dl><Value label="SHA-1 thumbprint (shown by Entra)" value={prep.certificate.sha1}/><Value label="SHA-256" value={prep.certificate.sha256}/>
              <div className="sso-value"><dt>Valid until</dt><dd>{prep.certificate.notAfter}</dd></div></dl>
            <button onClick={() => download(prep.certificate.pem, prep.certificate.filename, 'application/x-pem-file')}>Download .pem</button>{' '}
            <button onClick={() => download(certificateDer(prep.certificate.pem), prep.certificate.filename.replace(/\.pem$/, '.cer'), 'application/pkix-cert')}>Download .cer</button></>}
        </>}
      </section>

      <section aria-label="Import manifest"><h4>2 · Import the app manifest (optional)</h4>
        {d.manifest && <p>Imported: {d.manifest.format === 'aad-graph' ? 'legacy Azure AD Graph' : 'Microsoft Graph'} format, app {d.manifest.displayName ?? d.manifest.appId}, {d.manifest.appRoles.length} app roles, {d.manifest.webRedirectUris.length} Web redirect URIs.
          {d.manifest.warnings.length > 0 && <ul>{d.manifest.warnings.map(w => <li key={w.code}>{w.message}</li>)}</ul>}</p>}
        <fieldset disabled={busy}>
          <input type="file" accept="application/json,.json" aria-label="Manifest file" onChange={e => { const f = e.target.files?.[0]; if (f) run(async () => adopt(await call({ action: 'import_manifest', revision: revision(), manifest: await readFile(f) })), 'Manifest imported.'); }}/>
          <label>Or paste the manifest<textarea rows="4" spellCheck={false} value={manifest} onChange={e => setManifest(e.target.value)}/></label>
          <button disabled={!manifest.trim()} onClick={() => { const text = manifest; setManifest(''); actRev({ action: 'import_manifest', manifest: text }, 'Manifest imported.'); }}>Import manifest</button>
        </fieldset>
      </section>

      <section aria-label="Application details"><h4>3 · Application</h4>
        {d.imported && <p className="muted">Imported from a NetClaw export{d.imported.sameLoginOrigin ? '' : ' made for ' + d.imported.loginOrigin + ': register this Border’s redirect URIs too'}.</p>}
        <fieldset disabled={busy}>
          <label>Directory (tenant) ID<input value={details.tenantId} onChange={e => setDetails({ ...details, tenantId: e.target.value.trim() })}/></label>
          <label>Application (client) ID<input value={details.clientId} onChange={e => setDetails({ ...details, clientId: e.target.value.trim() })}/></label>
          <label>Button label<input value={details.label} maxLength={80} onChange={e => setDetails({ ...details, label: e.target.value })}/></label>
          <button onClick={() => {
            const change = {};
            if (details.tenantId && details.tenantId !== d.tenantId) change.tenantId = details.tenantId;
            if (details.clientId && details.clientId !== d.clientId) change.clientId = details.clientId;
            if (details.label !== d.label) change.label = details.label;
            if (Object.keys(change).length) actRev({ action: 'set_details', ...change }, 'Saved.');
          }}>Save</button>
        </fieldset>
      </section>

      <section aria-label="Credential"><h4>4 · Credential</h4>
        {d.credential ? <p>{d.credential.method === 'certificate' ? 'Certificate' : 'Client secret'} ({d.credential.origin}){d.credential.ready ? '' : ', missing on the Border'}{d.credential.certificate ? ', SHA-1 ' + d.credential.certificate.sha1 + ', valid until ' + d.credential.certificate.notAfter : ''}.</p> : <p>No credential yet.</p>}
        <fieldset disabled={busy}>
          <button onClick={() => actRev({ action: 'credential', method: 'generate' }, 'Certificate generated. Download it above and upload it to Entra.')}>Generate certificate (recommended)</button>
          <label>Or client secret value<input ref={secretRef} type="password" autoComplete="off" maxLength={1024}/></label>
          <button onClick={() => { const value = secretRef.current.value; secretRef.current.value = ''; if (value) actRev({ action: 'credential', method: 'secret', secret: value }, 'Client secret stored on the Border. It will not be shown again.'); }}>Store client secret</button>
        </fieldset>
      </section>

      <section aria-label="Mappings"><h4>5 · Who can sign in, and what they get</h4>
        <p className="muted">A new person gets an ordinary Operator account. Single sign-on never makes anyone an identity administrator. R17 roles take effect after you apply the bindings in Named access.</p>
        <fieldset disabled={busy}>
          <label>Admission<select value={admission.mode} onChange={e => setAdmission({ mode: e.target.value, jit: e.target.value === 'prelinked' ? false : admission.jit })}>
            {ADMISSION_MODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
          <label><input type="checkbox" checked={admission.jit} disabled={admission.mode === 'prelinked'} onChange={e => setAdmission({ ...admission, jit: e.target.checked })}/> Create an Operator account on first sign-in</label>
          <table><thead><tr><th>Kind</th><th>Group object ID or app-role value</th><th>Note</th><th>Admits</th><th>R17 role</th><th/></tr></thead><tbody>
            {rows.map((r, i) => { const set = patch => setRows(rows.map((x, j) => j === i ? { ...x, ...patch } : x)); return <tr key={i}>
              <td><select value={r.kind} onChange={e => set({ kind: e.target.value })}><option value="group">Group</option><option value="role">App role</option></select></td>
              <td><input value={r.id} onChange={e => set({ id: e.target.value })}/></td>
              <td><input value={r.label} maxLength={80} onChange={e => set({ label: e.target.value })}/></td>
              <td><input type="checkbox" checked={r.admit} disabled={admission.mode !== 'mapped'} onChange={e => set({ admit: e.target.checked })}/></td>
              <td><select value={r.resourceRole} onChange={e => set({ resourceRole: e.target.value })}>{RESOURCE_ROLE_CHOICES.map(v => <option key={v} value={v}>{v || 'None'}</option>)}</select></td>
              <td><button onClick={() => setRows(rows.filter((_, j) => j !== i))}>Remove</button></td></tr>; })}
          </tbody></table>
          <button onClick={() => setRows([...rows, blankMapping()])}>Add mapping</button>{' '}
          <button onClick={() => actRev({ action: 'set_mapping', admission, mappings: cleanMappings(rows).map(m => admission.mode === 'mapped' ? m : { ...m, admit: false }) }, 'Mappings saved.')}>Save mappings</button>
        </fieldset>
        {prep?.bindings?.length > 0 && <><h5>Suggested Named access bindings</h5><pre>{pretty(prep.bindings)}</pre><Copy value={pretty(prep.bindings)} label="Copy bindings"/></>}
      </section>

      <section aria-label="Validate and test"><h4>6 · Validate and test</h4>
        <button disabled={busy} onClick={() => actRev({ action: 'validate' })}>Validate</button>
        <Checks validation={d.validation}/>
        {d.validation && !d.validationCurrent && <p>The draft changed after this validation. Validate again.</p>}
        <p><button disabled={busy || !d.validationCurrent || !state.routes} onClick={() => run(async () => {
          const { authorizationUrl } = await call({ action: 'test', revision: revision() });
          const target = new URL(authorizationUrl);
          if (target.origin !== window.location.origin) throw Error('Invalid sign-in destination.');
          window.location.assign(target.href);
        })}>Test sign-in</button> Sign in with a test account. No NetClaw session is created.</p>
        <TestResult test={d.test} current={d.testCurrent}/>
      </section>

      <section aria-label="Activate"><h4>7 · Activate</h4>
        <button disabled={busy || !d.activatable} onClick={() => {
          if (window.confirm('Activate ' + d.label + '? The current SSO file is saved for roll back. Sign-ins in progress for this provider must start again.')) act({ action: 'activate', revision: revision() }, 'Activated.');
        }}>Activate</button>{' '}
        <button disabled={busy} onClick={() => run(async () => { const x = await call({ action: 'export', source: 'draft' }); download(pretty(x.document), x.filename); }, 'Export downloaded.')}>Export draft</button>{' '}
        <button disabled={busy} onClick={() => { if (window.confirm('Discard this draft and its staged credential?')) actRev({ action: 'discard' }, 'Draft discarded.'); }}>Discard draft</button>
      </section>
    </>}
  </section>;
}
