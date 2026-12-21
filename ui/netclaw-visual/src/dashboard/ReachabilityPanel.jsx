import React, {useEffect, useState} from 'react';

const blank = {profile:'',source:'',destination:'',protocol:'tcp',port:'',working:'',compare:false};
const word = value => String(value || '').replaceAll('_',' ').replaceAll('-',' ');
const clock = time => new Date(time).toLocaleTimeString();

function Recommendation({row,review}) {
  const rules=review?.rules.filter(rule=>rule.simulated || rule.state!=='compliant')??[];
  const status=review?.state==='standards_blocked'?'Blocked by approved standards':word(review?.state)||'Standards not assessed';
  return <div className="reach-observation">
    <strong>{row.device} · {row.action}</strong>
    <p>{status}. No change authorized.</p>
    {rules.map(rule=><div key={rule.version+'/'+rule.rule}>
      <b>{rule.baseline} / {rule.rule}</b> · {word(rule.state)}
      {rule.simulated && <span> · Expected {rule.fact} = {JSON.stringify(rule.expected)}</span>}
      <small title={rule.version}>Version {rule.version.slice(0,12)}</small>
    </div>)}
    {review && <details><summary>Policy review</summary><pre>{JSON.stringify(review,null,2)}</pre></details>}
  </div>;
}

function Outcome({report,clear}) {
  const {result,expires_ms:expiry} = report;
  const {paths=[],targeting,verdict,budget,explanation} = result;
  const cost=targeting?.accounting;
  return <div className="reach-response" role="region" aria-label="Reachability result">
    <div className="reach-title">
      <span className={'badge '+(verdict==='ALLOWED'?'good':'warning')}>{verdict}</span>
      <strong>{word(result.verdict_scope)}</strong>
      <button type="button" onClick={clear}>Clear result</button>
    </div>
    <p>{explanation}</p>
    {targeting && <>
      <p className="reach-meta">{result.tenant} · VRF {result.vrf} · {result.mode==='evidence-replay'?'Replay':'Adaptive reads'} · Valid until {clock(expiry)}</p>
      <div className="reach-paths">
        {paths.map(path=><div key={path.id}>
          <div className="eyebrow">{word(path.id.replace('subject-',''))}</div>
          <ol>{path.hops.map((h,index)=><li key={index}><strong>{h.device}</strong>
            <span>{h.decision}{h.egress?' via '+h.egress:''}{h.next_hop?' to '+h.next_hop:''}</span></li>)}</ol>
          <small>{path.reason}</small>
        </div>)}
      </div>
      <div className="reach-cost">
        <span><b>{budget.device_queries}</b> {budget.device_queries===1?'device':'devices'} queried</span>
        <span><b>{cost.confirmed_commands} / {budget.max_commands}</b> commands confirmed</span>
        <span><b>{cost.confirmed_tools} / {budget.max_tool_calls}</b> tool calls</span>
        <span><b>{cost.archive_hits+cost.cache_hits}</b> reused</span>
      </div>
      {cost.unknown>0 && <p className="notice">A read has an unknown outcome. Check the private operation record before retrying.</p>}
      {targeting.demands.length>0 && <details open><summary>Missing evidence ({targeting.demands.length})</summary>
        <ul>{targeting.demands.map((d,i)=><li key={i}><strong>{d.resource} · {d.direction}</strong> {d.capability} · {word(d.reason)}</li>)}</ul>
      </details>}
      {result.remediation.length>0 && <details open><summary>Recommendations for review</summary>
        {result.remediation.map((r,i)=><Recommendation key={i} row={r} review={result.standards?.find(v=>v.index===i)}/>)}</details>}
      {result.divergences.length>0 && <details><summary>Working reference differences</summary>
        {result.divergences.map((d,i)=><div key={i}>{d.device} · {d.capability} · {d.direction} · {d.earliest_confirmed?'First confirmed divergence':word(d.assessment)}</div>)}</details>}
      <details><summary>Observations ({targeting.facts.length})</summary>
        {targeting.facts.map(row=><div key={row.id} className="reach-observation">
          <strong>{row.query.resource} · {row.query.direction} · {row.query.capability}</strong>
          <small>{row.integration} · {row.tool} · {row.classification} · {row.quality} · {clock(row.observed_ms)}</small>
          <code>{JSON.stringify(row.fact)}</code>
        </div>)}
      </details>
      <details><summary>Full evidence and budget</summary><pre>{JSON.stringify(result,null,2)}</pre></details>
    </>}
  </div>;
}

