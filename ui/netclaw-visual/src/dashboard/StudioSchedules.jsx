import React, { useEffect, useRef, useState } from 'react';
import { workspaceFetch } from '../shared/runtime-client.js';
import { post } from './studio-editor-client.js';
import { digest, engines } from './studio-editor-model.js';
import { ENGINE, validSnapshot, versionKey } from './studio-model.js';
import { samePlan, sameReview, sameSchedule, toWhen, validSchedule, validSchedules, validWhen } from './studio-schedule-model.js';
import './studio-schedules.css';

const messages = {
  disabled:'Scheduling is disabled. Check the HUD scheduling opt-in, Studio plugin permissions and local OpenClaw cron settings.',
  time:'Check the daily time and IANA time zone or choose a UTC time at least one minute in the future.',
  workflow:'This version cannot be scheduled. Check repeatable inputs, approved scope and engine setup.',
  scope:'Check the saved workflow and its approved device or provider bindings.',
  invalid:'Check the workflow and time settings.',
  limit:'20 schedules retained. Review and remove an unused schedule first.',
  changed:'The schedule or gateway job changed. Refresh schedules and inspect the exact job.',
  stale:'The saved definition or schedule changed. Reload it before reviewing again.',
  gateway:'OpenClaw cron unavailable. Check the local gateway and scheduling permissions.',
  unknown:'Unknown schedule. Refresh schedules to check retained entries.',
  busy:'Studio is busy. Check the schedule list before continuing.',
  expired:'The review expired. Check the details and review again.',
  forbidden:'Access denied. Check your local owner session and scheduling permissions.',
  unavailable:'Could not verify schedules. Check the local OpenClaw gateway, Studio plugin and HUD settings.',
  report:'Could not verify the scheduled report. Check owner access, connectivity and GAIT evidence.',
  missingReport:'No exact match in the latest 10 runs. Check older history or use the report command in private webchat.',
};
const stateText = {
  pending:'Registration is unconfirmed. Inspect the gateway before creating another job.',
  removing:'Removal is incomplete. Check the gateway before another action.',
  active:'Registered with OpenClaw. A scheduled time alone does not confirm a result.',
  completed:'The one-time occurrence has a verified run. Check the report for its result.',
  disabled:'The gateway job is disabled. Check the gateway before expecting a run.',
  unlinked:'The gateway job could not be matched. Check the local registration.',
  unconfirmed:'The slot has no confirmed outcome. Check history and GAIT before another attempt.',
  queued:'Waiting for a worker. Any slot and run below belong to an earlier attempt.',
  running:'The current slot is claimed. Refresh to check for a verified run.',
};
const zones = Array.from(new Set(['UTC','America/Toronto',...(Intl.supportedValuesOf?.('timeZone') || [])]));
const utc = stamp => stamp ? stamp.slice(0,19).replace('T',' ') + ' UTC' : '—';
const timing = when => when[0] === 'daily' ? 'Daily · ' + when[1] + ' ' + when[2] : 'Once · ' + utc(when[1]);
const intent = item => versionKey(item) + ' · ' + ENGINE[item.engine] + ' · ' + timing(item.when);
const changed = () => Object.assign(Error(),{code:'changed'});

async function fetchReport(installationId, item) {
  const query = new URLSearchParams({name:item.name,version:item.version,limit:10,offset:0});
  const response = await workspaceFetch('/api/hud/studio/runs?' + query, {
    method:'GET', credentials:'same-origin', cache:'no-store', headers:{'X-NetClaw-Installation':installationId},
    signal:AbortSignal.timeout(60000),
  });
  const data = await response.json();
  if (!response.ok || !validSnapshot(data,item,10) || data.offset !== 0) throw Error();
  // A completed cron invocation is not evidence that this workflow returned a report.
  const run = data.runs.find(r => r.run === item.run);
  if (!run) throw Object.assign(Error(), {code:'missingReport'});
  if (run.trigger !== 'scheduled' || run.schedule.id !== item.id || run.schedule.slot !== item.slot ||
      run.engine !== item.engine || run.scenario !== item.source) throw Error();
  return run;
}

