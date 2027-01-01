import React, { useEffect, useState } from 'react';
import { workspaceFetch } from '../shared/runtime-client.js';
import StudioEditor from './StudioEditor.jsx';
import StudioSchedules from './StudioSchedules.jsx';
import { AUDIT, COUNTERS, ENGINE, METRICS, TRIGGER, WINDOWS, noTurn, summarize,
  sameGraph, validLibrary, validSnapshot, versionKey } from './studio-model.js';
import './workflow-studio.css';

const root = '/api/hud/studio';
const numeric = new Intl.NumberFormat('en-US', { maximumFractionDigits: 3 });
const fmt = value => Number.isFinite(value) ? numeric.format(value) : '—';
const duration = ms => Number.isFinite(ms) ? fmt(ms) + ' ms' : '—';
const utc = at => new Date(at).toISOString().slice(0, 19).replace('T', ' ') + ' UTC';
const source = key => ['mcp','ops','cml'].includes(key) ? key : 'Synthetic · ' + key;
const usageLabel = r => noTurn(r) ? 'No model turn' : r.usage.total === null ? 'Usage unknown' : fmt(r.usage.total) + ' tokens';

function useRead(path, installationId, refresh) {
  const [state, setState] = useState({});
  const key = JSON.stringify([path, installationId, refresh]);
  useEffect(() => {
    const controller = new AbortController();
    let current = true;
    const timer = setTimeout(() => controller.abort(), 60000);
    async function load() {
      try {
        const response = await workspaceFetch(path, { method: 'GET', cache: 'no-store', credentials: 'same-origin',
          headers: { 'X-NetClaw-Installation': installationId }, signal: controller.signal });
        if (!response.ok) throw Error();
        const data = await response.json();
        if (current) setState({ key, data });
      } catch {
        if (current) setState({ key, failed: true });
      } finally { clearTimeout(timer); }
    }
    setState({ key, loading: true });
    load();
    return () => { current = false; clearTimeout(timer); controller.abort(); };
  }, [key, path, installationId]);
  return state.key === key ? state : { loading: true };
}

function Notice({ children, error = false }) {
  return <p className="ws-notice" role={error ? 'alert' : 'status'}>{children}</p>;
}

function Table({ title, headers, children }) {
  const viewport = React.useRef(null);
  const hint = React.useId();
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const box = viewport.current;
    const check = () => setWide(box.scrollWidth > box.clientWidth);
    check();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(check);
    observer.observe(box);
    observer.observe(box.firstElementChild);
    return () => observer.disconnect();
  }, []);
  return <>
    {wide && <small className="ws-scroll-hint" id={hint}>↔ Swipe or scroll horizontally to see all columns.</small>}
    <div ref={viewport} className="table-scroll" role="region" aria-label={title}
      aria-describedby={wide ? hint : undefined} tabIndex={0}>
      <table><thead><tr>{headers.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
        <tbody>{children}</tbody></table>
    </div>
  </>;
}

function Engine({ name }) {
  return <strong className={'ws-engine ws-' + name}>{ENGINE[name]}</strong>;
}

function Graph({ flow }) {
  return <details className="ws-plan">
    <summary>Saved workflow · {flow.steps.length} {flow.steps.length === 1 ? 'step' : 'steps'}</summary>
    <p>Steps appear in saved order. Chat rechecks current approval and provider bindings before execution.</p>
    <ol aria-label="Saved dependencies">{flow.steps.map(s => <li key={s.id}>
      <strong>{s.id}</strong><code>{s.op}</code>
      <small>{s.after.length ? 'After ' + s.after.join(', ') : 'No dependencies'}</small>
    </li>)}</ol>
    <p>Saved definition <code>{flow.definition}</code></p>
  </details>;
}

