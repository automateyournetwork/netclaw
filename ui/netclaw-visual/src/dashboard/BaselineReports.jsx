import React, {useEffect, useState} from 'react';
import {Details, Scope, Status, Values, human, display, stamp} from './BaselineElements.jsx';

function Exception({finding,service,run}) {
  const [visible,setVisible]=useState(false), [reason,setReason]=useState(''), [expiry,setExpiry]=useState('');
  const [pending,setPending]=useState(false);
  const expires_ms=Date.parse(expiry);
  if (pending) return <small role="status">Exception submitted for independent review.</small>;
  if (!visible) return <button onClick={()=>setVisible(true)}>Request exception</button>;
  return <form onSubmit={e=>{
    e.preventDefault();
    const {resource,rule,version}=finding;
    run('exception',{resource,rule,version,reason,expires_ms,...(service?{service}:{})},()=>setPending(true));
  }}>
    <label>Justification<input value={reason} maxLength={240} onChange={e=>setReason(e.target.value)} required/></label>
    <label>Expires in local time<input type="datetime-local" value={expiry} onChange={e=>setExpiry(e.target.value)} required/></label>
    <div className="bs-row"><button type="submit" disabled={!(expires_ms>Date.now()) || !reason.trim()}>Submit for review</button>
      <button type="button" onClick={()=>setVisible(false)}>Cancel</button></div>
  </form>;
}

function Report({report,can,run}) {
  return <article className="bs-card">
    <Scope title={report.resource}><Status value={report.state}/><small>{stamp(report.assessed_ms)} {report.service}</small></Scope>
    {report.conflicts?.length>0 && <Details title="Conflicting rules" value={report.conflicts} open/>}
    {!report.findings.length && <small>No applicable rules were assessed.</small>}
    {report.findings.map(f=><div className="bs-rule" key={f.version+'/'+f.rule}>
      <Scope title={f.fact} hash={f.version}><Status value={f.state}/><small>{f.mode} · {f.severity}</small></Scope>
      <small>{f.policy_tenant && f.policy_tenant+' / '}{f.baseline} / {f.rule} · {human(f.reason)}</small>
      <Values rows={[['Expected',f.expected,f.method],[f.simulated?'Proposed':'Observed',f.observed,f.presence]]}/>
      {f.evidence.map((ev,i)=><p key={i}><small>{ev.source} · {ev.id} · {ev.complete?'Complete':'Partial'} · {stamp(ev.observed_ms)}</small></p>)}
      {f.exception && <div className="bs-warning">{f.exception.reason} · Expires {stamp(f.exception.expires_ms)}</div>}
      <Details title="Rule and evidence" value={f}/>
      {can?.('prepare') && report.mode==='observation' && f.state==='non_compliant' &&
        <Exception run={run} service={report.service} finding={f}/>}
    </div>)}
  </article>;
}

function AssessmentWindow({run,can,onRun}) {
  const [name,setName]=useState(''), [notice,setNotice]=useState(null);
  const valid=/^[a-z0-9][a-z0-9_-]{0,62}$/i.test(name);
  useEffect(()=>{
    if (!notice?.expires_ms) return;
    const t=setTimeout(()=>setNotice(null),Math.min(2147483647,Math.max(0,notice.expires_ms-Date.now())));
    return ()=>clearTimeout(t);
  },[notice]);
  function check(op) {
    setNotice(null);
    run(op,{window:name},data=>{
      if (data.window!==name) throw Error();
      if (op==='inbox') {
        if (!Array.isArray(data.notifications) || !Number.isSafeInteger(data.expires_ms) ||
            data.expires_ms<=Date.now()) throw Error();
      } else {
        onRun(data.state==='assessed'?{...data,operation:'assess'}:null);
      }
      setNotice(data);
    });
  }
  return <details>
    <summary>Assessment windows</summary>
    <p>Each window uses its own approved resources and stored evidence. Running a due window performs one check.</p>
    <div className="bs-row bs-bottom">
      <label>Window ID<input value={name} maxLength={63} onChange={e=>{setName(e.target.value);setNotice(null);}}/></label>
      {can('diagnose') && <button disabled={!valid} onClick={()=>check('assess_due')}>Run due window</button>}
      <button disabled={!valid} onClick={()=>check('inbox')}>Read notifications</button>
    </div>
    {notice?.state==='no_due_window' && <p role="status">No window is due.</p>}
    {notice?.state==='assessed' && <p role="status">{notice.notifications} new inbox event{notice.notifications===1?'':'s'}</p>}
    {Array.isArray(notice?.notifications) && <>
      {!notice.notifications.length && <p role="status">No notifications in this window.</p>}
      {notice.notifications.slice().reverse().map((item,i)=><article className="bs-rule" key={i}>
        <strong>{item.type} · {item.resource} · {item.baseline} / {item.rule}</strong>
        <small>{stamp(item.at_ms)} · {item.severity} · {human(item.before || 'unseen')} → {human(item.after)}</small>
      </article>)}
    </>}
  </details>;
}