function ScheduleForm({ saved, form, change, review, onPrepare }) {
  const daily = form.frequency === 'daily';
  const snapshot = saved.steps.some(s => s.op === 'pyats-state-compare.snapshot');
  const field = key => ({value:form[key],onChange:e => change({...form,[key]:e.target.value})});
  return <section className="panel">
    <div className="ws-line">
      <h2>{versionKey(saved)}</h2><span className="eyebrow">Private report · No model turn</span>
    </div>
    <p>Choose one engine for every step. The saved default stays {ENGINE[saved.engine]}.</p>
    {snapshot ? <p className="we-warning" role="alert">One-use snapshots cannot be scheduled, even once. Save a workflow that compares an existing snapshot instead.</p> : <>
      <div className="we-fields sc-form">
        <label>Schedule engine<select {...field('engine')}>
          {engines.map(e => <option value={e} key={e}>{ENGINE[e]}</option>)}
        </select></label>
        <label>Frequency<select {...field('frequency')}>
          <option value="daily">Daily</option><option value="once">Once (UTC)</option>
        </select></label>
        {daily ? <>
          <label>Daily time<input type="time" {...field('daily')} required/></label>
          <label>Time zone (IANA)<input list="studio-zones" {...field('timeZone')} placeholder="America/Toronto" autoComplete="off" maxLength={64} required/></label>
          <datalist id="studio-zones">{zones.map(zone => <option key={zone} value={zone}/>)}</datalist>
        </> : <label>Run once (UTC)<input type="datetime-local" step="1" {...field('once')} required/></label>}
      </div>
      <div className="ws-line we-footer">
        <p>{daily ? 'Local time in the selected zone. A clock change may skip a minute. At most one start per local date.' :
          'Enter UTC, at least one minute in the future. No browser time-zone conversion.'}</p>
        {!review && <button className="primary" disabled={!validWhen(toWhen(form))} onClick={onPrepare}>Review schedule</button>}
      </div>
    </>}
  </section>;
}

function Approval({ review, approve, cancel }) {
  const heading = useRef(null);
  useEffect(() => { heading.current?.focus(); }, []);
  const remove = review.action === 'removeSchedule';
  const plan = remove ? review.item : review;
  return <section className="we-review">
    <span className="eyebrow">OpenClaw cron · {remove ? 'Stop future starts' : 'Private report'}</span>
    <h3 tabIndex={-1} ref={heading}>Review {remove ? 'removal' : 'schedule'} · {versionKey(plan)}</h3>
    <p><strong>{timing(plan.when)}</strong> · {ENGINE[plan.engine]} · {remove ? plan.source : 'ops'}</p>
    {remove ? <>
      <p>Studio schedule ID <code>{plan.id}</code> · {plan.state}</p>
      <p>Next start · {utc(plan.next)}</p>
      <p className="we-warning">Removing stops future starts. A claimed run may finish. Saved versions, run history and GAIT evidence stay available.</p>
    </> : <>
      <p>{plan.routers.length ? 'Router aliases · ' + plan.routers.join(', ') : 'Local scope · No router access'}</p>
      <ol>{plan.steps.map(s => <li key={s.id}><strong>{s.id}</strong> <code>{s.op}</code>
        <small>{s.after.length ? 'After ' + s.after.join(', ') : 'No dependencies'}{s.argument && ' · ' + s.argument}</small>
      </li>)}</ol>
      <p>OpenClaw will start the workflow at the scheduled time without another prompt. No model turn, delivery or alerts. Keep GAIT and required providers available.</p>
      <p className="we-warning">Space out slow jobs. A queued start expires after ten minutes.</p>
    </>}
    <p>Definition <code>{plan.definition}</code></p>
    <p>One approval, valid for five minutes.</p>
    <div className="we-actions">
      <button onClick={cancel}>Cancel review</button>
      <button className={remove ? 'we-remove' : 'primary'} onClick={approve}>Approve {remove ? 'removal' : 'schedule'}</button>
    </div>
  </section>;
}

