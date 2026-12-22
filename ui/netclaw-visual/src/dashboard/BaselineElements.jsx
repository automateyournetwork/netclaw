import React from 'react';

export const human=word=>String(word??'').replaceAll('_',' ');
export const display=value=>value==null?'—':Array.isArray(value)?value.join(', '):typeof value==='object'?JSON.stringify(value):String(value);
export const short=hash=>hash?.slice(0,10);
export const stamp=ms=>ms?new Date(ms).toLocaleString():'Unavailable';

export function Details({title, value, open}) {
  if (value==null) return null;
  return <details open={open}><summary>{title}</summary><pre>{JSON.stringify(value,null,2)}</pre></details>;
}
export function Status({value}) {
  return <span className="bs-status" data-state={value}>{human(value)}</span>;
}
export function Scope({title, hash, children}) {
  return <div className="bs-row"><strong>{title}</strong>
    {hash && <code title={hash}>{short(hash)}</code>}{children}</div>;
}
export function Values({rows}) {
  return <dl className="bs-values">{rows.map(([label,value,note])=><div key={label}>
    <dt>{label}</dt><dd>{display(value)}{note && <small>{human(note)}</small>}</dd>
  </div>)}</dl>;
}
export function Rules({definition}) {
  return <div className="bs-stack">
    <Scope title={definition.id}><small>{Object.entries(definition.scope??{}).map(([k,v])=>k+' = '+v).join(' · ') || 'All applicable resources'}</small></Scope>
    {definition.rules.map(rule=><div key={rule.id} className="bs-rule">
      <Scope title={rule.fact}><span>{human(rule.op)} {rule.value!=null && display(rule.value)}</span></Scope>
      <small>{rule.id} · {rule.mode} · {rule.severity} · {human(rule.evidence)}
        {rule.scope && ' · '+display(rule.scope)}</small>
    </div>)}
    {definition.services?.map(s=><Details key={s.id} title={'Service · '+s.id} value={s}/>)}
    <Details title="Naming conventions" value={definition.names}/>
  </div>;
}
