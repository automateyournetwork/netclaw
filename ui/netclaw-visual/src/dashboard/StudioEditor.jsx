import React, { useEffect, useId, useRef, useState } from 'react';
import { workspaceFetch } from '../shared/runtime-client.js';
import { ENGINE, versionKey, validSnapshot, sameGraph } from './studio-model.js';
import { REPORT, STATUS, SUBNET, argumentNames, digest, engines, starter, reviewedCatalog, fromDraft,
  toDraft, addNode, moveNode, draftIssue, sameSteps, sameDraft } from './studio-editor-model.js';
import './studio-editor.css';

const errors = {
  invalid:'Check the step labels, arguments, dependencies and scope.',
  unavailable:'Studio is unavailable. Check the local runtime, provider bindings and active GAIT session.',
  unsupported:'This version cannot be edited here. Open a reviewed operations workflow.',
  stale:'This version has changed. Return to the library and load the latest version.',
  draft:'A draft already exists. Check it in chat before creating another version.',
  scope:'Check the approved router aliases, provider bindings and scope.',
  review:'The review is no longer valid. Check the draft again.',
  approval:'Approval was refused. Check the saved definition and request another review.',
  busy:'Another Studio operation is in progress. Check history before continuing.',
  expired:'The review expired. Request a new review and check the details again.',
  forbidden:'Access denied. Check the local owner session and editor permissions.',
};
const opNames = { status:'Lab status', fleetbgp:'Fleet BGP', images:'Image inventory', peers:'BGP peers',
  subnet:'Subnet summary', resources:'CPU and memory', nodes:'Node readiness', snapshot:'Private snapshot',
  comparison:'Compare snapshot', links:'Topology links', capacity:'Lab capacity', management:'Management' };
const opname = rule => opNames[rule.output] || rule.output;
const isWrite = rule => rule?.effect === 'private-snapshot';
const snapshotNotice = 'One-use private write. A successful snapshot reserves its alias. It cannot be overwritten. Check history before any new attempt.';
const actions = { catalog:'Reading reviewed operations', load:'Loading saved definition', preview:'Checking draft',
  save:'Saving one version', prepareRun:'Checking execution scope', run:'Running and verifying the GAIT report' };

async function post(installationId, request) {
  const response = await workspaceFetch('/api/hud/studio/editor', {
    method:'POST', credentials:'same-origin', cache:'no-store',
    headers:{ 'Content-Type':'application/json', 'X-NetClaw-Installation':installationId },
    body:JSON.stringify(request),
  });
  const result = await response.json();
  if (!response.ok) {
    const error = Error('Studio refused');
    error.code = result?.error;
    throw error;
  }
  return result;
}

function EngineChoice({ label, value, onChange }) {
  return <label>{label}<select value={value} onChange={e => onChange(e.target.value)}>
    {engines.map(engine => <option key={engine} value={engine}>{ENGINE[engine]}</option>)}
  </select></label>;
}