function Snapshot({ items, selected, choose, refresh, prepare, openReport, canReview }) {
  if (items && !items.length) return <section className="panel">
    <h2>No retained schedules</h2><p>Open the visual editor, load a saved operations version and choose Schedule workflow.</p>
  </section>;
  return <div className={items ? 'ws-detail' : ''}>
    {items && <aside className="panel ws-history sc-history" aria-label="Retained schedules">
      <h2>Schedules</h2>
      <p>{items.length} / 20 retained · Includes completed jobs</p>
      {items.length > 1 && <p className="sc-swipe">Swipe or scroll horizontally to see more schedules.</p>}
      <div>{items.map(item => <button key={item.id} aria-pressed={selected?.id === item.id} onClick={() => choose(item)}>
        <span className="ws-line"><strong className={'ws-engine ws-' + item.engine}>{ENGINE[item.engine]}</strong>
          <span className="sc-state" data-state={item.state}>{item.state}</span></span>
        <strong>{versionKey(item)}</strong>
        <span>{timing(item.when)}</span>
        <small>Next · {utc(item.next)}</small><small>ID · {item.id.slice(0,8)}</small>
      </button>)}</div>
    </aside>}
    {items && !selected && <p className="ws-notice">Select a schedule to inspect its ID, timing and last slot.</p>}
    {selected && <section className="panel sc-detail">
      <div className="ws-line"><strong className={'ws-engine ws-' + selected.engine}>{ENGINE[selected.engine]} · {selected.source}</strong>
        <button onClick={refresh}>Refresh selected</button></div>
      <h2>{versionKey(selected)}</h2>
      <p>{timing(selected.when)}</p>
      <div className="sc-status" data-state={selected.state}>
        <strong>{selected.state}</strong><p>{stateText[selected.state]}</p>
      </div>
      <dl className="ws-evidence">
        <div><dt>Next start</dt><dd>{utc(selected.next)}</dd></div>
        <div><dt>{selected.state === 'queued' ? 'Previous slot' : 'Last slot'}</dt><dd>{utc(selected.slot)}</dd></div>
        <div><dt>Studio schedule ID</dt><dd><code>{selected.id}</code></dd></div>
        <div><dt>Definition</dt><dd><code>{selected.definition}</code></dd></div>
        {selected.run && <div><dt>NetClaw run ID</dt><dd><code>{selected.run}</code></dd></div>}
      </dl>
      {selected.run && <>
        <button onClick={openReport}>Open verified report</button>
        <details><summary>Find this run in private webchat</summary>
          <code>/studio-report {selected.name} {selected.run}</code></details>
      </>}
      {canReview && <div className="ws-line we-footer">
        <p>To change timing or engine, verify removal first. Then schedule the saved version again.</p>
        <button className="we-remove" onClick={prepare}>Review removal</button>
      </div>}
    </section>}
  </div>;
}