export function Compliance({run,targets,can}) {
  const [view,setView]=useState(null), [service,setService]=useState('');
  const filter=service?{service}:{}, resource=targets[0];
  const coverage=view?.coverage;
  function show(operation,input) {
    setView(null);
    run(operation,input,value=>setView({...value,operation}));
  }
  return <div className="bs-stack">
    <div className="bs-row bs-bottom">
      <label>Service ID (optional)<input value={service} maxLength={80} onChange={e=>{setService(e.target.value);setView(null);}}/></label>
      {can('diagnose') && <button disabled={!targets.length} className="primary" onClick={()=>show('assess',{targets,...filter})}>Run assessment</button>}
      <button disabled={targets.length!==1} onClick={()=>show('resolve',{resource,...filter})}>Applicable rules</button>
      <button disabled={targets.length!==1} onClick={()=>show('history',{resource})}>Resource history</button>
    </div>
    <small>Assessments record findings from existing evidence. Select one resource to inspect rules or see its history across services.</small>
    <AssessmentWindow run={run} can={can} onRun={setView}/>
    {coverage && <section className="bs-card">
      <h5>{coverage.assessed} of {coverage.total} fully assessed</h5>
      <progress value={coverage.assessed} max={coverage.total} aria-label="Assessment coverage"/>
      <Values rows={[['Compliant',coverage.compliant],['Non-compliant',coverage.non_compliant],
        ['Exceptions',coverage.approved_exception],['Unknown',coverage.unknown],['Not assessed',coverage.not_assessed]]}/>
      <Details title="Assessment cost" value={view.metrics}/>
    </section>}
    {view?.operation==='resolve' && <>
      <h5>Applicable rules</h5>
      {view.conflicts.length>0 && <Details title="Policy conflicts" value={view.conflicts} open/>}
      {!view.rules.length && <p>No rules match this scope.</p>}
      {view.rules.map(r=><Details key={r.version+'/'+r.id} title={r.baseline+' / '+r.id+' · '+r.fact} value={r}/>)}
      <Details title="Approved services" value={view.services}/>
    </>}
    {view?.drift?.map((d,i)=><div key={i}>
      <Scope title={d.resource||'Drift'}><Status value={d.state}/></Scope>
      {d.events.map((ev,j)=><p key={j}>{ev.resource} · {ev.policy_tenant} / {ev.baseline} / {ev.rule} · {human(ev.type)} · {human(ev.before)} → {human(ev.after)}</p>)}
    </div>)}
    {view?.operation==='history' && <div className="bs-row">
      <h5>Assessment history · {view.reports.length} shown · {view.total ?? view.reports.length} total</h5>
      {view.earlier>0 && <button onClick={()=>show('history',{resource,before:view.earlier})}>Earlier assessments</button>}
      {view.total>0 && <button onClick={()=>show('history',{resource})}>Most recent</button>}
    </div>}
    {view?.reports?.slice().reverse().map((row,i)=><Report key={i} report={row} run={run} can={view.operation==='assess'?can:null}/>)}
    {view?.recommendations?.map((r,i)=><details key={i}>
      <summary>Suggested change · {r.resource} / {r.fact}</summary>
      <Values rows={[['Before',r.before],['Proposed',r.after]]}/><p>{r.impact}</p>
      <Details title="Dependencies, verification and rollback" value={r}/>
    </details>)}
  </div>;
}

function Answer({field,spec,value,change}) {
  const choices=spec.choices??(spec.type==='boolean'?[true,false]:null);
  if (choices) return <label>{field}
    <select value={value==null?'':JSON.stringify(value)} onChange={e=>change(e.target.value?JSON.parse(e.target.value):null)}>
      <option value="">Select a value</option>
      {choices.map((v,i)=><option key={i} value={JSON.stringify(v)}>{display(v)}</option>)}
    </select>
  </label>;
  const numeric=['integer','asn'].includes(spec.type);
  return <label>{field} {spec.type && ' · '+spec.type}
    <input type={numeric?'number':'text'} min={numeric?spec.min??(spec.type==='asn'?1:0):undefined} max={numeric?spec.max??4294967295:undefined}
      value={Array.isArray(value)?value.join(', '):value??''} onChange={e=>change(e.target.value===''?null:
        numeric?e.target.valueAsNumber:e.target.value)}
      maxLength={spec.type==='prefixes'?1600:128} placeholder={spec.type==='prefixes'?'Comma-separated CIDRs':undefined}/>
  </label>;
}