function Starters({ workflows, onLoad, onStart, catalog }) {
  const [choice, setChoice] = useState('');
  const [name, setName] = useState('');
  const [version, setVersion] = useState('');
  const exact = /^[a-z][a-z0-9-]{0,47}$/.test(name) && /^[1-9][0-9]{0,7}$/.test(version);
  const available = workflows.find(w => versionKey(w) === choice);
  const cards = [
    ['blank','Blank workflow','Choose operations and connect their dependencies.'],
    ['subnet','Local subnet','Calculate a network prefix without contacting routers.'],
    ['lab','Six-router BGP','Check lab readiness, IPv4 BGP and the IOS image inventory.'],
  ];
  return <section className="panel">
    <span className="eyebrow">Create a private report</span>
    <h2>Start a workflow</h2>
    <div className="we-starters">{cards.map(([key, label, detail], i) => {
      const supported = starter(key).nodes.every(n => catalog.has(n.op));
      return <button key={key} onClick={() => onStart(starter(key))} disabled={!supported}>
        <span className="eyebrow">0{i+1} · {key === 'lab' ? 'CML + pyATS' : key === 'blank' ? 'Custom' : 'Local'}</span>
        <strong>{label}</strong><span>{supported ? detail : 'Required operations unavailable.'}</span>
      </button>;
    })}</div>
    <h3>Open a saved version</h3>
    <p>Use Back to library to refresh this list after saving a version.</p>
    {!workflows.length ? <p>No versions listed.</p> : <>
      <p>Choose a reviewed operations workflow to run it or start a new version. Earlier versions stay intact.</p>
      <div className="we-fields">
        <label>Saved version<select value={choice} onChange={e => setChoice(e.target.value)}>
          <option value="">Select a workflow</option>
          {workflows.map(w => <option key={versionKey(w)}>{versionKey(w)}</option>)}
        </select></label>
        <button disabled={!available} onClick={() => onLoad(available)}>Load version</button>
      </div>
      {workflows.length === 100 && <>
        <p>The list shows up to 100 versions. Open an omitted version by its exact name and number.</p>
        <div className="we-fields">
          <label>Exact workflow name<input maxLength={48} value={name} autoComplete="off" onChange={e => setName(e.target.value)}/></label>
          <label>Version number<input inputMode="numeric" maxLength={8} placeholder="1" value={version}
            onChange={e => setVersion(e.target.value)}/></label>
          <button disabled={!exact} onClick={() => onLoad({name, version:Number(version)})}>Load exact version</button>
        </div>
      </>}
    </>}
  </section>;
}

// Every operation has at most one earlier readiness guard. The final report collects
// all branches. Route an edge that crosses a whole column above the intervening nodes.
function Diagram({ form, catalog, active, choose, immutable }) {
  const marker = 'we-arrow-' + useId().replaceAll(':','');
  const nodes = [...form.nodes, { key:'final', id:form.reportId, op:REPORT, parents:form.nodes.map(n => n.key) }];
  const levels = new Map(), widths = [];
  const positions = nodes.map((node, i) => {
    const column = node.parents.reduce((max, ref) => Math.max(max, (levels.get(ref) ?? -1) + 1), 0);
    levels.set(node.key, column);
    const row = widths[column] || 0;
    widths[column] = row + 1;
    return { node, column, row, i };
  });
  const rows = Math.max(...widths);
  const width = 204 * widths.length + 2;
  const height = 104 * rows + 34;
  const points = new Map(positions.map(({node, column, row}) => [node.key, {
    x:17 + 204 * column, y:32 + 104 * (row + (rows - widths[column]) / 2),
  }]));
  return <div className="we-map" role="region" tabIndex={0} aria-label="Workflow dependency graph">
    <div style={{ width, height }}>
      <svg width={width} height={height} aria-hidden="true">
        <defs><marker id={marker} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">
          <path d="M0 0 L8 4 L0 8 Z" fill="#79ceb9"/></marker></defs>
        {nodes.flatMap(n => n.parents.map(key => {
          const from = points.get(key), to = points.get(n.key);
          const x = from.x + 168, y = from.y + 40, end = to.x - 3, dest = to.y + 40;
          const path = end - x > 100
            ? 'M' + x + ' ' + y + 'H' + (x+13) + 'V14H' + (end-11) + 'V' + dest + 'H' + end
            : 'M' + x + ' ' + y + 'C' + (x+22) + ' ' + y + ' ' + (end-22) + ' ' + dest + ' ' + end + ' ' + dest;
          return <path key={key + '-' + n.key} d={path} stroke="#79ceb9" strokeWidth="1.7" fill="none" markerEnd={'url(#' + marker + ')'}/>;
        }))}
      </svg>
      {positions.map(({node, i}) => {
        const point = points.get(node.key), final = node.op === REPORT;
        const parents = node.parents.map(k => nodes.find(n => n.key === k)?.id);
        const label = final ? 'Private report' : opname(catalog.get(node.op));
        const caption = parents.length ? 'After ' + parents.join(', ') : 'Start';
        const descriptor = (i+1) + ' · ' + label + ' · ' + node.id + ' · ' + caption;
        return <button key={node.key} className={final ? 'we-final' : ''} title={descriptor}
          aria-label={descriptor} aria-pressed={active === node.key} style={{left:point.x, top:point.y}}
          onClick={() => choose(node.key)}>
          <span>{String(i+1).padStart(2,'0')} · {node.id || 'Unnamed'}</span>
          <strong>{label}</strong><small>{final ? parents.length + (parents.length === 1 ? ' input' : ' inputs') : caption}</small>
        </button>;
      })}
    </div>
    <p>{immutable ? 'Select a step to inspect it.' : 'Select a step to edit it.'} Arrows show dependencies. Scroll to see the full graph.</p>
  </div>;
}

