import React, {useEffect, useRef, useState} from 'react';
import {Discovery, Standards} from './BaselineStandards.jsx';
import {Compliance, Prepare} from './BaselineReports.jsx';

const pages = {
  Standards, Compliance, 'Prepare service': Prepare, Discovery,
};
const reload = new Set(['draft','propose','import_git','exception','decide','activate','propose_discovery']);
const projections=new Set(['discover','propose_discovery','assess','prepare']);
const messages = {
  baseline_collection_refused: 'The signed read could not be confirmed. Check the profile, grants and operation history.',
  baseline_collection_withheld: 'Permission changed. Check the original read before trying again.',
  baseline_window_refused: 'The assessment window is unavailable. Check the approved plan and access before another request.',
  baseline_source_unavailable: 'The Border could not read the private source for this tenant.',
  git_sync_failed: 'The pinned Git revision is unavailable or invalid. Check the mirror and commit.',
  baseline_denied: 'Access to this tenant or resource was refused.',
  independent_reviewer_required: 'A different, independently enrolled reviewer is required.',
  discovery_changed: 'The population or evidence changed. Run discovery again.',
  invalid_fields: 'Check the definition fields and their types.',
  unsafe_text: 'Remove sensitive values, commands and unsupported characters.',
  workspace_capacity: 'The local workspace is full. Ask the Border administrator to review its capacity.',
  result_limit: 'The result is too large. Select a smaller group.',
};
function checkedCatalog(value,tenant) {
  if (value?.tenant!==tenant || !['permissions','resources','drafts','versions','exceptions'].every(k=>Array.isArray(value[k])) ||
      value.resources.length>64 || value.drafts.length>256 || value.versions.some(v=>v.tenant!==tenant && v.tenant!=='organization'))
    throw Error();
  return value;
}

function Targets({catalog, targets, setTargets}) {
  const {resources,resource_limit:limit}=catalog;
  return <section className="bs-stack">
    <div className="bs-row"><h5>Resources</h5><small>{targets.length} selected · {limit} per request</small>
      {resources.length>1 && <button onClick={()=>setTargets(targets.length?[]:resources.slice(0,limit).map(r=>r.id))}>
        {targets.length?'Clear selection':resources.length>limit?'Select first '+limit:'Select all'}</button>}</div>
    {!resources.length && <p>No resources are available in this tenant.</p>}
    <div className="bs-grid bs-resources">{resources.map(r=><label key={r.id} className="bs-choice">
      <input type="checkbox" checked={targets.includes(r.id)} disabled={!targets.includes(r.id) && targets.length>=limit}
        onChange={e=>setTargets(e.target.checked?[...targets,r.id]:targets.filter(id=>id!==r.id))}/>
      <span><strong>{r.id}</strong><small>{r.platform} · {r.role}</small></span></label>)}</div>
  </section>;
}

