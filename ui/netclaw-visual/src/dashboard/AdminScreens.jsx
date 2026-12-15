import React, { useState } from 'react';
import { adminScreens, auditQuery, retentionDraft } from './identity-model.js';
import EntraSsoWizard from './EntraSsoWizard.jsx';

// Spec 210 T031 (FR-012): administrator screens. The Border requires an identity administrator for
// every call and audits refusals; these screens only present what it returns.

const when = ms => ms ? new Date(ms).toISOString().replace('T', ' ').slice(0, 19) + ' UTC' : '—';

function AuditView({ call, busy, run }) {
  const [filters, setFilters] = useState({ actor: '', event: '', outcome: '', hours: '24' });
  const [page, setPage] = useState(null);
  const load = after => run(async () => {
    const query = { ...auditQuery(filters), ...(after ? { after } : {}) };
    setPage(await call(query));
  });
  const set = name => e => setFilters({ ...filters, [name]: e.target.value });
  return <section aria-label="Identity audit"><h3>Audit</h3>
    <fieldset disabled={busy}><legend>Filter</legend>
      <label>Actor<input value={filters.actor} onChange={set('actor')} maxLength={200}/></label>
      <label>Event contains<input value={filters.event} onChange={set('event')} maxLength={64}/></label>
      <label>Outcome<select value={filters.outcome} onChange={set('outcome')}>
        <option value="">Any</option><option value="ok">Completed</option><option value="refused">Refused</option></select></label>
      <label>Last hours<input type="number" min="1" value={filters.hours} onChange={set('hours')}/></label>
      <button onClick={() => load()}>Show audit</button>
    </fieldset>
    {page && <table><thead><tr><th>Time</th><th>Event</th><th>Actor</th><th>Target</th><th>Outcome</th></tr></thead>
      <tbody>{page.events.length === 0 ? <tr><td colSpan={5}>No matching events</td></tr> : page.events.map(row =>
        <tr key={row.seq}><td>{when(row.at_ms)}</td><td>{row.event}</td><td>{row.actor}</td><td>{row.target}</td>
          <td>{row.outcome === 'refused' ? 'Refused' : 'Completed'}</td></tr>)}</tbody></table>}
    {page?.next_after && <button disabled={busy} onClick={() => load(page.next_after)}>Next page</button>}
  </section>;
}

function RetentionSettings({ call, busy, run, notice }) {
  const [report, setReport] = useState(null), [days, setDays] = useState(null), [exportMode, setExport] = useState('directory');
  const load = () => run(async () => {
    const value = await call({ action: 'retention_read' });
    setReport(value);
    if (value.policy) { setDays({ ...value.policy.days }); setExport(value.policy.export || 'directory'); }
  });
  return <section aria-label="Retention"><h3>Retention</h3>
    <button disabled={busy} onClick={load}>Show retention</button>
    {report && !report.policy && <p role="alert">The retention file is invalid. Nothing is purged until it is fixed.</p>}
    {report?.alarms?.length > 0 && <p role="alert">Alarms: {report.alarms.join(', ')}</p>}
    {days && <form onSubmit={e => { e.preventDefault(); run(async () => {
      const policy = retentionDraft(days, exportMode);
      if (!window.confirm('Replace the retention policy? Shorter periods remove data at the next purge.')) return;
      await call({ action: 'retention_write', policy });
      notice('Retention policy saved.');
      const value = await call({ action: 'retention_read' }); setReport(value);
    }); }}>
      {Object.keys(days).map(store => <label key={store}>Keep {store} (days)
        <input type="number" min={store === 'audit' ? 7 : 1} max={3650} value={days[store]} disabled={busy}
          onChange={e => setDays({ ...days, [store]: e.target.value })}/></label>)}
      <label>Audit before pruning<select value={exportMode} disabled={busy} onChange={e => setExport(e.target.value)}>
        <option value="directory">Export to the private archive, then prune</option>
        <option value="none">Never prune audit locally</option></select></label>
      <button disabled={busy} type="submit">Save retention</button>
      <p className="muted">An HA group keeps one policy file per Border; change it on each Border with <code>scripts/retention-config.py</code>.</p>
    </form>}
  </section>;
}

function RecoveryStatus({ call, busy, run }) {
  const [status, setStatus] = useState(null);
  return <section aria-label="Break-glass recovery"><h3>Recovery</h3>
    <button disabled={busy} onClick={() => run(async () => setStatus(await call({ action: 'recovery_status' })))}>Show recovery status</button>
    {status && <dl>
      <dt>Custodians</dt><dd>{status.custodians} enrolled, {status.armed_custodians} with an unused factor</dd>
      <dt>Recovery window</dt><dd>{status.window_open ? 'Open' : 'Closed'}</dd>
      <dt>Last grant</dt><dd>{when(status.last_grant_at_ms)}</dd>
      <dt>Last administrator restore</dt><dd>{when(status.last_restore_at_ms)}</dd>
    </dl>}
    <p>Recovery is run on the Border host, never from a browser:</p>
    <pre>{'scripts/protected-owner.py open-recovery --name CUSTODIAN --scope restore-admin --reason "incident ref" --factor-file FACTOR --output GRANT\nscripts/protected-owner.py restore-admin --name ADMIN --grant-file GRANT'}</pre>
  </section>;
}

export default function AdminScreens({ api, principal, identityAdministration }) {
  const screens = adminScreens(principal, identityAdministration);
  const [open, setOpen] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState(''), [message, setMessage] = useState('');
  if (!screens.length) return null;
  const call = command => api.admin(principal.subject, command);
  const run = async work => {
    if (busy) return;
    setBusy(true); setError(''); setMessage('');
    try { await work(); } catch (failure) { setError(failure.code === 'retention_write_group_unsupported'
      ? 'This HA group keeps one retention policy per Border. Change it on each Border host.' : failure.message); }
    finally { setBusy(false); }
  };
  return <section className="panel" aria-label="Administration"><h2>Administration</h2>
    <div className="protected-actions" role="toolbar" aria-label="Administration screens">{screens.map(name => <button key={name} aria-pressed={open === name} onClick={() => { setOpen(open === name ? '' : name); setError(''); setMessage(''); }}>{name}</button>)}</div>
    {error && <p role="alert">{error}</p>}
    {message && <p role="status">{message}</p>}
    {open === 'Audit' && <AuditView call={call} busy={busy} run={run}/>}
    {open === 'Retention' && <RetentionSettings call={call} busy={busy} run={run} notice={setMessage}/>}
    {open === 'Recovery' && <RecoveryStatus call={call} busy={busy} run={run}/>}
    {open === 'Single sign-on' && <EntraSsoWizard api={api} principal={principal}/>}
  </section>;
}