function Breakdown({ usage }) {
  if (usage.total == null) return null;
  return <>
    {usage.total > 0 && <div className="ws-bar" aria-hidden="true">
      {['cached','uncached','output'].map(k => <span className={'ws-' + k} key={k} style={{ width: (usage[k] / usage.total * 100) + '%' }}/>)}
    </div>}
    <dl className="ws-numbers">{Object.entries(COUNTERS).map(([key, label]) =>
      <div key={key}><dt><i className={'ws-' + key}/>{label}</dt><dd>{fmt(usage[key])}</dd></div>)}</dl>
  </>;
}

function Report({ run }) {
  const { steps, providers, usage, chat, schedule } = run;
  const findings = [['Alerts', run.alerts], ['Gaps', run.gaps], ['Advice', run.advice], ['Notes', run.notes]];
  const measured = steps.filter(s => s.value || s.sample);
  return <article className="ws-report" aria-label="Verified run report">
    <header className="ws-hero">
      <div className="ws-line"><span className="eyebrow">GAIT verified · {source(run.scenario)}</span>
        <time dateTime={run.at}>{utc(run.at)}</time></div>
      <div className="ws-line"><h2 data-status={run.status}>{run.status}</h2><Engine name={run.engine}/></div>
      <div className="ws-facts"><span>{TRIGGER[run.trigger]}</span><span>{duration(run.elapsed_ms)} workflow</span><span>{usageLabel(run)}</span></div>
      {schedule && <p>Scheduled for {utc(schedule.slot)}. OpenClaw ran a direct Studio command for this historical trigger. Check OpenClaw for current job status.</p>}
    </header>
    <section><h3>Findings</h3>
      {run.threshold != null && <p>Assessment threshold · {run.threshold}%</p>}
      {findings.every(([, items]) => !items.length) && <p>No findings recorded.</p>}
      {findings.filter(([, items]) => items.length).map(([name, items]) =>
        <div className="ws-finding" key={name}><strong>{name}</strong><div>{items.map((item, i) => <p key={i}>{item}</p>)}</div></div>)}
    </section>
    <section><h3>Workflow steps</h3>
      <ol className="ws-steps">{steps.map(step => <li key={step.id}>
        <div><strong>{step.id}</strong> <code>{step.op}</code>
          <small>{step.after.length ? 'After ' + step.after.join(', ') : 'No dependencies'}{step.when && ' · When ' + step.when}</small>
          {step.skip_reason && <p>{step.skip_reason}</p>}</div>
        <div><span data-status={step.state}>{step.state}</span><small>{duration(step.ms)}</small></div>
      </li>)}</ol>
    </section>
    <section><h3>Measurements</h3>
      {!measured.length && <p>No measurements recorded.</p>}
      {measured.map(s => <div key={s.id} className="ws-measure"><strong>{s.id} · {s.value?.kind || 'Sample'}</strong>
        {[s.value, s.sample].map((values, i) => values && <dl className="ws-numbers" key={i}>
          {Object.entries(values).filter(([k]) => k !== 'kind').map(([key, value]) =>
            <div key={key}><dt>{i === 1 && 'Sample · '}{key.replaceAll('_', ' ')}</dt><dd>{value == null ? '—' : String(value)}</dd></div>)}
        </dl>)}</div>)}
    </section>
    <section><h3>Provider calls</h3>
      {!providers.length ? <p>No provider calls recorded.</p> :
        <Table title="Provider calls" headers={['Provider and tool','Command','Calls','Time']}>
          {providers.map((p, i) => <tr key={i}><td><strong>{p.provider}</strong><small>{p.tool}</small></td>
            <td>{p.command ?? '—'}</td><td>{fmt(p.calls)}</td><td>{duration(p.ms)}</td></tr>)}
        </Table>}
    </section>
    <section><h3>Chat usage</h3>
      {noTurn(run) ? <p>{TRIGGER[run.trigger]} · No model turn. Token counts and reply checks do not apply.</p> :
        <>{usage.total === null ? <p>Usage unknown. No verified token counts.</p> : <Breakdown usage={usage}/>}
          <p>Model turn · {duration(usage.turnMs)} · Gateway · {duration(chat.gateway_ms)}</p>
          <dl className="ws-numbers">{Object.entries(AUDIT).map(([key, label]) => <div key={key}>
            <dt>{label}</dt><dd>{chat[key] == null ? 'Unknown' : chat[key] ? 'Yes' : 'No'}</dd></div>)}</dl>
        </>}
    </section>
    <section><h3>Evidence</h3>
      <dl className="ws-evidence">{[['NetClaw run', run.run], ['Swamp run', run.swamp_run],
        ...(schedule ? [['Schedule ID', schedule.id], ['Scheduled slot', schedule.slot]] : []),
        ['Baseline', run.baseline], ['Definition', run.definition], ['Result digest', run.result_digest],
        ['GAIT commit', run.gait_commit], ['Format', run.schema]].map(([title, value]) =>
        <div key={title}><dt>{title}</dt><dd><code>{value ?? '—'}</code></dd></div>)}</dl>
      <p>A dash means unavailable or inapplicable.</p>
    </section>
  </article>;
}