export default function BaselineWorkspace({call}) {
  const [tenant,setTenant]=useState(''), [catalog,setCatalog]=useState(null), [targets,setTargets]=useState([]);
  const [page,setPage]=useState('Standards'), [busy,setBusy]=useState(false), [problem,setProblem]=useState('');
  const [refresh,setRefresh]=useState(0);
  const [profile,setProfile]=useState(''), [collection,setCollection]=useState(null);
  useEffect(()=>{
    if (!collection) return;
    const timer=setTimeout(()=>{setCollection(null);setRefresh(n=>n+1);},Math.max(0,collection.expires_ms-Date.now()));
    return ()=>clearTimeout(timer);
  },[collection]);
  const epoch=useRef(0), lock=useRef(false);
  useEffect(()=>()=>{epoch.current++;},[]);
  function reset(next) {
    epoch.current++; lock.current=false;
    setProfile('');setCollection(null); setCatalog(null); setTenant(next); setTargets([]); setProblem(''); setBusy(false); setPage('Standards');
  }
  async function run(operation, input={}, accept=()=>{}) {
    if (lock.current) return;
    lock.current=true;
    const sequence=epoch.current;
    const send=(op,payload)=>call({action:'baseline',tenant,operation:op,input:payload});
    setBusy(true); setProblem('');
    try {
      const registered=profile && projections.has(operation);
      const nonce=registered?crypto.randomUUID():null;
      if (registered && !/^[a-z0-9][a-z0-9_-]{0,63}$/i.test(profile)) throw Error();
      const data=await send(operation,registered?{...input,evidence_profile:profile,client_nonce:nonce}:input);
      if (sequence!==epoch.current) return;
      if (registered) {
        const receipt=data?.collection;
        if (receipt?.profile!==profile || receipt?.client_nonce!==nonce ||
            !Number.isSafeInteger(receipt?.expires_ms) || receipt.expires_ms<=Date.now() ||
            !receipt.accounting || !Array.isArray(receipt.gaps)) throw Error();
        setCollection(receipt);
      } else if (data?.collection) throw Error();
      if (!data || typeof data!=='object' || (data.tenant && data.tenant!==tenant &&
          !(operation==='export' && data.tenant==='organization'))) throw Error();
      if (operation==='catalog' || reload.has(operation)) {
        const current=checkedCatalog(operation==='catalog'?data:await send('catalog',{}),tenant);
        if (sequence!==epoch.current) return;
        setCatalog(current);
        setTargets(old=>current.resources.length===1?[current.resources[0].id]:
          old.filter(id=>current.resources.some(r=>r.id===id)));
        if (operation==='catalog') {setPage('Standards'); setRefresh(n=>n+1);}
      }
      accept(data);
    } catch (err) {
      if (sequence!==epoch.current) return;
      const known=Object.hasOwn(messages,err?.code) && messages[err.code];
      const uncertain=reload.has(operation) || operation==='assess' || operation==='assess_due';
      if (err?.status!==400 || uncertain || operation==='review') reset(tenant);
      setProblem(known || (uncertain?'The outcome was not confirmed. Reopen this tenant and check its records before trying again.':
        'Could not verify the response. Check permissions and reopen the tenant.'));
    } finally {
      if (sequence===epoch.current) {lock.current=false; setBusy(false);}
    }
  }
  const can=right=>catalog?.permissions.includes(right);
  const enabled=Object.keys(pages).filter(p=>p==='Prepare service'?can('prepare'):p==='Discovery'?can('administer'):true);
  const View=pages[enabled.includes(page)?page:'Standards'];
  return <section aria-label="Configuration baselines" className="bs-workspace">
    <header className="bs-head">
      <div><h4>Configuration baselines</h4><p>Review standards, check evidence and prepare changes.</p></div>
      <form onSubmit={e=>{e.preventDefault();run('catalog');}} autoComplete="off">
        <label>Tenant ID<input maxLength={63} value={tenant} placeholder="Enter tenant" spellCheck={false}
          onChange={e=>reset(e.target.value)}/></label>
        <button type="submit" disabled={busy || !/^[a-z0-9][a-z0-9_-]{0,62}$/i.test(tenant)}>
          {catalog?'Refresh workspace':'Open workspace'}</button>
        {catalog && <button type="button" onClick={()=>reset('')}>Close</button>}
      </form>
    </header>
    {problem && <p role="alert">{problem}</p>}
    {busy && <small role="status">Checking with the Border…</small>}
    {catalog && <fieldset disabled={busy} className="bs-body">
      <legend className="bs-sr">Tenant {tenant}</legend>
      <nav aria-label="Baseline tools">{enabled.map(p=><button key={p} aria-pressed={page===p}
        onClick={()=>{setPage(p);setCollection(null);}}>{p}</button>)}</nav>
      {View!==Standards && <Targets {...{catalog,targets,setTargets:set=>{setTargets(set);setCollection(null);}}}/>}
      {View!==Standards && can('diagnose') && <label>Read profile (optional)
        <input value={profile} maxLength={64} placeholder="Use stored evidence" autoComplete="off" spellCheck={false}
          onChange={e=>{setProfile(e.target.value);setCollection(null);}}/>
        <small>{profile?'Collect missing fields with signed member reads.':'Use the current private evidence export.'}</small>
      </label>}
      {collection && <section aria-label="Collection receipt">
        <small>{collection.profile} · {collection.accounting.confirmed_tools} tool call{collection.accounting.confirmed_tools===1?'':'s'} · {collection.accounting.confirmed_commands} commands · {collection.accounting.archive_hits} reused</small>
        {collection.accounting.unknown>0 && <p role="alert">A read has an unknown outcome. Reconcile it before retrying.</p>}
        {collection.gaps.map((g,i)=><p key={i}>{g.resource} · {g.capability} · {g.reason.replaceAll('_',' ')}</p>)}
      </section>}
      <View key={JSON.stringify([tenant,page,targets,refresh,profile])} {...{catalog,can,targets,run}}/>
    </fieldset>}
  </section>;
}
