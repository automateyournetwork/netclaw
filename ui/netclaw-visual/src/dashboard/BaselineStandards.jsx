import React, {useState} from 'react';
import {Details, Rules, Scope, Status, human, short, stamp} from './BaselineElements.jsx';

function Editor({catalog, run, original, saved, close}) {
  const [kind,setKind]=useState(original?'structured':'request'), [name,setName]=useState('');
  const [reference,setReference]=useState(''), [resource,setResource]=useState('');
  const [text,setText]=useState(original?JSON.stringify(original.definition,null,2):'');
  const [resolution,setResolution]=useState(''), [error,setError]=useState('');
  function submit(e) {
    e.preventDefault();
    if (kind==='structured') {
      let definition;
      try { definition=JSON.parse(text); } catch {setError('Enter a valid JSON definition.');return;}
      run('propose',{definition,...(original?{parent:original.id,resolution}:{})},saved);
    } else run('draft',{name,kind,reference,...(kind==='reference'?{resource}:{text})},saved);
  }
  return <form className="bs-card" onSubmit={submit} autoComplete="off">
    <h5>{original?'Revise '+original.name:'New standard'}</h5>
    <small>Use sanitized requirements only. A draft needs independent approval before activation.</small>
    <div className="bs-grid">
      {!original && <label>Source<select value={kind} onChange={e=>{setKind(e.target.value);setText('');setError('');}}>
        <option value="request">Plain language</option><option value="markdown">Markdown</option>
        <option value="reference">Approved reference</option><option value="model">AI suggestions</option><option value="structured">Structured JSON</option>
      </select></label>}
      {kind!=='structured' && <><label>Standard ID<input required maxLength={80} value={name} onChange={e=>setName(e.target.value)}/></label>
        <label>{kind==='reference'?'Evidence ID':'Source ID'}<input required maxLength={80} value={reference}
          onChange={e=>setReference(e.target.value)}/></label></>}
      {kind==='reference' && <label>Reference resource<select required value={resource} onChange={e=>setResource(e.target.value)}>
        <option value="">Select a resource</option>{catalog.resources.map(r=><option key={r.id}>{r.id}</option>)}</select></label>}
    </div>
    {kind!=='reference' && <label>{kind==='structured'?'Definition JSON':kind==='model'?'AI suggestions JSON':'Requirements, one per line'}
      <textarea required spellCheck={false} rows={kind==='structured'?12:4} maxLength={kind==='structured'?65536:32768}
        placeholder={kind==='model'?'{"model":"assistant","items":[{"line":1,"requirement":"Require SSH version 2"}]}':kind==='structured'?'Paste a reviewed definition':'Require SSH version 2\nDisable HTTP'}
        value={text} onChange={e=>{setText(e.target.value);setError('');}}/></label>}
    {original && <label>How were the questions resolved?<input value={resolution} required maxLength={256} onChange={e=>setResolution(e.target.value)}/></label>}
    {error && <p role="alert">{error}</p>}
    <div className="bs-row"><button className="primary" type="submit">Save for review</button><button type="button" onClick={close}>Cancel</button></div>
  </form>;
}

function Draft({row, run, can, saved, edit, close}) {
  const {name,id,kind,digest,definition,confirmation,questions=[]}=row;
  function decide(decision) {run('decide',{id,digest,confirmation,decision},saved);}
  return <article className="bs-card" aria-label="Draft details">
    <Scope title={name}><Status value={row.state}/><small>{kind} · {stamp(row.created_ms)}</small></Scope>
    <small>Requested by {row.requester}{row.reviewer && ' · Reviewed by '+row.reviewer+' on '+stamp(row.reviewed_ms)}</small>
    <code>{digest}</code>
    {row.origin_kind==='model' && <p className="bs-warning">AI suggestions. Verify each rule against the cited source before deciding.</p>}
    {questions.length>0 && <section className="bs-warning"><h5>Clarification needed</h5>{questions.map((q,i)=>
      <p key={i}>{q.line && 'Line '+q.line+' · '}{human(q.reason)}</p>)}</section>}
    {definition && <Rules definition={definition}/>}
    {row.exception && <><p>{row.exception.reason}</p><p>Expires {stamp(row.exception.expires_ms)}</p>
      <Details title="Exact exception scope" value={row.exception} open/></>}
    <Details title="Sources and scope" value={{sources:row.sources,targets:row.targets}} open={!!confirmation}/>
    <Details title="Full definition" value={definition} open={!!confirmation}/>
    <div className="bs-row">
      {confirmation && can('approve') && row.state==='pending' && <>
        {!questions.length && <button className="primary" onClick={()=>decide('approve')}>Approve</button>}
        <button onClick={()=>decide('request_evidence')}>Request more evidence</button>
        <button onClick={()=>decide('reject')}>Reject</button></>}
      {!confirmation && can('administer') && definition && ['pending','needs_evidence'].includes(row.state) &&
        <button onClick={()=>edit(row)}>Revise draft</button>}
      <button onClick={close}>Dismiss</button>
    </div>
  </article>;
}

