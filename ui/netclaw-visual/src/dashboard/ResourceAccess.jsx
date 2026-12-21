import React, {useEffect, useRef, useState} from 'react';
import ReachabilityPanel from './ReachabilityPanel.jsx';
import {availableActions, reviewerInbox, reviewDetails, submitDecision, executeApproved, executionStatus, peerEligibility, knowledgeMatches} from '../shared/access-review.js';

import BaselineWorkspace from './BaselineWorkspace.jsx';

function PolicyReview({policy, busy, canConfirm, confirm}) {
  // Spec 209 FR-031: deny dimensions that fail closed, and delegated grants waiting for a root manager.
  const warnings = policy.warnings || [], queue = policy.needs_review || [];
  if (!warnings.length && !queue.length) return null;
  return <section>
    {warnings.length > 0 && <><h4>Denies that refuse requests without a dimension</h4><ul>{warnings.map(w =>
      <li key={w.binding}>Binding {w.binding} denies on {w.dimensions.join(', ')}. A request that does not carry {w.dimensions.length > 1 ? 'these dimensions' : 'this dimension'} is refused.</li>)}</ul></>}
    {queue.length > 0 && <><h4>Delegated grants waiting for review</h4><ul>{queue.map(item =>
      <li key={item.id}>Binding {item.binding}, granted by {item.granted_by} at {new Date(item.at_ms).toISOString()}, is inactive because the delegate no longer administers policy.
        {canConfirm && <button disabled={busy} onClick={() => confirm(item.id)}>Confirm as root grant</button>}</li>)}</ul></>}
  </section>;
}

function PolicyEditor({policy, busy, canWrite, save}) {
  const [draft, setDraft] = useState(JSON.stringify(policy.bindings, null, 2));
  const [preview, setPreview] = useState(null);
  const [account,setAccount] = useState(''), [role,setRole] = useState('Viewer'), [action,setAction] = useState('read'), [site,setSite] = useState('');
  const choices = {Viewer:['read','diagnose'],Engineer:['read','diagnose','prepare','execute'],Approver:['approve'],Auditor:['audit'],Administrator:['administer']};
  const [error, setError] = useState('');
  return <section><h4>Resource assignments · revision {policy.revision}</h4>
    {canWrite ? <><p>Each assignment binds a named account or verified provider group to actions, resource selectors and a time window.</p>
      <fieldset disabled={busy}><legend>Add a site-scoped assignment</legend>
        <label>Account subject<input value={account} onChange={e=>setAccount(e.target.value)}/></label>
        <label>Role<select value={role} onChange={e=>{setRole(e.target.value);setAction(choices[e.target.value][0]);}}>{Object.keys(choices).map(r=><option key={r}>{r}</option>)}</select></label>
        <label>Permission<select value={action} onChange={e=>setAction(e.target.value)}>{choices[role].map(a=><option key={a}>{a}</option>)}</select></label>
        <label>Qualified site ID<input value={site} onChange={e=>setSite(e.target.value)}/></label>
        <button disabled={!account || !site} onClick={()=>{
          try {const current=JSON.parse(draft);const now=Date.now();setDraft(JSON.stringify([...current,{subject:{account},role,actions:[action],scope:{site:[site],other:'*'},effect:'allow',from_ms:now,until_ms:now+86400000}],null,2));setPreview(null);setError('');}
          catch {setError('Correct the policy bindings before adding an assignment.');}
        }}>Add 24-hour grant to draft</button></fieldset>
      <label>Policy bindings (JSON)<textarea rows="8" spellCheck={false} value={draft} disabled={busy} onChange={e => {setDraft(e.target.value); setPreview(null); setError('');}}/></label>
      <button disabled={busy} onClick={() => {try {const rows = JSON.parse(draft); if (!Array.isArray(rows)) throw Error(); setPreview(rows);setError('');} catch {setError('Enter a JSON list of policy bindings.');}}}>Review assignments</button>
      {error && <p role="alert">{error}</p>}
      {preview && <><pre>{JSON.stringify(preview,null,2)}</pre><button disabled={busy} onClick={() => {setPreview(null);save(preview);}}>Replace revision {policy.revision}</button></>}
    </> : <pre>{JSON.stringify(policy.bindings,null,2)}</pre>}
  </section>;
}

