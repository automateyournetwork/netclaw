// Spec 250: contract v3 analyses for named users (issue #472 AC1, AC10, AC11, AC15).
// The owner grants tools, resources and a budget to a named user; that user runs analyses inside the
// grant. Every step is authorized by the Border; this screen holds identifiers only, never authority.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { analysisReferences } from '../shared/protected-operations-client.js';
import { withMemory, withDelegation, subagentReference } from './analyses-memory.js';

const terminal = new Set(['completed', 'refused', 'failed']);
const json = value => JSON.stringify(value, null, 2);
const personalOf = tools => tools.filter(t => t.startsWith('memory_'));
const ANALYSIS_DEFAULTS = { inference_timeout_ms: 90000, tool_timeout_ms: 30000, max_tool_calls: 6, max_output_bytes: 262144,
  max_input_tokens: 150000, max_output_tokens: 10000, max_wall_seconds: 600 };
const GRANT_DEFAULTS = { max_model_calls: 20, max_input_tokens: 400000, max_output_tokens: 40000, max_tool_calls: 16,
  max_wall_seconds: 900, max_output_bytes: 1048576, max_devices: 4 };

export function analysisLimits(grant, toolCalls, wallSeconds) {
  // Model calls are tied to tool calls (one more, for the answer); everything is capped by the grant.
  const g = grant.limits, tools = Math.max(1, Math.min(toolCalls, g.max_tool_calls, 64, g.max_model_calls - 1));
  return { ...ANALYSIS_DEFAULTS, max_tool_calls: tools, max_inference_calls: tools + 1,
    max_input_tokens: Math.min(ANALYSIS_DEFAULTS.max_input_tokens, g.max_input_tokens),
    max_output_tokens: Math.min(ANALYSIS_DEFAULTS.max_output_tokens, g.max_output_tokens),
    max_output_bytes: Math.min(ANALYSIS_DEFAULTS.max_output_bytes, g.max_output_bytes),
    max_wall_seconds: Math.max(90, Math.min(wallSeconds, g.max_wall_seconds, 3600)),
    max_devices: Math.min(grant.resources.length, g.max_devices) };
}