function Usage({ runs }) {
  return <section className="panel">
    <h2>Token usage</h2>
    <p>Measured totals for these {runs.length} runs. Each engine may have a different number of measured turns. Reasoning is included in output.</p>
    <div className="ws-split">{Object.keys(ENGINE).map(engine => {
      const result = summarize(runs, engine);
      return <div key={engine} className="ws-summary"><Engine name={engine}/>
        <h3>{result.measured ? fmt(result.totals.total) + ' tokens' : result.count ? 'No measured turns' : 'No runs'}</h3>
        <p>{result.measured} measured · {result.direct} direct · {result.scheduled} scheduled · {result.unknown} unknown</p>
        <Breakdown usage={result.totals}/>
      </div>;
    })}</div>
    <p>Direct and scheduled runs bypass the model. A dash means no measurement. Use Compare engines for matched observations.</p>
    <Table title="Usage by run" headers={['Run · newest first','Engine','Usage','Calls','Cached','Uncached','Output','Total']}>
      {runs.map(r => <tr key={r.run}><td><code>{r.run}</code><small>{TRIGGER[r.trigger]}</small></td>
        <td><Engine name={r.engine}/></td><td>{noTurn(r) ? 'No model turn' : r.usage.total == null ? 'Unknown' : 'Measured'}</td>
        {['calls','cached','uncached','output','total'].map(k => <td key={k}>{fmt(r.usage[k])}</td>)}</tr>)}
    </Table>
  </section>;
}

const fraction = (value, n) => n ? fmt(value) + ' / ' + n : '—';