export default function ResourceAccess({api, subject}) {
  const [generation,setGeneration] = useState(0);
  const [actions,setActions] = useState([]), [busy,setBusy] = useState(false), [error,setError] = useState('');
  const [reviews,setReviews] = useState(null), [review,setReview] = useState(null), [selected,setSelected] = useState(''), [result,setResult] = useState(null);
  const [policy,setPolicy] = useState(null), [audit,setAudit] = useState(null), [windowMs,setWindowMs] = useState(null);
  const [peer,setPeer] = useState(''), [member,setMember] = useState(''), [cidr,setCidr] = useState('');
  const key = 'netclaw.r17.' + api.referenceAudience + '.' + subject;
  const [device,setDevice] = useState(''), [deviceTool,setDeviceTool] = useState('netbox-device-summary');
  const [deviceNonce,setDeviceNonce] = useState(() => sessionStorage.getItem(key+'.device') || '');
  const [executionId,setExecutionId] = useState(() => sessionStorage.getItem(key+'.execution') || '');
  const [preparation,setPreparation] = useState(() => {const saved = sessionStorage.getItem(key+'.preparation');return saved ? JSON.parse(saved) : null;});
  const [collection,setCollection]=useState(''), [query,setQuery]=useState('');
  const [plan,setPlan] = useState(''), [preparedId,setPreparedId] = useState(null);
  const [nonce,setNonce] = useState(() => sessionStorage.getItem(key+'.diagnostic') || '');
  const live = useRef(false), locked = useRef(false);
  const has = action => actions.includes(action);
  const call = async body => {
    if (!live.current) throw Error('Border session changed.');
    const value = await api.access(subject,body);
    if (!live.current) throw Error('Border session changed.');
    return value;
  };
  useEffect(() => {
    let current = true; live.current = true;
    api.access(subject,{action:'capabilities'}).then(value => {if (current) setActions(availableActions(value));})
      .catch(failure => {if (current) setError(failure.message);});
    return () => {current = false; live.current = false;};
  },[api,subject]);
  async function run(fn) {
    if (locked.current) return;
    locked.current = true; setBusy(true);setError('');
    try {await fn();} catch(failure) {
      if (live.current) {setReview(null);setResult(null);setAudit(null);setPolicy(null);setReviews(null);setError(failure.message);}
    } finally {locked.current = false;if (live.current) setBusy(false);}
  }
  async function decide(decision) {
    await submitDecision({call, subject, reviewed:review, decision, markSent(id,revision) {
      const marker = key+'.decision.'+id+'.'+revision;
      if (sessionStorage.getItem(marker)) throw Error('Decision already submitted. Check original status.');
      sessionStorage.setItem(marker,'1');
    }});
    setReview(null);setReviews(null);setResult(await call({action:'status', review_id:review.review_id}));
  }
  async function loadAudit(cursor) {
    const range = cursor ? windowMs : {to_ms: Date.now(),from_ms: Date.now()-3600000};
    const next = await call({action:'audit',...range,limit:25,...(cursor ? {cursor} : {})});
    setWindowMs(range);setAudit(next);
  }
  return <section className="panel" aria-label="Resource access"><h3>Resource access</h3>
    {error && <p role="alert">{error}</p>}
    <button disabled={busy} onClick={() => run(async () => {setReview(null);setReviews(null);setAudit(null);setPolicy(null);setResult(null);setActions([]);setGeneration(n => n + 1);setActions(availableActions(await call({action:'capabilities'})));})}>Refresh permissions</button>
    {has('reachability') && <ReachabilityPanel key={subject+'.'+generation} call={call} run={run} busy={busy}/>}
    {has('baseline') && <BaselineWorkspace key={key+'.'+generation} call={call} />}
    {has('inbox') && <button disabled={busy} onClick={() => run(async () => {setReview(null);setReviews(reviewerInbox(await call({action:'inbox'})));})}>Assigned reviews</button>}
    {reviews && <ul>{!reviews.length && <li>No pending reviews</li>}{reviews.map(r => <li key={r.review_id}><button disabled={busy || !has('review')} onClick={() => run(async () => {
      setSelected(r.review_id);setResult(null);setReview(reviewDetails(await call({action:'review', review_id:r.review_id}), r.review_id));
    })}>{r.review_id} · revision {r.revision}</button></li>)}</ul>}
    {review && <article><h4>Exact change review</h4><pre>{JSON.stringify(review,null,2)}</pre>
      {has('decide') && review.requester !== subject && review.state === 'pending' && ['approve','reject'].map(decision =>
        <button key={decision} disabled={busy || review.expires_ms <= Date.now()} onClick={() => run(() => decide(decision))}>
          {decision === 'approve' ? 'Approve' : 'Reject'} revision {review.revision}</button>)}</article>}
    {has('status') && <><label>Original review ID<input value={selected} onChange={e => setSelected(e.target.value)}/></label>
      <button disabled={busy || !selected} onClick={() => run(async () => {setReview(null);setResult(reviewDetails(await call({action:'status', review_id:selected}),selected));})}>Check original status</button></>}
    {has('execute') && result?.requester === subject && result.action === 'execute' && result.state === 'approved' && result.review_id === selected &&
      <article><h4>Approved change for execution</h4><pre>{JSON.stringify(result,null,2)}</pre>
        <button disabled={busy || result.expires_ms <= Date.now() || sessionStorage.getItem(key+'.executed.'+selected) !== null} onClick={()=>run(async ()=>{
          const response = await executeApproved({call, reviewed:result,subject,markSent(id){
            if (sessionStorage.getItem(key+'.executed.'+id)) throw Error('Execution was submitted. Check the original execution.');
            sessionStorage.setItem(key+'.execution',id);setExecutionId(id);sessionStorage.setItem(key+'.executed.'+id,'1');
          }});setResult(response);
        })}>Execute approved revision {result.revision}</button></article>}
    {has('execute_status') && <button disabled={busy || !(selected || executionId)} onClick={()=>run(async ()=>{
      const id=selected || executionId;setResult(executionStatus(await call({action:'execute_status',review_id:id}),id));
    })}>Check original execution</button>}
    {has('prepare') && !preparation && <><label>Managed plan ID<input value={plan} onChange={e=>setPlan(e.target.value)}/></label>
      <button disabled={busy || !plan} onClick={()=>run(async ()=>{
        const ref={plan_id:plan,client_nonce:crypto.randomUUID()};
        sessionStorage.setItem(key+'.preparation',JSON.stringify(ref));setPreparation(ref);setPreparedId(null);
        const data=await call({action:'prepare',...ref});setPreparedId(data.review_id);setSelected(data.review_id);setResult(reviewDetails(data,data.review_id));
      })}>Prepare change review</button></>}
    {preparation && has('prepare_status') && <button disabled={busy} onClick={()=>run(async ()=>{
      const data=await call({action:'prepare_status',...preparation});setPreparedId(data.review_id);setSelected(data.review_id);setResult(reviewDetails(data,data.review_id));
    })}>Recover original preparation</button>}
    {has('policy_read') && <button disabled={busy} onClick={() => run(async () => setPolicy(await call({action:'policy_read'})))}>View resource assignments</button>}
    {policy && <PolicyReview policy={policy} busy={busy} canConfirm={has('policy_confirm')} confirm={binding => run(async () => {
      await call({action:'policy_confirm',revision:policy.revision,binding});setPolicy(await call({action:'policy_read'}));})}/>}
    {policy && <PolicyEditor key={policy.revision} policy={policy} busy={busy} canWrite={has('policy_replace')} save={bindings => run(async () => setPolicy(await call({action:'policy_replace',revision:policy.revision,bindings})))}/>}
    {has('knowledge_search') && <fieldset disabled={busy}><legend>Search authorized knowledge</legend>
      <label>Collection ID<input value={collection} onChange={e=>setCollection(e.target.value)}/></label>
      <label>Search terms<input maxLength={160} value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <button disabled={!collection || !query.trim()} onClick={()=>run(async ()=>{
        const response=await call({action:'knowledge_search',collection,query,limit:10});setResult({documents:knowledgeMatches(response,collection,10)});
      })}>Search knowledge</button></fieldset>}
    {has('audit') && <button disabled={busy} onClick={() => run(() => loadAudit())}>Audit last hour</button>}
    {audit && <><pre>{JSON.stringify(audit.events,null,2)}</pre>{audit.cursor && <button disabled={busy} onClick={() => run(() => loadAudit(audit.cursor))}>Next audit page</button>}</>}
    {(has('peer_check') || has('diagnose') && !nonce || has('device_diagnose') && !deviceNonce) &&
      <label>Executing member ID<input value={member} onChange={e => setMember(e.target.value)}/></label>}
    {has('device_diagnose') && !deviceNonce && <fieldset disabled={busy}><legend>Read from a mapped device</legend>
      <label>Qualified device ID<input value={device} onChange={e=>setDevice(e.target.value)}/></label>
      <label>Device diagnostic<select value={deviceTool} onChange={e=>setDeviceTool(e.target.value)}>
        <option value="netbox-device-summary">NetBox device summary</option><option value="pyats_run_show_command">Show version</option></select></label>
      <button disabled={!member || !device} onClick={()=>run(async ()=>{
        const ref=crypto.randomUUID();sessionStorage.setItem(key+'.device',ref);setDeviceNonce(ref);
        setResult({diagnostic_reference:ref,...await call({action:'device_diagnose',client_nonce:ref,member_id:member,device,tool:deviceTool})});
      })}>Run device diagnostic</button></fieldset>}
    {deviceNonce && has('device_status') && <button disabled={busy} onClick={()=>run(async ()=>{
      setResult({diagnostic_reference:deviceNonce,...await call({action:'device_status',client_nonce:deviceNonce})});
    })}>Check original device diagnostic</button>}
    {deviceNonce && has('device_diagnose') && result?.diagnostic_reference === deviceNonce && ['succeeded','refused'].includes(result.state) &&
      <button disabled={busy} onClick={()=>{sessionStorage.removeItem(key+'.device');setDeviceNonce('');setResult(null);}}>Start another device diagnostic</button>}
    {(has('peer_check') || has('diagnose') && !nonce) && <><label>Subnet (CIDR)<input value={cidr} onChange={e => setCidr(e.target.value)}/></label>
      {has('peer_check') && <><label>Peer cluster ID<input value={peer} onChange={e=>setPeer(e.target.value)}/></label>
        <button disabled={busy || !peer || !member || !cidr} onClick={()=>run(async ()=>{
          const value=await call({action:'peer_check',peer_cluster_id:peer,member_id:member,tool:'subnet_calculator',arguments:{cidr}});
          setResult(peerEligibility(value,peer,member));
        })}>Check peer permission</button></>}
      {has('diagnose') && !nonce && <button disabled={busy || !member || !cidr} onClick={() => run(async () => {
        const id = crypto.randomUUID();sessionStorage.setItem(key+'.diagnostic',id);setNonce(id);
        setResult(await call({action:'diagnose',client_nonce:id,member_id:member,tool:'subnet_calculator',arguments:{cidr}}));
      })}>Diagnose subnet</button>}</>}
    {nonce && has('diagnose_status') && <><p>Diagnostic reference {nonce}</p><button disabled={busy} onClick={() => run(async () =>
      setResult(await call({action:'diagnose_status',client_nonce:nonce}))) }>Check diagnostic status</button></>}
    {result && preparation && preparedId && result.review_id === preparedId && has('prepare') && <button disabled={busy} onClick={()=>{sessionStorage.removeItem(key+'.preparation');setPreparation(null);setPlan('');}}>Prepare another managed plan</button>}
    {result && nonce && result.client_nonce === nonce && ['succeeded','refused'].includes(result.state) && has('diagnose') &&
      <button disabled={busy} onClick={()=>{sessionStorage.removeItem(key+'.diagnostic');setNonce('');setResult(null);}}>Start another diagnostic</button>}
    {result && <pre>{JSON.stringify(result,null,2)}</pre>}
  </section>;
}
