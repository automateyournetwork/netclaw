import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import NamedWorkspace from './NamedWorkspace.jsx';
import AccountManagement from './AccountManagement.jsx';
import { createProtectedOperationsApi } from '../shared/protected-operations-client.js';

export default function OwnerSessionGate({ enabled, installationId, cluster, identityAdministration, privateWorkspace, children }) {
  const [username, setUsername] = useState(''), [named, setNamed] = useState(true);
  const framed = window.top !== window.self;
  const [session, setSession] = useState(null), [ticket, setTicket] = useState(''), [busy, setBusy] = useState(true), [error, setError] = useState('');
  const lost = useCallback(() => setSession(null), []);
  const api = useMemo(() => createProtectedOperationsApi(installationId, lost, undefined, cluster), [installationId, lost, cluster]);
  useEffect(() => {
    let active = true; setSession(null); setTicket(''); setError(''); setBusy(true);
    if (!enabled || framed) { setBusy(false); return; }
    api.inspect().then(value => { if (active) setSession(value); }).catch(failure => { if (active && failure.status !== 401) setError(failure.message); }).finally(() => { if (active) setBusy(false); });
    return () => { active = false; api.forget(); };
  }, [api, enabled, framed]);
  const changes = useRef(null);
  useEffect(() => {
    if (!privateWorkspace || typeof BroadcastChannel === 'undefined') return;
    const channel = new BroadcastChannel('netclaw.session.' + installationId);
    changes.current = channel;
    channel.onmessage = () => { api.forget(); lost(); };
    return () => { changes.current = null; channel.close(); };
  }, [privateWorkspace, installationId, api, lost]);
  useEffect(() => {
    if (!session) return;
    let timer;
    const expire = () => { api.forget(); setSession(null); setError('Owner session expired. Sign in again to recover the same operation.'); };
    const activity = () => { clearTimeout(timer); timer = setTimeout(expire, Math.max(0, Math.min(30 * 60 * 1000, session.expires_ms - Date.now()))); };
    const verify = () => { if (!document.hidden) api.inspect().then(value => { if (value.principal.subject !== session.principal.subject) expire(); else setSession(value); }).catch(() => expire()); };
    activity(); window.addEventListener('pointerdown', activity); window.addEventListener('keydown', activity); window.addEventListener('focus', verify);
    return () => { clearTimeout(timer); window.removeEventListener('pointerdown', activity); window.removeEventListener('keydown', activity); window.removeEventListener('focus', verify); };
  }, [api, session]);
  if (!enabled) return <p>Protected operations are not enabled for this installation.</p>;
  if (framed) return <p>Open the HUD directly in a top-level browser window to use protected operations.</p>;
  const signIn = async event => {
    event.preventDefault(); if (busy) return;
    const submitted = ticket; setTicket(''); setBusy(true); setError('');
    try { const nextSession = named ? await api.loginNamed(username, submitted) : await api.login(submitted); setSession(nextSession); changes.current?.postMessage('changed'); } catch (failure) { setError(failure.message); } finally { setBusy(false); }
  };
  return <section className="protected-operations" aria-label="Owner-approved operations">
    {error && <p role="alert">{error}</p>}
    {session ? <><div className="owner-session"><p>Signed in as <strong>{session.principal.display_name}</strong> · {session.principal.subject}</p><button onClick={async () => { setError(''); try { await api.logout(); changes.current?.postMessage('changed'); } catch (failure) { setError(failure.message); } }}>Sign out</button></div>{identityAdministration && <AccountManagement key={session.principal.subject} api={api} principal={session.principal} onChangePassword={lost} />}{privateWorkspace && identityAdministration && <NamedWorkspace key={session.principal.subject} api={api} subject={session.principal.subject} />}{children({ api, session })}</> : <section className="panel"><h2>Sign in to the Border</h2>
      {!cluster && <label>Sign-in method<select value={named ? 'named' : 'ticket'} onChange={event => {setNamed(event.target.value === 'named'); setTicket('');}}>
        <option value="named">Named account</option><option value="ticket">Legacy owner ticket</option></select></label>}
      <form onSubmit={signIn}>
        {named && <label>Username<input value={username} onChange={event => setUsername(event.target.value)} autoComplete="username" required disabled={busy}/></label>}
        <label>{named ? 'Password' : 'One-time owner ticket'}<input type="password" value={ticket} onChange={event => setTicket(event.target.value)} autoComplete={named ? 'current-password' : 'off'} required disabled={busy}/></label>
        <button className="primary" type="submit" disabled={busy || !ticket}>{busy ? 'Checking session…' : 'Sign in'}</button>
      </form><p className="muted">For emergency recovery, contact a named custodian with access to this Border’s local management console.</p></section>}
  </section>;
}