function Compare({ runs, comparisons }) {
  const sizes = Object.keys(comparisons).sort((a, b) => Number(b) - Number(a));
  const [size, setSize] = useState(sizes[0]);
  const summary = comparisons[size];
  const [stat, setStat] = useState('mean');
  const n = summary?.pairs;
  const rows = runs.slice(0, 2 * n).reverse();
  return <section className="panel">
    <div className="ws-line"><h2>Compare engines</h2>
      {summary && <label>Adjacent pairs <select value={size} onChange={e => setSize(e.target.value)}>
        {sizes.map(s => <option value={s} key={s}>{s} {s === '1' ? 'pair' : 'pairs'}</option>)}
      </select></label>}</div>
    <p>Uses the newest contiguous pairs on this page. Each pair requires one native and one Swamp run. Mixed sources, triggers and incomplete pair windows are omitted.</p>
    {!summary ? <Notice>No matched pairs for this page. Check the engine order, change the history window or view older runs.</Notice> : <>
      <div className="ws-line"><strong>{source(summary.scenario)} · {TRIGGER[runs[0].trigger]} · {rows.length} runs</strong>
        <span>Native first {summary.first.native} · Swamp first {summary.first.swamp}</span></div>
      <div className="ws-split">
        <div className="ws-summary"><span>Matching status</span><h3>{fraction(summary.status_matches, n)}</h3></div>
        <div className="ws-summary"><span>Matching result digest</span><h3>{fraction(summary.result_matches, n)}</h3></div>
      </div>
      {summary.different_results.length > 0 && <Notice error>Different results in pairs {summary.different_results.join(', ')}.</Notice>}
      <p>Two incomplete results can match even when both skipped a read. Pair order below is oldest first.</p>
      <details><summary>Inspect pair identities and outcomes</summary>
        <Table title="Pair identities" headers={['Pair','First run','Second run','Result']}>
          {Array.from({length: n}, (_, i) => <tr key={i}><td>{i + 1}</td>
            {rows.slice(2*i, 2*i + 2).map(r => <td key={r.run}><Engine name={r.engine}/> {r.status}<small>{r.run}</small></td>)}
            <td>{summary.different_results.includes(i + 1) ? 'Different' : 'Match'}</td></tr>)}
        </Table>
      </details>
      <div className="ws-line"><h3>Timing and usage</h3>
        <label>Statistic <select value={stat} onChange={e => setStat(e.target.value)}>
          <option value="mean">Mean</option><option value="median">Median</option><option value="total">Total</option>
        </select></label></div>
      {noTurn(runs[0]) && <p>No model turn. These runs cannot establish token savings or chat accuracy.</p>}
      <Table title="Matched timing and usage" headers={['Metric','Pairs','Native','Swamp', ...(stat === 'mean' ? ['Swamp − native'] : [])]}>
        {Object.entries(METRICS).map(([key, label]) => {
          const m = summary.metrics[key];
          return <tr key={key}><td>{label}</td><td>{m.pairs} / {n}</td><td>{fmt(m.native[stat])}</td><td>{fmt(m.swamp[stat])}</td>
            {stat === 'mean' && <td>{m.mean_delta > 0 ? '+' : ''}{fmt(m.mean_delta)}</td>}</tr>;
        })}
      </Table>
      <p>Only pairs measured on both sides count for each row. A dash means no matched measurement. Timers overlap. Reasoning is included in output.</p>
      <h3>Chat accuracy</h3>
      <Table title="Chat accuracy" headers={['Check','Audited pairs','Native','Swamp','Both']}>
        {Object.entries(AUDIT).map(([key, label]) => {
          const a = summary.chat_accuracy[key];
          return <tr key={key}><td>{label}</td><td>{a.pairs} / {n}</td>
            {['native','swamp','both'].map(k => <td key={k}>{fraction(a[k], a.pairs)}</td>)}</tr>;
        })}
      </Table>
    </>}
  </section>;
}

function Copy({ command }) {
  const [feedback, setFeedback] = useState('');
  async function copy() {
    try { await navigator.clipboard.writeText(command); setFeedback('Copied'); }
    catch { setFeedback('Select the command and copy it manually.'); }
  }
  return <div className="ws-command"><code>{command}</code>
    <button onClick={copy} aria-label={'Copy ' + command}>Copy</button>
    <small role="status">{feedback}</small></div>;
}

function ChatCommands({ run }) {
  const name = versionKey(run);
  return <section className="panel">
    <h2>Copy a chat command</h2>
    <p>Paste one line in authenticated OpenClaw administrator webchat with the main agent. Copying here sends nothing.</p>
    <h3>Read this saved result</h3>
    <Copy command={'/studio-report ' + run.name + ' ' + run.run}/>
    <Copy command={'/studio-receipt ' + run.name + ' ' + run.run}/>
    {run.schedule && <Copy command={'/studio-schedule show ' + run.schedule.id}/>}
    <h3>Check the latest history</h3>
    <Copy command={'/studio show history for ' + name}/>
    <h3>Request a new run</h3>
    <p>Sending any one of these starts a separate execution when enabled. Check scope and recent history first. The source comes from the selected run.</p>
    {Object.keys(ENGINE).map(engine => <Copy key={engine} command={'/studio run ' + name + ' with ' + engine + ' on ' + run.scenario}/>)}
    <details><summary>Equivalent /studio-run commands</summary>
      {Object.keys(ENGINE).map(engine => <Copy key={engine} command={'/studio-run ' + name + ' ' + engine + ' ' + run.scenario}/>)}
    </details>
  </section>;
}