function Grants({ api, principal, grants, refresh, setError }) {
  const owner = principal.roles[0] === 'owner';
  const [accounts, setAccounts] = useState([]), [form, setForm] = useState({ grantee: '', member: '', binding: 0, hours: 8, memory: 'none', subagents: false });
  const [catalog, setCatalog] = useState(null), [busy, setBusy] = useState(false);
  useEffect(() => { if (owner) api.accounts().then(value => setAccounts((value.accounts || []).filter(a => !a.admin && !a.disabled))).catch(e => setError(e.message)); }, [api, owner]);
  const load = () => api.analysisCatalog(form.member).then(setCatalog).catch(e => { setCatalog(null); setError(e.message); });
  const issue = async () => {
    const binding = catalog?.bindings?.[form.binding]; if (!binding || !form.grantee || busy) return;
    setBusy(true); setError('');
    try {
      await api.analysisGrant({ grantee_subject: form.grantee, member_id: form.member, ...withDelegation(withMemory(binding.tools, binding.resources, form.memory), form.subagents),
        limits: GRANT_DEFAULTS, ttl_ms: Math.round(Number(form.hours) * 3600000) });
      await refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const amend = async grant => {
    // The selected member tools and memory permission replace this grant's scope; running analyses stop.
    const binding = catalog?.bindings?.[form.binding]; if (!binding || busy) return;
    setBusy(true); setError('');
    try { await api.analysisAmendGrant(grant.grant_id, { member_id: form.member, ...withDelegation(withMemory(binding.tools, binding.resources, form.memory), form.subagents), limits: grant.limits }); await refresh(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const revoke = async id => { setBusy(true); try { await api.analysisRevokeGrant(id); await refresh(); } catch (e) { setError(e.message); } finally { setBusy(false); } };
  return <section className="panel"><h2>{owner ? 'Analysis grants' : 'My analysis grants'}</h2>
    <p>{owner ? 'A grant lets one named user run read-only analyses on one member, within its tools, resources and budget. Revoking it stops their running analyses at the next step.' : 'The owner decides what you may run. Each step of your analyses is checked against these grants.'}</p>
    {!grants.length ? <p>No grants.</p> : <table className="protected-table"><thead><tr><th>Grant</th><th>User</th><th>Member</th><th>Tools</th><th>Resources</th><th>Tool calls</th><th>State</th>{owner && <th/>}</tr></thead><tbody>
      {grants.map(g => <tr key={g.grant_id}><td title={g.grant_id}>{g.grant_id.slice(0, 8)}</td><td>{accounts.find(a => a.subject === g.grantee_subject)?.display_name || (g.grantee_subject === principal.subject ? 'You' : g.grantee_subject.slice(0, 8))}</td>
        <td>{g.member_id}</td><td>{g.tools.join(', ')}</td><td>{g.resources.join(', ')}</td><td>{g.limits.max_tool_calls}</td><td>{g.state}</td>
        {owner && <td>{g.state === 'active' && <><button disabled={busy} onClick={() => revoke(g.grant_id)}>Revoke</button> <button disabled={busy || !catalog} title="Replace this grant's scope with the selection below. Analyses running under it stop and must be approved again." onClick={() => amend(g)}>Apply selection</button></>}</td>}</tr>)}
    </tbody></table>}
    {owner && <><h3>Issue a grant</h3><div className="protected-selectors">
      <label>User<select value={form.grantee} onChange={e => setForm({ ...form, grantee: e.target.value })}><option value="">Choose a named user</option>{accounts.map(a => <option key={a.subject} value={a.subject}>{a.display_name} ({a.name})</option>)}</select></label>
      <label>Member<input value={form.member} onChange={e => { setForm({ ...form, member: e.target.value, binding: 0 }); setCatalog(null); }} placeholder="risk/member"/></label>
      <button disabled={!form.member} onClick={load}>Read member tools</button>
      {catalog && <label>Tools<select value={form.binding} onChange={e => setForm({ ...form, binding: Number(e.target.value) })}>{catalog.bindings.map((b, i) => <option key={i} value={i}>{b.tools.join(', ')} · {b.resources.join(', ')}{b.skills?.length ? ` · skills: ${b.skills.join(', ')}` : ''}</option>)}</select></label>}
      <label>Private memory<select value={form.memory} onChange={e => setForm({ ...form, memory: e.target.value })}><option value="none">None</option><option value="read">Read</option><option value="write">Read and write</option></select></label>
      <label title="A sub-agent runs as the same user, under the same grant and budget, on a subset of the analysis's resources."><input type="checkbox" checked={form.subagents} onChange={e => setForm({ ...form, subagents: e.target.checked })}/> Sub-agents</label>
      <label>Valid for (hours)<input type="number" min="1" max="720" value={form.hours} onChange={e => setForm({ ...form, hours: e.target.value })}/></label>
      <button className="primary" disabled={busy || !catalog || !form.grantee} onClick={issue}>Issue grant</button>
    </div></>}
  </section>;
}

function Analysis({ api, reference, onUpdate, onOpen }) {
  const [operation, setOperation] = useState(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const sent = useRef(false);
  const act = useCallback(async action => {
    if (busy) return; setBusy(true); setError('');
    try { const value = await action(); setOperation(value); onUpdate({ ...reference, operation_id: value.operation_id }); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }, [busy, reference, onUpdate]);
  useEffect(() => { act(() => api.status(reference.operation_id ? { operation_id: reference.operation_id } : { client_nonce: reference.client_nonce })); }, [reference.client_nonce]);
  useEffect(() => {
    if (!operation || terminal.has(operation.state) || operation.state === 'review_pending') return;
    const timer = setTimeout(() => act(() => api.reconcile(operation.operation_id)), 4000);
    return () => clearTimeout(timer);
  }, [operation]);
  const decide = decision => { if (sent.current) return; sent.current = true;
    act(() => api.analysisDecision(operation.operation_id, { revision: operation.revision, review_digest: operation.review_digest, decision })); };
  const review = operation?.review, evidence = operation?.result?.evidence;
  return <article className="panel analysis">
    <h3>{reference.label} — {operation?.state || 'checking'}</h3>
    {error && <p role="alert">{error}</p>}
    {review && <details open={operation.state === 'review_pending'}><summary>Review (digest {operation.review_digest.slice(0, 12)}…)</summary>
      <dl className="facts"><div><dt>Task</dt><dd>{review.analysis.task}</dd></div><div><dt>Tools</dt><dd>{review.analysis.tools.join(', ')}</dd></div>
        <div><dt>Resources</dt><dd>{review.analysis.resources.join(', ')}</dd></div><div><dt>Model</dt><dd>{review.model_profile.provider} / {review.model_profile.model}</dd></div>
        <div><dt>Up to</dt><dd>{review.limits.max_tool_calls} tool calls, {review.limits.max_inference_calls} model calls, {review.limits.max_wall_seconds} s</dd></div></dl>
      <pre aria-label="Immutable analysis review">{json(review)}</pre></details>}
    {operation?.state === 'review_pending' && <div className="protected-actions">
      <button className="primary" disabled={busy || sent.current} onClick={() => decide('approve')}>Run once</button>
      <button disabled={busy || sent.current} onClick={() => decide('deny')}>Discard</button></div>}
    {operation && !terminal.has(operation.state) && operation.state !== 'review_pending' && <div className="protected-actions">
      <button disabled={busy} onClick={() => act(() => api.reconcile(operation.operation_id))}>Check now</button>
      {operation.allowed_actions?.includes('revoke') && <button disabled={busy} onClick={() => act(() => api.revoke(operation.operation_id))}>Stop</button>}</div>}
    {operation?.parent_operation_id && <p>Sub-agent of analysis <button className="link" onClick={() => onOpen(operation.parent_operation_id)}>{operation.parent_operation_id.slice(0, 8)}</button>, same user, grant and budget.</p>}
    {operation?.subagents?.length > 0 && <p>Sub-agents: {operation.subagents.map(id => <button key={id} className="link" onClick={() => onOpen(id)}>{id.slice(0, 8)}</button>)}. Stopping this analysis stops them.</p>}
    {operation?.result?.withheld && <p role="status">This result arrived after its access ended ({operation.result.withheld}). Its data is withheld; the signed receipt is kept for audit.</p>}
    {evidence && <>
      <p>{evidence.outcome === 'succeeded' ? 'Completed.' : `Ended: ${evidence.error_code}.`} Signature verified: {operation.result.verified ? 'yes' : 'not confirmed'}.</p>
      <table className="protected-table"><thead><tr><th>Step</th><th>Tool</th><th>Resource</th><th>Outcome</th></tr></thead><tbody>
        {evidence.steps.map(s => <tr key={s.ordinal}><td>{s.ordinal}</td><td>{s.tool}</td><td>{s.resource}</td><td>{s.outcome}</td></tr>)}</tbody></table>
      {evidence.output?.model_answer && <><h4>Model answer</h4><p className="analysis-note">The steps above are the evidence; the answer is the model's summary of them.</p><pre>{evidence.output.model_answer}</pre></>}
    </>}
  </article>;
}

export default function AnalysesView({ api, principal, audience }) {
  const references = useMemo(() => analysisReferences(audience, principal.subject), [audience, principal.subject]);
  const [grants, setGrants] = useState([]), [rows, setRows] = useState(() => { try { return references.list(); } catch { return []; } });
  const [error, setError] = useState(''), [catalog, setCatalog] = useState(null), [busy, setBusy] = useState(false);
  const [preparing, setPreparing] = useState(null);
  const [draft, setDraft] = useState({ grant: '', profile: 0, task: '', tools: 6, wall: 600 });
  const refresh = useCallback(() => api.analysisGrants().then(value => setGrants(value.grants)).catch(e => setError(e.message)), [api]);
  useEffect(() => { refresh(); }, [refresh]);
  const mine = grants.filter(g => g.grantee_subject === principal.subject && g.state === 'active');
  const grant = mine.find(g => g.grant_id === draft.grant);
  useEffect(() => { setCatalog(null); if (grant) api.analysisCatalog(grant.member_id).then(setCatalog).catch(e => setError(e.message)); }, [draft.grant]);
  const update = useCallback(row => { references.upsert(row); setRows(references.list()); }, [references]);
  const binding = catalog?.bindings?.find(b => grant && b.tools.every(t => grant.tools.includes(t)));
  const memory = grant ? (personalOf(grant.tools).includes('memory_put') ? 'write' : personalOf(grant.tools).length ? 'read' : 'none') : 'none';
  const prepare = async () => {
    const profile = catalog?.model_profiles?.[draft.profile];
    if (!grant || !profile || !binding || !draft.task.trim() || busy) return;
    const client_nonce = crypto.randomUUID(), label = draft.task.trim().slice(0, 80);
    // The identifier is kept before any request, so an unconfirmed reply can be checked, never resent.
    // Keep the recovery reference, but mount the status reader only after the request
    // settles. While the Border fetches the member catalog there is no row to read yet.
    setPreparing(client_nonce); setBusy(true); setError('');
    try {
      update({ client_nonce, label });
      const value = await api.analysisPrepare({ client_nonce, grant_id: grant.grant_id, member_id: grant.member_id, model_profile_id: profile.profile_id,
        task: draft.task.trim(), ...withDelegation(withMemory(binding.tools, binding.resources.filter(r => grant.resources.includes(r)), memory), grant.tools.includes('delegate_task')),
        limits: analysisLimits(grant, Number(draft.tools), Number(draft.wall)) });
      update({ client_nonce, label, operation_id: value.operation_id }); setDraft({ ...draft, task: '' });
    } catch (e) { if (e.prepareNotSubmitted) references.remove(client_nonce); setRows(references.list()); setError(e.message); }
    finally { setPreparing(null); setBusy(false); }
  };
  return <>
    {error && <p role="alert">{error}</p>}
    <Grants api={api} principal={principal} grants={grants} refresh={refresh} setError={setError}/>
    {mine.length > 0 && <section className="panel"><h2>New analysis</h2>
      <p>Describe what you need. The agent chooses its read-only calls within your grant; nothing runs until you confirm the review.</p>
      <div className="protected-selectors">
        <label>Grant<select value={draft.grant} onChange={e => setDraft({ ...draft, grant: e.target.value, profile: 0 })}><option value="">Choose a grant</option>{mine.map(g => <option key={g.grant_id} value={g.grant_id}>{g.member_id} · {g.tools.join(', ')}</option>)}</select></label>
        {catalog && <label>Model<select value={draft.profile} onChange={e => setDraft({ ...draft, profile: Number(e.target.value) })}>{catalog.model_profiles.map((m, i) => <option key={m.profile_id} value={i}>{m.provider} / {m.model}</option>)}</select></label>}
        <label>Task<textarea rows="3" maxLength="2000" value={draft.task} onChange={e => setDraft({ ...draft, task: e.target.value })}/></label>
        <label>Tool calls (at most)<input type="number" min="1" max="64" value={draft.tools} onChange={e => setDraft({ ...draft, tools: e.target.value })}/></label>
        <label>Time limit (seconds)<input type="number" min="90" max="3600" value={draft.wall} onChange={e => setDraft({ ...draft, wall: e.target.value })}/></label>
        <button className="primary" disabled={busy || !catalog || !binding || !draft.task.trim()} onClick={prepare}>Prepare review</button>
      </div></section>}
    {rows.length > 0 && <section className="panel"><h2>My analyses</h2>
      {preparing && <p role="status">Preparing your review…</p>}
      {rows.filter(row => row.client_nonce !== preparing).map(row => <Analysis key={row.client_nonce} api={api} reference={row} onUpdate={update} onOpen={id => update(subagentReference(id))}/>)}</section>}
  </>;
}