function Version({item, catalog, run, can, close}) {
  const {definition,version,tenant}=item;
  const alternatives=catalog.versions.filter(row=>row.tenant===tenant && row.id===definition.id && row.version!==version);
  const previous=alternatives.find(r=>r.active)?.version??null;
  const current=catalog.versions.find(v=>v.version===version);
  const [diff,setDiff]=useState(null), [confirm,setConfirm]=useState(false);
  return <article className="bs-card">
    <Scope title="Approved version"><Status value={current?.active?'active':'inactive'}/><small>{tenant}</small></Scope>
    <code>{version}</code><Rules definition={definition}/>
    <Details title="Export approved definition" value={item}/>
    {tenant===catalog.tenant && <>
      {alternatives.length>0 && <label>Compare with<select defaultValue="" onChange={e=>{
        setDiff(null);
        if (e.target.value) run('diff',{before:e.target.value,after:version},setDiff);
      }}><option value="">Select a revision</option>{alternatives.map(r=><option key={r.version} value={r.version}>{short(r.version)}{r.active?' · active':''}</option>)}</select></label>}
      <Details title="Changes from selected revision" value={diff?.changes} open/>
      {can('administer') && current && !current.active && <div className="bs-row">
        {confirm?<><span>{previous?'Replace '+short(previous)+' with ':'Activate '}{short(version)} for future checks?</span>
          <button className="primary" onClick={()=>run('activate',{version,previous},close)}>Confirm activation</button>
          <button onClick={()=>setConfirm(false)}>Cancel</button></>:<button onClick={()=>setConfirm(true)}>Activate</button>}
      </div>}
    </>}
    <button className="bs-fit" onClick={close}>Dismiss</button>
  </article>;
}