function History({ data, tab, index, choose }) {
  const run = data.runs[index];
  return <div className="ws-detail">
    <aside className="panel ws-history" aria-label="Run history">
      <h2>Run history</h2><p>Newest first · {data.runs.length} shown</p>
      <div>{data.runs.map((r, i) => <button key={r.run} onClick={() => choose(i)} aria-pressed={i === index}>
        <span className="ws-line"><Engine name={r.engine}/><span data-status={r.status}>{r.status}</span></span>
        <time dateTime={r.at}>{utc(r.at)}</time>
        <span>{TRIGGER[r.trigger]} · {r.scenario}</span>
        <small>{r.run.slice(0,8)} · {duration(r.elapsed_ms)}</small>
      </button>)}</div>
    </aside>
    <div key={run.run}>
      <span className="sr-only" role="status">Selected {ENGINE[run.engine]} run {run.run} · {run.status}</span>
      {tab === 'Reports' ? <Report run={run}/> : <ChatCommands run={run}/>}
    </div>
  </div>;
}

function Window({ flow, installationId, limit, offset, onPage, tab, refresh }) {
  const [index, choose] = useState(0);
  const query = new URLSearchParams({name: flow.name, version: flow.version, limit, offset});
  const { data, loading, failed } = useRead(root + '/runs?' + query, installationId, refresh);
  if (loading) return <Notice>Verifying saved runs with GAIT…</Notice>;
  if (failed || !validSnapshot(data, flow, limit) || data.offset !== offset || typeof data.hasMore !== 'boolean' ||
      (flow.exact && !data.runs.every(r => sameGraph(r.steps,flow.steps)))) {
    return <Notice error>Run evidence could not be verified for this version. Check local access and refresh Workflow Studio.</Notice>;
  }
  const { runs, hasMore } = data;
  const graph = flow.exact && <Graph flow={flow}/>;
  if (!runs.length && !offset) return <>{graph}<Notice>No completed runs for this version. The saved workflow is available above.</Notice></>;
  return <>
    {graph}
    <div className="ws-line ws-paging">
      <span role="status">{runs.length ? (offset === 0 ? 'Latest ' + runs.length + (runs.length === 1 ? ' run' : ' runs') : 'Runs ' + (offset + 1) + '–' + (offset + runs.length) + ' from newest') : 'No runs in this window'}</span>
      <div><button disabled={!offset} onClick={() => onPage(offset - limit)}>← Newer</button>
        <button disabled={!hasMore || offset + limit > 200} onClick={() => onPage(offset + limit)}>Older →</button></div>
    </div>
    {runs.length > 0 && (tab === 'Compare engines' ? <Compare {...data}/> :
      tab === 'Token usage' ? <Usage runs={runs}/> : <History data={data} tab={tab} index={index} choose={choose}/>)}
  </>;
}

export default function WorkflowStudio({ installationId, refresh, editorEnabled = false, schedulesEnabled = false, recovery, setRecovery }) {
  const [managing, manage] = useState(false);
  const [editor, setEditor] = useState(null);
  const [revision, bump] = useState(0);
  const [focus, setFocus] = useState(null);
  const snapshot = useRead(root, installationId, [refresh,revision]);
  if (editorEnabled && schedulesEnabled && managing) return <StudioSchedules
    {...{installationId, recovery, setRecovery, Report, refresh}}
    onExit={() => { manage(false); bump(n => n + 1); }}/>;
  if (editorEnabled && editor) return <StudioEditor refresh={refresh} schedulesEnabled={schedulesEnabled} recovery={recovery} installationId={installationId} workflows={editor} setRecovery={setRecovery}
    Report={Report} onExit={item => {
      setFocus(item && {name:item.name,version:item.version,definition:item.definition,
        steps:item.steps.map(({id,op,after}) => ({id,op,after}))});
      setEditor(null);
      bump(n => n + 1);
    }}/>;
  return <>
    {editorEnabled && recovery && <div className="we-entry ws-line">
      <p role="alert">{recovery} No automatic retry.</p>
      <button onClick={() => setRecovery('')}>Dismiss after checking history</button>
    </div>}
    {editorEnabled && <div className="we-entry ws-line">
      <div><strong>Visual editor</strong><p>Create a workflow or open a saved operations version.</p></div>
      {schedulesEnabled && <button className="we-manage" onClick={() => manage(true)}>Manage schedules</button>}
      <button className="primary" disabled={snapshot.loading || !!recovery} onClick={() =>
        setEditor(validLibrary(snapshot.data) ? snapshot.data.workflows : [])}>Open visual editor</button>
    </div>}
    {/* The request key must not become a React key and reset the selected version on refresh. */}
    <Library data={snapshot.data} loading={snapshot.loading} failed={snapshot.failed}
      {...{installationId, refresh, focus, editorEnabled}}/>
  </>;
}