function NodeDetails({ form, update, active, choose, catalog, immutable }) {
  const nodes = form.nodes;
  const i = nodes.findIndex(n => n.key === active);
  if (i < 0) return <div className="we-info">
    <span className="eyebrow">Fixed final step</span><h3>Private report</h3><code>{form.reportId} · studio.report</code>
    <p>Collects all {nodes.length} operations in saved order. No external delivery.</p>
    {nodes.length > 0 && <p>After {nodes.map(n => n.id).join(', ')}</p>}
  </div>;
  const node = nodes[i], rule = catalog.get(node.op);
  const replace = patch => update({...form, nodes:nodes.map(n => n === node ? {...node,...patch} : n)});
  const guards = nodes.slice(0,i).filter(n => catalog.get(n.op).output === 'status');
  const used = nodes.some(n => n.parents.includes(active));
  return <div className="we-info">
    <span className="eyebrow">Step {i+1} · {rule.local ? 'Local' : 'Lab'}</span>
    <h3>{opname(rule)}</h3><code>{node.op}</code>
    <p>{rule.provider} · {rule.effect}</p>
    {isWrite(rule) && <p className="we-warning">{snapshotNotice}</p>}
    <label>Step ID<input value={node.id} readOnly={immutable} maxLength={32} onChange={e => replace({id:e.target.value})}/></label>
    {rule.argument !== 'none' && <label>{argumentNames[rule.argument]}
      <input value={node.argument} readOnly={immutable} autoComplete="off" maxLength={80}
        placeholder={rule.argument === 'cidr' ? '192.0.2.0/24' : 'private-alias'} onChange={e => replace({argument:e.target.value})}/>
    </label>}
    {rule.dependency === 'status' ? <label>Run after lab readiness
      <select disabled={immutable} value={node.parents[0] ?? ''} onChange={e => replace({parents:e.target.value === '' ? [] : [Number(e.target.value)]})}>
        <option value="">Select earlier status step</option>
        {guards.map(g => <option key={g.key} value={g.key}>{g.id}</option>)}
      </select>
    </label> : <p>Independent step</p>}
    {!immutable && <>
      <div className="we-actions">
        {[-1,1].map(by => <button key={by} disabled={!moveNode(nodes,i,by)}
          onClick={() => update({...form, nodes:moveNode(nodes,i,by)})}>{by < 0 ? 'Move up' : 'Move down'}</button>)}
        <button className="we-remove" disabled={used} onClick={() => {
          const remaining = nodes.filter(n => n !== node);
          update({...form, nodes:remaining});
          choose(remaining[Math.min(i,remaining.length-1)]?.key ?? 'final');
        }}>Remove step</button>
      </div>
      {used && <small>Disconnect dependent steps before removing this one.</small>}
    </>}
  </div>;
}