export default function ReachabilityPanel({call,run,busy}) {
  const [fields,setFields]=useState(blank);
  const [report,setReport]=useState(null);
  const [message,setMessage]=useState('');
  useEffect(()=>{
    if (!report) return;
    const until=Math.max(0,report.expires_ms-Date.now());
    const timer=setTimeout(()=>{setReport(null);setMessage('Evidence expired. Start a new assessment to refresh it.');},Math.min(until,2147483647));
    return ()=>clearTimeout(timer);
  },[report]);
  function change(key,value) {
    setFields(prev=>({...prev,[key]:value}));
    setReport(null);setMessage('');
  }
  function submit(event) {
    event.preventDefault();
    if (busy) return;
    setReport(null);
    const {profile,source,destination,protocol,port,working,compare}=fields;
    const flow={source:source.trim(),destination:destination.trim(),protocol};
    if (protocol!=='icmp') flow.destination_port=Number(port);
    const reference=compare && working.trim()?{...flow,source:working.trim()}:null;
    const nonce=crypto.randomUUID();
    run(async()=>{
      setMessage('Checking approved evidence…');
      try {
        const data=await call({action:'reachability',profile,flow,compare,reference,client_nonce:nonce});
        const value=data?.result;
        if (data?.schema!==1 || data.profile!==profile || data.client_nonce!==nonce ||
            !Number.isSafeInteger(data.expires_ms) || data.expires_ms<=Date.now() ||
            !['ALLOWED','BLOCKED','INDETERMINATE','CONDITIONAL'].includes(value?.verdict) ||
            !(value.truncated || (Array.isArray(value.targeting?.facts) && Array.isArray(value.targeting?.demands) &&
             Array.isArray(value.paths) && value.budget && value.targeting?.accounting)))
          throw Error('The response could not be verified.');
        setReport(data);setMessage('');
      } catch {
        setMessage('No verified result. Check your profile, permissions and operation history before trying again.');
      }
    });
  }
  return <section className="reach-panel" aria-label="Flow reachability">
    <div className="reach-title"><h3>Flow reachability</h3><span className="badge">Read only</span></div>
    <p>Check a single flow with the evidence and query limits approved for your profile.</p>
    <form onSubmit={submit} autoComplete="off">
      <fieldset disabled={busy}>
        <label>Evidence profile<input required pattern="[A-Za-z0-9][A-Za-z0-9_\-]{0,63}" value={fields.profile} onChange={e=>change('profile',e.target.value)}/></label>
        <label>Source IP<input required maxLength={45} value={fields.source} onChange={e=>change('source',e.target.value)}/></label>
        <label>Destination IP<input required maxLength={45} value={fields.destination} onChange={e=>change('destination',e.target.value)}/></label>
        <label>Protocol<select value={fields.protocol} onChange={e=>change('protocol',e.target.value)}>
          <option value="tcp">TCP</option><option value="udp">UDP</option><option value="icmp">ICMP</option>
        </select></label>
        {fields.protocol!=='icmp' && <label>Port<input type="number" min="1" max="65535" required value={fields.port} onChange={e=>change('port',e.target.value)}/></label>}
      </fieldset>
      <div className="reach-controls">
        <label><input type="checkbox" disabled={busy} checked={fields.compare} onChange={e=>change('compare',e.target.checked)}/> Compare a working flow</label>
        {fields.compare && <label>Working source IP<input disabled={busy} maxLength={45} placeholder="Use approved memory" value={fields.working} onChange={e=>change('working',e.target.value)}/></label>}
        <button className="primary" disabled={busy}>Analyze flow</button>
      </div>
    </form>
    <div role="status" aria-live="polite">{message}</div>
    {report && <Outcome report={report} clear={()=>setReport(null)}/>}
  </section>;
}