function Library({ data, loading, failed, installationId, refresh, focus, editorEnabled }) {
  const [selected, select] = useState(focus);
  const [limit, setLimit] = useState(10);
  const [offset, setOffset] = useState(0);
  const [tab, setTab] = useState('Reports');
  // Bind the initial selection too. A later refresh can reorder or replace library entries.
  useEffect(() => {
    if (!selected && validLibrary(data) && data.workflows.length) select(data.workflows[0]);
  }, [selected, data]);
  if (loading) return <Notice>Loading saved workflows…</Notice>;
  if (failed || !validLibrary(data)) return <Notice error>Workflow library unavailable. Check your local owner session and refresh.</Notice>;
  if (!data.workflows.length) return <Notice>No saved workflows. {editorEnabled ? 'Open the visual editor to create your first version.' : 'Draft and approve a version in Workflow Studio chat first.'}</Notice>;
  if (!selected) return <Notice>Opening first saved version…</Notice>;
  // Only a verified editor load/save may supplement a full index. An indexed entry always wins.
  const omitted = editorEnabled && focus && data.workflows.length === 100 &&
    validLibrary({workflows:[focus]}) && !data.workflows.some(item => versionKey(item) === versionKey(focus));
  const choices = omitted ? [{...focus,exact:true}, ...data.workflows] : data.workflows;
  const flow = choices.find(item => versionKey(item) === versionKey(selected) &&
    item.definition === selected.definition && sameGraph(item.steps, selected.steps));
  return <div className="workflow-studio">
    <div className="ws-controls">
      <label>Saved workflow and version
        <select value={flow ? versionKey(flow) : ''} onChange={e => {
          select(choices.find(item => versionKey(item) === e.target.value));
          setOffset(0);
        }}>
          {!flow && <option value="" disabled>Select a version</option>}
          {choices.map(w => <option key={versionKey(w)} value={versionKey(w)}>{versionKey(w)}</option>)}
        </select>
      </label>
      <label>Runs per page
        <select value={limit} onChange={e => { setLimit(Number(e.target.value)); setOffset(0); }}>
          {WINDOWS.map(n => <option key={n}>{n}</option>)}
        </select>
      </label>
      <span className="eyebrow">Private library · {data.workflows.length} {data.workflows.length === 1 ? 'version' : 'versions'}</span>
    </div>
    {!flow ? <Notice error>The selected version changed or is no longer listed. Check the saved version before selecting it again.</Notice> : <>
      {!flow.exact && <Graph key={flow.definition} flow={flow}/>}
      <div className="ws-tabs" role="group" aria-label="Workflow views">
        {['Reports','Compare engines','Token usage','Chat commands'].map(label =>
          <button key={label} aria-pressed={tab === label} onClick={() => setTab(label)}>{label}</button>)}
      </div>
      <Window key={[flow.definition, limit, offset].join('/')} {...{ flow, installationId, limit, offset, tab, refresh }} onPage={setOffset}/>
    </>}
  </div>;
}