function Builder({ form, update, catalog, immutable }) {
  const [active, choose] = useState(form.nodes[0]?.key ?? 'final');
  const [operation, setOperation] = useState('');
  const add = () => {
    const next = addNode(form,catalog.get(operation),catalog);
    update(next);
    choose(next.nodes.at(-1).key);
    setOperation('');
  };
  return <>
    <div className="we-fields">
      <label>Workflow name<input autoComplete="off" placeholder="daily-health" value={form.name} maxLength={48}
        readOnly={immutable || !!form.base} onChange={e => update({...form,name:e.target.value})}/></label>
      {!immutable && <EngineChoice label="Default engine" value={form.engine} onChange={engine => update({...form,engine})}/>}
      <label>Router aliases<input placeholder="Leave empty for local" value={form.aliases} readOnly={immutable}
        onChange={e => update({...form,aliases:e.target.value})}/></label>
    </div>
    <div className="ws-line we-description"><span>{form.aliases.trim() ? 'CML · ' + form.aliases : 'Local scope'}</span>
      <span>{form.nodes.length}/15 operations · Private report</span></div>
    <div className="we-layout">
      <div>
        <Diagram {...{form, catalog, active, choose, immutable}}/>
        {!immutable && <div className="we-fields">
          <label>Reviewed operation<select value={operation} onChange={e => setOperation(e.target.value)}>
            <option value="">Choose an operation</option>
            {[true,false].map(local => <optgroup key={String(local)} label={local ? 'Local' : 'CML and pyATS'}>
              {[...catalog.values()].filter(r => r.local === local).map(r =>
                <option key={r.op} value={r.op}>{opname(r)} · {r.op}</option>)}
            </optgroup>)}
          </select></label>
          <button onClick={add} disabled={!operation || form.nodes.length >= 15}>Add step</button>
        </div>}
      </div>
      <NodeDetails {...{form, update, active, choose, catalog, immutable}}/>
    </div>
  </>;
}

function Approval({ review, catalog, onApprove, onCancel }) {
  const run = review.action === 'run';
  const {version, engine, name, routers, steps, definition} = review;
  const heading = useRef(null);
  useEffect(() => { heading.current?.focus(); }, []);
  return <section className="we-review">
    <span className="eyebrow">{run ? 'One execution' : 'New immutable version'}</span>
    <h3 tabIndex={-1} ref={heading}>Review {run ? 'run' : 'version'} · {name} v{version}</h3>
    <p><strong>{run ? 'Execution' : 'Default'} engine · {ENGINE[engine]}</strong> · Reviewed operations (ops)</p>
    <p><strong>{routers.length ? 'Router aliases · ' + routers.join(', ') : 'Local scope · No router access'}</strong></p>
    <ol>{steps.map(s => <li key={s.id}>
      <strong>{s.id}</strong> <code>{s.op}</code>
      <small>{s.after.length ? 'After ' + s.after.join(', ') : 'No dependencies'}
        {s.argument && ' · ' + argumentNames[catalog.get(s.op).argument] + ' · ' + s.argument}
        {s.op === REPORT ? ' · Private output' : ' · ' + catalog.get(s.op).provider + ' · ' + catalog.get(s.op).effect}</small>
    </li>)}</ol>
    {steps.some(s => isWrite(catalog.get(s.op))) && <p className="we-warning">{snapshotNotice}</p>}
    <p>Definition <code>{definition}</code></p>
    {run && <p className="we-warning">A long run can cause a scheduled workflow to miss its 10-minute launch window.</p>}
    <p>{run ? 'This starts the full workflow once, with no model turn. It may collect fresh data.' :
      'Saving creates this version without starting the workflow. Changing the draft clears this review.'} Approvals expire in five minutes.</p>
    <div className="we-actions">
      <button onClick={onCancel}>Cancel review</button>
      <button className="primary" onClick={onApprove}>{run ? 'Approve and run once' : 'Approve and save v' + version}</button>
    </div>
  </section>;
}

