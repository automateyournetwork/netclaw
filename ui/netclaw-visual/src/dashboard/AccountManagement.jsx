import React, { useState } from 'react';

const labels = {
  link: 'Link external identity', unlink: 'Unlink external identity',
  add: 'Create account', update: 'Save account', disable: 'Disable account',
  enable: 'Enable account', revoke: 'Revoke sessions', 'reset-password': 'Reset password',
  'change-password': 'Change my password',
  'allow-password-fallback': 'Allow password fallback', 'revoke-password-fallback': 'Revoke password fallback',
};

export default function AccountManagement({ api, principal, onChangePassword, sso = false }) {
  const administrator = principal.roles.includes('owner');
  const [open, setOpen] = useState(false), [rows, setRows] = useState([]);
  const [action, setAction] = useState(''), [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false), [notice, setNotice] = useState('');
  // Spec 210 T031: linked sign-in (provider host and state, never the provider subject).
  const [links, setLinks] = useState(null);

  const refresh = async () => {
    setRows((await api.accounts()).accounts);
    if (sso && api.admin) {
      try { setLinks((await api.admin(principal.subject, { action: 'account_links' })).accounts); }
      catch { setLinks(null); }
    }
  };
  const show = async () => {
    setOpen(true); setNotice(''); setBusy(true);
    try { if (administrator) await refresh(); }
    catch { setNotice('Account directory unavailable. Reopen it to refresh.'); }
    finally { setBusy(false); }
  };
  const choose = (next, row = null) => { setAction(next); setSelected(row); setNotice(''); };
  const submit = async event => {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget, values = new FormData(form);
    const change = { action };
    if (action !== 'change-password') change.name = selected?.name ?? values.get('name');
    if (['link', 'unlink'].includes(action)) {
      change.issuer = values.get('issuer');
      change.subject = values.get('subject');
    }
    if (['add', 'update'].includes(action)) {
      change.display = values.get('display');
      change.admin = values.get('role') === 'admin';
    }
    if (['add', 'reset-password', 'change-password'].includes(action)) change.password = values.get('password');
    if (values.get('current_password')) change.current_password = values.get('current_password');
    const target = change.name || principal.display_name;
    const identity = change.issuer ? '\nIssuer: ' + change.issuer + '\nSubject: ' + change.subject : '';
    if (!window.confirm(labels[action] + ' for ' + target + '?' + identity)) return;
    setBusy(true); setNotice('');
    form.reset();
    try {
      await api.changeAccount(change);
      if (action === 'change-password' || (selected?.subject === principal.subject && action !== 'add')) {
        api.forget(); onChangePassword(); return;
      }
      setAction(''); setNotice(labels[action] + ' completed for ' + target + '.');
      if (administrator) await refresh();
    } catch (failure) {
      const messages = {
        last_administrator: 'At least one enabled identity administrator is required.',
        administrator_required: 'An identity administrator is required.',
        account_already_exists: 'That username is already in use.',
        invalid_credential: 'Check the current password and the new password length.',
      };
      setNotice(messages[failure.code] || (failure.uncertain
        ? 'Confirmation was lost. Refresh the account directory before repeating this change.'
        : 'The Border refused this account change. Check the account status and permissions.'));
    } finally { setBusy(false); }
  };
  if (!open) return <button onClick={show}>{administrator ? 'Manage Border accounts' : 'Manage my account'}</button>;
  const editing = ['add', 'update'].includes(action);
  const password = ['add', 'reset-password', 'change-password'].includes(action);
  return <section className="panel" aria-label="Border account management">
    <h2>{administrator ? 'Border accounts' : 'My account'}</h2>
    <button disabled={busy} onClick={() => { setOpen(false); setAction(''); setSelected(null); setRows([]); }}>Close</button>
    <button disabled={busy} onClick={() => choose('change-password')}>Change my password</button>
    {administrator && <>
      <button disabled={busy} onClick={() => choose('add')}>Create account</button>
      <button disabled={busy} onClick={show}>Refresh accounts</button>
      <table><thead><tr><th>Username</th><th>Display name</th><th>Role</th><th>Status</th>{links && <th>Linked sign-in</th>}<th>Actions</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.subject}><th scope="row">{row.name}</th><td>{row.display_name}</td>
          <td>{row.admin ? 'Identity administrator' : 'Operator'}</td><td>{row.disabled ? 'Disabled' : 'Enabled'}</td>
          {links && <td>{(links[row.name]?.links || []).length === 0 ? 'None' : links[row.name].links.map((link, i) =>
            <span key={i}>{link.issuer_host || 'provider'} · {link.state === 'refused' ? 'refused by provider' : 'active'}<br/></span>)}
            {links[row.name]?.password_fallback && <span>Password fallback allowed</span>}</td>}
          <td>{['update', row.disabled ? 'enable' : 'disable', 'revoke', ...(sso ? ['link', 'unlink'] : []),
            ...(links && links[row.name]?.links?.length ? [links[row.name].password_fallback ? 'revoke-password-fallback' : 'allow-password-fallback'] : []),
            ...(row.admin ? [] : ['reset-password'])].map(op =>
            <button key={op} disabled={busy} aria-label={(op === 'update' ? 'Edit account' : labels[op]) + ' ' + row.name}
              onClick={() => choose(op, row)}>{op === 'update' ? 'Edit' : labels[op]}</button>)}</td>
        </tr>)}</tbody></table>
    </>}
    {action && <form key={action + (selected?.subject || '')} onSubmit={submit} aria-label={labels[action]}>
      <h3>{labels[action]}{selected ? ' · ' + selected.name : ''}</h3>
      {action === 'add' && <label>Username<input name="name" pattern="[a-z][a-z0-9._\-]{0,63}" maxLength={64} autoComplete="off" required/></label>}
      {['link','unlink'].includes(action) && <>
        <label>External issuer<input name="issuer" required maxLength={2048} autoComplete="off" /></label>
        <label>External subject<input name="subject" required maxLength={255} autoComplete="off" /></label>
      </>}
      {editing && <><label>Display name<input name="display" defaultValue={selected?.display_name || ''} maxLength={200} required/></label>
        <label>Account role<select name="role" defaultValue={selected?.admin ? 'admin' : 'operator'}><option value="operator">Operator</option><option value="admin">Identity administrator</option></select></label></>}
      {(action === 'change-password' || (action === 'update' && selected?.admin && selected.subject === principal.subject)) &&
        <label>Current password<input name="current_password" type="password" autoComplete="current-password" required={action === 'change-password'}/></label>}
      {password && <label>New password<input name="password" type="password" minLength={15} maxLength={256} autoComplete="new-password" required/></label>}
      <button disabled={busy} type="submit">{labels[action]}</button>
      <button disabled={busy} type="button" onClick={() => choose('')}>Cancel</button>
    </form>}
    {notice && <p role="status">{notice}</p>}
  </section>;
}