export function Standards({catalog,can,run}) {
  const [panel,setPanel]=useState(null);
  const close=()=>setPanel(null);
  function saved(draft) {setPanel({draft});}
  function inspect(op,expected) {
    run(op,{id:expected.id},row=>{
      if (row.id!==expected.id || row.digest!==expected.digest || row.state!==expected.state ||
          !/^[a-f0-9]{64}$/.test(row.digest) || (op==='review' && !/^[a-f0-9]{64}$/.test(row.confirmation)) ||
          (op!=='review' && row.confirmation)) throw Error();
      saved(row);
    });
  }
  return <div className="bs-stack">
    <div className="bs-row"><h5>Approved versions</h5>
      <small>{catalog.versions.filter(v=>v.active).length} active</small>
      {can('administer') && <><button className="primary" onClick={()=>setPanel({editor:true})}>New draft</button>
        {catalog.git_available && <button onClick={()=>run('import_git',{},saved)}>Import pinned Git revision</button>}</>}
    </div>
    {panel?.editor && <Editor key={panel.original?.id??'new'} {...{catalog,run,saved,close}} original={panel.original}/>}
    {panel?.draft && <Draft row={panel.draft} {...{can,run,close,saved}} edit={original=>setPanel({editor:true,original})}/>}
    {panel?.version && <Version key={panel.version.version} item={panel.version} {...{catalog,run,can,close}}/>}
    {!catalog.versions.length && <small>No approved versions in this tenant.</small>}
    {catalog.versions.slice().reverse().map(v=><div className="bs-line" key={v.version}>
      <Scope title={v.id} hash={v.version}><Status value={v.active?'active':'inactive'}/><small>{v.tenant}</small></Scope>
      <button onClick={()=>run('export',{version:v.version},item=>{
        if (item.version!==v.version || item.tenant!==v.tenant || item.definition.id!==v.id) throw Error();
        setPanel({version:item});
      })}>View version</button>
    </div>)}
    <h5>Review history</h5>
    {!catalog.drafts.length && <small>No drafts have been submitted.</small>}
    {catalog.drafts.slice().reverse().map(d=><div className="bs-line" key={d.id}>
      <Scope title={d.name} hash={d.digest}><Status value={d.state}/><small>{d.kind} · {stamp(d.created_ms)}</small></Scope>
      <div className="bs-row"><button onClick={()=>inspect('inspect',d)}>Inspect</button>
        {can('approve') && d.state==='pending' && <button onClick={()=>inspect('review',d)}>Review</button>}</div>
    </div>)}
    <h5>Exceptions</h5>
    {!catalog.exceptions.length && <small>No approved exceptions.</small>}
    {catalog.exceptions.map(ex=><article className="bs-rule" key={ex.id}>
      <Scope title={ex.resource+' · '+ex.rule} hash={ex.version}><Status value={ex.expired?'expired':'approved_exception'}/></Scope>
      <p>{ex.reason}</p><small>Approved by {ex.approver} · Expires {stamp(ex.expires_ms)}</small>
      <Details title="Exception scope" value={ex}/>
    </article>)}
  </div>;
}

export function Discovery({run,targets}) {
  const [name,setName]=useState(''), [threshold,setThreshold]=useState('80'), [result,setResult]=useState(null);
  const [saved,setSaved]=useState(null);
  const request={name,targets,threshold:Number(threshold)};
  function reset() {setSaved(null);setResult(null);}
  function propose(group,alternative) {
    run('propose_discovery',{...request,report:result.digest,group,...(alternative==null?{}:{alternative})},row=>{
      setSaved(row);setResult(null);
    });
  }
  return <div className="bs-stack">
    <h5>Discover patterns</h5><p>Compare similar resources. Frequent settings still need review.</p>
    <form className="bs-grid" onSubmit={e=>{e.preventDefault();reset();run('discover',request,setResult);}}>
      <label>Candidate ID<input value={name} maxLength={52} required onChange={e=>{setName(e.target.value);reset();}}/></label>
      <label>Minimum prevalence (%)<input type="number" value={threshold} min={1} max={100} required
        onChange={e=>{setThreshold(e.target.value);reset();}}/></label>
      <button type="submit" className="primary" disabled={targets.length<2}>Compare resources</button>
    </form>
    {targets.length<2 && <small>Select at least two resources.</small>}
    {saved && <p role="status">Draft {saved.name} is ready for independent review in Standards.</p>}
    {result?.groups.map((group,index)=><article key={index} className="bs-card">
      <Scope title={Object.values(group.scope).join(' · ')}><small>{group.resources} resources</small></Scope>
      {Object.entries(group.patterns).map(([key,row])=><div className="bs-rule" key={key}>
        <Scope title={key}><Status value={row.classification}/></Scope>
        <p>{row.matched} of {row.covered} matched · {row.deviations} deviations · {row.unknown} unknown</p>
        <small>{row.sources.join(', ')} · {stamp(row.oldest_ms)} – {stamp(row.newest_ms)}</small>
        <Details title="Examples" value={row.examples}/>
      </div>)}
      {group.limitations.map(line=><small key={line}>{line}</small>)}
      {group.candidate && <><Rules definition={group.candidate}/>
        <button className="bs-fit" onClick={()=>propose(index)}>Propose for review</button></>}
      {group.alternatives.map((alt,i)=><div key={alt.id}><Rules definition={alt}/>
        <button onClick={()=>propose(index,i)}>Propose alternative {i+1}</button></div>)}
      {!group.candidate && !group.alternatives.length && <p>Insufficient comparable evidence for a candidate.</p>}
    </article>)}
  </div>;
}