function Proposal({row}) {
  return <article className="bs-card">
    <Scope title={row.validated?'Validated proposal':'Needs attention'} hash={row.version}>
      {!row.validated && <Status value={row.state}/>}</Scope>
    <small>{row.service} on {row.resource} · {row.baseline} · No change authorized or sent.</small>
    {row.blockers?.map((b,i)=><p key={i} className="bs-warning">{b.fact && b.fact+' · '}{human(b.reason)}</p>)}
    {row.conflicts?.length>0 && <Details title="Conflicting standards" value={row.conflicts} open/>}
    {row.diff?.map(d=><div key={d.fact} className="bs-rule bs-diff"><strong>{d.fact}</strong>
      <Values rows={[['Before',d.before,d.presence],['Proposed',d.after]]}/></div>)}
    {row.validation && <Report report={row.validation}/>}
    {row.workflow && <Details title={'Workflow inputs · '+row.workflow.provider} value={row.workflow} open/>}
    <Details title="Dependencies and observations" value={row.observations}/>
    {['verify','rollback'].map(k=>row[k] && <section key={k}><h5>{k==='verify'?'Verification':'Rollback'}</h5>
      <ol>{row[k].map((item,i)=><li key={i}>{item}</li>)}</ol></section>)}
    {row.digest && <code>Proposal · {row.digest}</code>}
  </article>;
}

export function Prepare({run,targets}) {
  const [request,setRequest]=useState(''), [answers,setAnswers]=useState({}), [scope,setScope]=useState({});
  const [row,setRow]=useState(null), [editing,setEditing]=useState(false), [dirty,setDirty]=useState(false);
  const missing=row?.questions??[], editable=row?.editable??{};
  const controls=new Map();
  for (const q of missing) {
    if (!q.choices?.length && !q.type) continue;
    controls.set(q.field,q);
  }
  if (editing) for (const [key,spec] of Object.entries(editable)) controls.set(key,spec);
  function change(field,value) {
    setDirty(true);
    if (field==='service' || field==='resource') {
      setAnswers(answers.customer?{customer:answers.customer}:{});
      setScope(value==null?{}:{...scope,[field]:value});
      return;
    }
    const next={...answers,[field]:value};
    // Retain the cleared control until submit so defaults can be restored deliberately.
    for (const [key,detail] of Object.entries(editable)) {
      if (Object.hasOwn(detail.when??{},field) && detail.when[field]!==value) delete next[key];
    }
    setAnswers(next);
  }
  function submit(e) {
    e.preventDefault();
    const values=Object.fromEntries(Object.entries(answers).filter(([,v])=>v!=null));
    for (const [key,spec] of controls) {
      if (spec.type==='prefixes' && typeof values[key]==='string') values[key]=values[key].split(',').map(v=>v.trim());
    }
    run('prepare',{targets,request,answers:values,...scope},result=>{
      if (result.authorized!==false || (result.resource && !targets.includes(result.resource))) throw Error();
      const active=new Set([...Object.keys(result.editable??{}),...(result.questions??[]).map(q=>q.field)]);
      if (result.sources?.customer==='confirmed_inventory' ||
          result.questions?.some(q=>['service','resource'].includes(q.field))) active.add('customer');
      setAnswers(Object.fromEntries(Object.entries(values).filter(([field])=>active.has(field))));
      setRow(result);setEditing(false);setDirty(false);
    });
  }
  return <div className="bs-stack">
    <form onSubmit={submit} autoComplete="off">
      <label>Service request<input value={request} required maxLength={512} placeholder="Create VPN for ACME"
        onChange={e=>{setRequest(e.target.value);setRow(null);setScope({});setAnswers({});setEditing(false);setDirty(false);}}/></label>
      {row?.parameters && !dirty && <><h5>Resolved inputs</h5>
        <Values rows={Object.entries(row.parameters).map(([k,v])=>[k,v,row.sources[k]])}/>
        {Object.keys(row.provenance??{}).length>0 && <Details title="Input evidence" value={row.provenance}/>}</>}
      {missing.length>0 && <><h5>Outstanding requirements</h5>
        {missing.filter(q=>q.reason!=='required').map((q,i)=><small key={i}>{q.field} · {human(q.reason)}</small>)}</>}
      <div className="bs-grid">{Array.from(controls,([key,spec])=><Answer key={key} field={key} spec={spec}
        value={Object.hasOwn(scope,key)?scope[key]:Object.hasOwn(answers,key)?answers[key]:row?.parameters?.[key]}
        change={v=>change(key,v)}/>)}</div>
      <div className="bs-row">
        <button type="submit" className="primary" disabled={!targets.length || !request.trim()}>
          {!row?'Find requirements':missing.length?'Continue':'Revalidate'}</button>
        {!editing && Object.keys(editable).length>0 && <button type="button" onClick={()=>setEditing(true)}>Edit inputs</button>}
      </div>
    </form>
    {row && !dirty && !missing.length && <Proposal row={row}/>}
    {dirty && <small role="status">Inputs changed. Recheck the proposal to see current evidence.</small>}
  </div>;
}
