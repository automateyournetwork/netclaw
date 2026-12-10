import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import ResourceAccess from './ResourceAccess.jsx';
import NamedWorkspace from './NamedWorkspace.jsx';
import AccountManagement from './AccountManagement.jsx';
import AdminScreens from './AdminScreens.jsx';
import IdentityBar from './IdentityBar.jsx';
import { availableActions } from '../shared/access-review.js';
import { createProtectedOperationsApi } from '../shared/protected-operations-client.js';

export default function OwnerSessionGate({ enabled, installationId, cluster, sso, identityAdministration, privateWorkspace, resourceAuthorization, children }) {
  const [username, setUsername] = useState(''), [named, setNamed] = useState(true);
  const framed = window.top !== window.self;
  const [session, setSession] = useState(null), [ticket, setTicket] = useState(''), [busy, setBusy] = useState(true), [error, setError] = useState('');
  const lost = useCallback(() => setSession(null), []);
  // Spec 209 BDR-29: the Border reports resource authorization in the signed-in
  // session, not the public runtime. The server still enforces it.
  const resourceCapable = Boolean(resourceAuthorization || identityAdministration);
  const api = useMemo(() => createProtectedOperationsApi(installationId, lost, undefined, cluster, resourceCapable), [installationId, lost, cluster, resourceCapable]);
  useEffect(() => {
    let active = true; setSession(null); setTicket(''); setError(''); setBusy(true);
    if (!enabled || framed) { setBusy(false); return; }
    api.inspect().then(value => { if (active) setSession(value); }).catch(failure => { if (active && failure.status !== 401) setError(failure.message); }).finally(() => { if (active) setBusy(false); });
    return () => { active = false; api.forget(); };
  }, [api, enabled, framed]);
  const [providerLogout, setProviderLogout] = useState('');
  const [providers, setProviders] = useState([]);
  useEffect(() => {
    let active = true;
    setProviders([]);
    if (sso && enabled && !framed) {
      api.ssoProviders().then(values => { if (active) setProviders(values); })
        .catch(() => { if (active) setError('Unable to load Border sign-in providers.'); });
    }
    return () => { active = false; };
  }, [sso, enabled, framed, api]);
  // Spec 210 T021: resource roles for the identity bar, from this session's capabilities.
  const [actions, setActions] = useState(null);
  const subject = session?.principal?.subject;
  const resourceSession = Boolean(session && session.principal.issuer === 'local' && (resourceAuthorization || session.resource_authorization === true) && identityAdministration);
  useEffect(() => {
    let live = true; setActions(null);
    if (subject && resourceSession) api.access(subject, { action: 'capabilities' }).then(value => { if (live) setActions(availableActions(value)); }).catch(() => { if (live) setActions(null); });
    return () => { live = false; };
  }, [api, subject, resourceSession]);
  const changes = useRef(null);
  useEffect(() => {
    if (!(privateWorkspace || resourceCapable) || typeof BroadcastChannel === 'undefined') return;
    const channel = new BroadcastChannel('netclaw.session.' + installationId);
    changes.current = channel;
    channel.onmessage = () => { api.forget(); lost(); };
    return () => { changes.current = null; channel.close(); };
  }, [privateWorkspace, resourceCapable, installationId, api, lost]);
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
    const submitted = ticket; setProviderLogout(''); setTicket(''); setBusy(true); setError('');
    try { const nextSession = named ? await api.loginNamed(username, submitted) : await api.login(submitted); setSession(nextSession); changes.current?.postMessage('changed'); } catch (failure) { setError(failure.message); } finally { setBusy(false); }
  };
  const enterProvider = async (provider, renew = false) => {
    setBusy(true); setTicket(''); setError(''); setProviderLogout('');
    try { window.location.assign(await api.ssoStart(provider, renew)); }
    catch (failure) { setError(failure.message); setBusy(false); }
  };
  return <section className="protected-operations" aria-label="Owner-approved operations">
    {error && <p role="alert">{error}</p>}
    {session ? <><div className="owner-session"><IdentityBar session={session} providers={providers} actions={actions}/><button onClick={async () => { setError(''); setProviderLogout(''); try {
      const result = await api.logout();
      changes.current?.postMessage('changed');
      if (sso && result?.providerLogoutUrl) {
        const destination = new URL(result.providerLogoutUrl);
        if (destination.protocol === 'https:' && destination.origin === window.location.origin && !destination.username && !destination.password && !destination.hash) setProviderLogout(destination.href);
      }
    } catch (failure) { setError(failure.message); } }}>Sign out</button>{providers.filter(p => p.id === session.sso_provider).map(p => <button key={p.id} disabled={busy} onClick={() => enterProvider(p.id,true)}>Renew with {p.label}</button>)}</div>{identityAdministration && <AdminScreens key={'admin.'+session.principal.subject} api={api} principal={session.principal} identityAdministration={identityAdministration}/>}{identityAdministration && <AccountManagement sso={sso} key={session.principal.subject} api={api} principal={session.principal} onChangePassword={lost} />}{(resourceAuthorization || session.resource_authorization === true) && identityAdministration && session.principal.issuer === 'local' && <ResourceAccess key={"access."+session.principal.subject} api={api} subject={session.principal.subject} />}{privateWorkspace && identityAdministration && <NamedWorkspace key={session.principal.subject} api={api} subject={session.principal.subject} />}{children({ api, session })}</> : <section className="panel"><h2>Sign in to the Border</h2>
      {providerLogout && <p><a href={providerLogout} referrerPolicy="no-referrer">Also sign out of the identity provider</a></p>}
      {providers.map(provider => <button type="button" key={provider.id} disabled={busy} onClick={() => enterProvider(provider.id)}>Sign in with {provider.label}</button>)}
      {!cluster && <label>Sign-in method<select value={named ? 'named' : 'ticket'} onChange={event => {setNamed(event.target.value === 'named'); setTicket('');}}>
        <option value="named">Named account</option><option value="ticket">Legacy owner ticket</option></select></label>}
      <form onSubmit={signIn}>
        {named && <label>Username<input value={username} onChange={event => setUsername(event.target.value)} autoComplete="username" required disabled={busy}/></label>}
        <label>{named ? 'Password' : 'One-time owner ticket'}<input type="password" value={ticket} onChange={event => setTicket(event.target.value)} autoComplete={named ? 'current-password' : 'off'} required disabled={busy}/></label>
        <button className="primary" type="submit" disabled={busy || !ticket}>{busy ? 'Checking session…' : 'Sign in'}</button>
      </form><p className="muted">For emergency recovery, contact a named custodian with access to this Border’s local management console.</p></section>}
  </section>;
}