export default function StudioSchedules({ installationId, saved, onEditor, onExit, recovery, setRecovery, Report, refresh }) {
  const [form, setForm] = useState(saved && {engine:saved.engine,frequency:'daily',daily:'07:00',timeZone:'UTC',once:''});
  const [items, setItems] = useState(null);
  const [selected, select] = useState(null);
  const [report, setReport] = useState(null);
  const [review, setReview] = useState(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const mounted = useRef(true);
  const pending = useRef(false);
  const firstList = useRef(!saved && !recovery);
  const header = useRef(null);
  const result = useRef(null);

  function clear() {
    setReview(null);
    setReport(null);
    setError('');
    setMessage('');
  }
  // Confirmations are never replayed. Preserve only a recovery hint across HUD navigation.
  async function request(body, accept, warning = '') {
    if (pending.current || (warning && recovery)) return;
    pending.current = true;
    if (warning) setRecovery(warning);
    clear();
    setBusy(warning ? 'Confirming schedule change…' : 'Checking Studio records…');
    try {
      const data = body.action === 'report' ? await fetchReport(installationId,selected) : await post(installationId,body);
      if (mounted.current) {
        accept(data);
        if (warning) setRecovery('');
      }
    } catch (e) {
      if (!mounted.current) return;
      const known = Object.hasOwn(messages,e?.code);
      if (warning && (!known || e.code === 'unavailable')) {
        setForm(null);
        setItems(null);
        select(null);
      } else {
        if (warning) setRecovery('');
        setError(body.action === 'report' ? (e?.code === 'missingReport' ? messages.missingReport : messages.report)
          : known ? messages[e.code] : messages.unavailable);
        if (body.action === 'schedule' || body.action === 'prepareRemove' || body.action === 'removeSchedule') {
          setItems(null);
          select(null);
        }
      }
    } finally {
      pending.current = false;
      if (mounted.current) setBusy('');
    }
  }
  function list() {
    if (pending.current) return;
    const initial = firstList.current;
    firstList.current = false;
    setItems(null);
    select(null);
    request({action:'schedules'}, data => {
      if (!validSchedules(data.items)) throw Error();
      setItems(data.items);
      // Never transfer the operator's selection to a different schedule after a refresh.
      const match = selected && data.items.find(row => sameSchedule(row,selected));
      if (match) select(match);
      else if (selected) setMessage('The selected schedule changed or is no longer listed. Selection cleared.');
      else if (initial && !recovery) select(data.items[0] || null);
    });
  }
  useEffect(() => {
    mounted.current = true;
    header.current?.focus();
    return () => { mounted.current = false; };
  }, []);
  useEffect(() => {
    // The library button and explicit refresh are the only triggers for a list request.
    if (!form) list();
  }, [refresh]);
  useEffect(() => {
    if (!review) return;
    const timer = setTimeout(() => { setReview(null); setError(messages.expired); },300000);
    return () => clearTimeout(timer);
  }, [review]);
  useEffect(() => { if (report) result.current?.focus(); }, [report]);

  function checkSelected(remove) {
    const { id, definition } = selected;
    request(remove ? {action:'prepareRemove',id,definition} : {action:'schedule',id}, data => {
      if (!sameSchedule(data.item,selected,remove)) throw changed();
      if (remove) {
        if (!digest.test(data.ticket)) throw Error();
        setReview({action:'removeSchedule',item:data.item,ticket:data.ticket});
      } else {
        select(data.item);
        setItems(items?.map(item => item.id === id ? data.item : item) || null);
      }
    });
  }
  function prepare() {
    const { name, version, definition } = saved;
    const body = {action:'prepareSchedule',name,version,definition,engine:form.engine,when:toWhen(form)};
    request(body, data => {
      if (!digest.test(data.ticket) || !sameReview(data,body,saved)) throw changed();
      setReview({...data,action:'createSchedule'});
    });
  }
  function approve() {
    if (!review) return;
    const { action, ticket } = review;
    const removing = action === 'removeSchedule';
    const warning = (removing ? 'Removal unconfirmed for ' + review.item.id + ' · ' + intent(review.item) :
      'Schedule creation unconfirmed for ' + intent(review)) + '. Refresh schedules and check history before another attempt.';
    request({action,ticket}, data => {
      if (removing) {
        if (data.status !== 'removed' || data.id !== review.item.id) throw Error();
        setMessage('Schedule removed · ' + data.id + '. History and GAIT evidence remain available.');
        select(null);
      } else {
        if (!['created','existing'].includes(data.status) || !validSchedule(data.item) ||
            data.item.source !== 'ops' || !samePlan(data.item,review) ||
          (data.status === 'created' && (data.item.state !== 'active' || !data.item.next || data.item.slot || data.item.run))) throw Error();
        setMessage(data.status === 'created' ? 'Schedule created. Check the next UTC start below.' :
          'Schedule already retained. No duplicate was created. Check its current state.');
        select(data.item);
        setForm(null);
      }
      setItems(null);
      header.current?.focus();
    },warning);
  }

  return <div className="workflow-studio we-editor sc-manager">
    <div className="ws-line">
      <span ref={header} tabIndex={-1} className="eyebrow">OpenClaw cron · {form ? 'Schedule workflow' : 'Manage schedules'}</span>
      <div className="we-actions">
        {!form && <button disabled={!!busy} onClick={list}>Refresh schedules</button>}
        {onEditor && !recovery && <button disabled={!!busy} onClick={onEditor}>Back to editor</button>}
        <button disabled={!!busy} onClick={onExit}>Back to library</button>
      </div>
    </div>
    {busy ? <p role="status" className="ws-notice">{busy}</p> : <>
      {message && <p role="status" className="ws-notice">{message}</p>}
      {error && <p role="alert" className="ws-notice">{error}</p>}
      {recovery && <p role="alert" className="ws-notice">{recovery} No automatic retry. Return to the library to dismiss this warning after checking.</p>}
    </>}
    <fieldset disabled={!!busy}>
      {form ? <ScheduleForm {...{ saved,form,review }} change={next => { clear(); setForm(next); }} onPrepare={prepare}/> :
        !review && (items || selected) && <Snapshot {...{items,selected}} canReview={!recovery}
          choose={item => { clear(); select(item); }} refresh={() => checkSelected(false)}
          prepare={() => checkSelected(true)} openReport={() => request({action:'report'},setReport)}/>}
      {review && <Approval {...{review,approve}} cancel={clear}/>}
      {report && <div ref={result} tabIndex={-1} className="we-result"><Report run={report}/></div>}
    </fieldset>
  </div>;
}