function matchesRun(report, saved, engine) {
  return report?.trigger === 'direct' && report.scenario === 'ops' && report.engine === engine &&
    (engine === 'native' ? report.swamp_run === null : !!report.swamp_run) &&
    validSnapshot({ ...saved, runs:[report], comparisons:{} },saved,2) &&
    sameGraph(report.steps, saved.steps);
}

export default function StudioEditor({ installationId, workflows, onExit, Report, setRecovery }) {
  const [catalog, setCatalog] = useState(null);
  const [form, setForm] = useState(null);
  const [saved, setSaved] = useState(null);
  const [runEngine, setRunEngine] = useState('native');
  const [review, setReview] = useState(null);
  const [report, setReport] = useState(null);
  const [message, setMessage] = useState('');
  const [uncertain, setUncertain] = useState('');
  const [busy, setBusy] = useState('');
  const pending = useRef(false);
  const mounted = useRef(true);
  const draft = form && toDraft(form);
  const issue = form && !saved && draftIssue(draft, catalog);

  // Consume the displayed ticket synchronously. No fallback request, retry or automatic dispatch.
  async function request(body, accept) {
    if (pending.current || uncertain) return;
    const commit = body.action === 'save' || body.action === 'run';
    const requestedAt = new Date().toISOString().slice(0,19).replace('T',' ') + ' UTC';
    const warning = body.action === 'save' ?
      'Save unconfirmed. Check the library and the GAIT log for ' + draft.name + ' v' + (draft.base+1) + ' before another attempt.' :
      body.action === 'run' ? 'Run unconfirmed. ' + ENGINE[runEngine] + ' requested around ' + requestedAt +
        '. Check run history and the GAIT log for ' + versionKey(saved) + ' before another attempt.' : '';
    // Only a recovery hint survives a navigation away from this editor, never a ticket.
    if (commit) setRecovery(warning);
    pending.current = true;
    setBusy(body.action);
    setReview(null);
    setMessage('');
    try {
      const data = await post(installationId,body);
      if (mounted.current) {
        accept(data);
        if (commit) setRecovery('');
      }
    } catch (error) {
      if (!mounted.current) return;
      const known = Object.hasOwn(errors,error.code);
      if (commit && (!known || ['uncertain','unavailable'].includes(error.code))) {
        setUncertain(warning);
      } else {
        if (commit) setRecovery('');
        setMessage(known ? errors[error.code] : errors.unavailable);
      }
    } finally {
      pending.current = false;
      if (mounted.current) setBusy('');
    }
  }

  useEffect(() => {
    mounted.current = true;
    request({action:'catalog'}, data => setCatalog(reviewedCatalog(data.operations)));
    return () => { mounted.current = false; };
  }, []);
  useEffect(() => {
    if (!review) return;
    const timer = setTimeout(() => { setReview(null); setMessage(errors.expired); }, 300000);
    return () => clearTimeout(timer);
  }, [review]);

  function reset(next) {
    setForm(next);
    setReview(null);
    setMessage('');
    setSaved(null);
    setReport(null);
  }
  function openSaved(item, draft) {
    const version = {...draft, name:item.name, version:item.version, definition:item.definition, base:item.version};
    setSaved(version);
    setRunEngine(version.engine);
    setForm(fromDraft(version));
    setReport(null);
  }
  function load(item) {
    const indexed = workflows.find(w => versionKey(w) === versionKey(item));
    if (!indexed && workflows.length !== 100) return;
    request({action:'load',name:item.name,version:item.version}, data => {
      const d = data.draft;
      if (typeof data.definition !== 'string' || !digest.test(data.definition) ||
          (indexed && (indexed.definition !== data.definition || !sameGraph(d.steps,indexed.steps))) ||
          d.name !== item.name || d.base !== item.version ||
          !engines.includes(d.engine) || d.steps.at(-1)?.op !== REPORT || draftIssue(d,catalog)) throw Error();
      openSaved({...item,definition:data.definition},d);
    });
  }
  function preview() {
    if (issue || saved) return;
    request({action:'preview',draft}, data => {
      if (!digest.test(data.review) || !digest.test(data.ticket) || data.version !== draft.base+1 ||
          !sameDraft(data.draft,draft)) throw Error();
      setReview({ ...data.draft,version:data.version,definition:data.review,ticket:data.ticket,action:'save' });
    });
  }
  function prepare() {
    const {name, version, definition} = saved;
    setReport(null);
    request({action:'prepareRun',name,version,definition,engine:runEngine}, data => {
      if (!digest.test(data.ticket) || data.name !== name || data.version !== version ||
          data.definition !== definition || data.engine !== runEngine ||
          JSON.stringify(data.routers) !== JSON.stringify(saved.routers) || !sameSteps(data.steps,saved.steps)) throw Error();
      setReview({...data,action:'run'});
    });
  }
  function approve() {
    if (!review) return;
    const {action, ticket} = review;
    request({action,ticket}, data => {
      if (action === 'save') {
        if (data.name !== review.name || data.version !== review.version || data.definition !== review.definition) throw Error();
        openSaved(data,draft);
      } else {
        if (!matchesRun(data.report,saved,runEngine)) throw Error();
        setReport(data.report);
      }
    });
  }
  function leave(destination) {
    if (!uncertain && form && !saved && !window.confirm('Discard this unsaved draft?')) return;
    if (destination === 'library') onExit(saved);
    else reset(null);
  }
  const phase = report ? 'Verified report' : review ? (saved ? 'Review run' : 'Review version') :
    saved ? 'Saved version' : form ? 'Draft' : 'Choose a starting point';
  return <div className="workflow-studio we-editor">
    <div className="ws-line">
      <span className="eyebrow">Visual editor · {phase}</span>
      <div className="we-actions">
        {form && !uncertain && <button disabled={!!busy} onClick={() => leave('start')}>Start over</button>}
        <button disabled={!!busy} onClick={() => leave('library')}>Back to library</button>
      </div>
    </div>
    {message && <p className="ws-notice" role="alert">{message}</p>}
    {uncertain && <p className="ws-notice" role="alert">{uncertain} No automatic retry.</p>}
    {busy && <p className="ws-notice" role="status">{actions[busy]}…</p>}
    {catalog && !uncertain && <fieldset disabled={!!busy}>
      {!form ? <Starters workflows={workflows} onLoad={load} onStart={reset} catalog={catalog}/> : <>
        <section className="panel">
          <div className="ws-line">
            <h2>{saved ? versionKey(saved) : draft.base ? 'Edit from v' + draft.base : 'Design a workflow'}</h2>
            {saved && <button onClick={() => reset(form)}>Edit as new version</button>}
          </div>
          {saved && <p>Saved version · Default engine {ENGINE[saved.engine]} · Execution requires a separate review.</p>}
          {saved && <p>Saved definition <code>{saved.definition}</code></p>}
          <Builder {...{form, catalog}} update={reset} immutable={!!saved}/>
          {!saved && !review && <div className="ws-line we-footer">
            <p role="status">{issue || 'Review the new version before saving. This step collects no device data.'}</p>
            <button className="primary" disabled={!!issue} onClick={preview}>Review version</button>
          </div>}
          {saved && <div className="we-fields we-footer">
            <EngineChoice label="Execution engine" value={runEngine} onChange={value => {
              setRunEngine(value); setReview(null); setMessage(''); setReport(null);
            }}/>
            {!review && <button className="primary" onClick={prepare}>Review run</button>}
          </div>}
        </section>
        {review && <Approval review={review} catalog={catalog} onApprove={approve} onCancel={() => setReview(null)}/>}
        {report && <div className="we-result"><p role="status">Verified {ENGINE[report.engine]} report for {versionKey(saved)}</p>
          <Report run={report}/></div>}
      </>}
    </fieldset>}
  </div>;
}
