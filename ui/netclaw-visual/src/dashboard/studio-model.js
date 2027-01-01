// The server authorizes the operator and verifies GAIT. Never join two different snapshots in the UI.
export const WINDOWS = [2, 10, 20, 40];
export const ENGINE = { native: 'Native', swamp: 'Swamp' };
export const TRIGGER = { direct: 'Direct', scheduled: 'Scheduled', assisted: 'Model-assisted', unknown: 'Unknown trigger' };
export const COUNTERS = { calls: 'Model calls', cached: 'Cached input', uncached: 'Uncached input',
  output: 'Output', reasoning: 'Reasoning in output', total: 'Total tokens' };
export const METRICS = { workflow_ms: 'Workflow (ms)', turn_ms: 'Model turn (ms)', gateway_ms: 'Gateway (ms)', ...COUNTERS };
export const AUDIT = { model_reply_exact: 'Exact reply', ids_exact: 'All identifiers', values_exact: 'Values and steps' };
const sources = ['ops', 'cml', 'mcp', 'healthy', 'busy', 'down', 'missing', 'gap'];
const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
const digest = /^[a-f0-9]{64}$/;
const count = n => Number.isSafeInteger(n) && n >= 0;
const same = (a, b) => a.name === b.name && a.version === b.version && a.definition === b.definition;
export const versionKey = flow => flow.name + ' v' + flow.version;
export function sameGraph(a, b) {
  return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((s,i) =>
    s?.id === b[i]?.id && s?.op === b[i]?.op && Array.isArray(s?.after) &&
    JSON.stringify(s.after) === JSON.stringify(b[i].after));
}
export const noTurn = run => ['direct', 'scheduled'].includes(run.trigger);

export function studioVisible(runtime) {
  const caps = runtime?.capabilities;
  return runtime?.kind === 'openclaw' && caps?.studio === true && !!runtime.installationId &&
    !caps.protectedProfile && !caps.protectedProduction && !caps.unauthenticatedDeployment &&
    !caps.remoteHud && !runtime.remoteHudBackend && !['named-local', 'open-lab'].includes(runtime.access?.mode);
}

export function validLibrary(index) {
  const items = index?.workflows;
  return Array.isArray(items) && items.every(w => w && /^[a-z][a-z0-9-]{0,47}$/.test(w.name) &&
    count(w.version) && w.version > 0 && w.version < 100000000 && digest.test(w.definition) &&
    Array.isArray(w.steps) && w.steps.length > 0 && w.steps.length <= 16 &&
    w.steps.every(s => s && typeof s.id === 'string' && typeof s.op === 'string' &&
      Array.isArray(s.after) && s.after.every(id => typeof id === 'string'))) &&
    new Set(items.map(versionKey)).size === items.length;
}

function validRun(r, flow) {
  if (!r || !same(r, flow) || r.schema !== 'netclaw.report.v1' || !uuid.test(r.run) ||
      !Object.hasOwn(ENGINE, r.engine) || !Object.hasOwn(TRIGGER, r.trigger) || !sources.includes(r.scenario) ||
      !Number.isFinite(Date.parse(r.at)) || !Number.isFinite(r.elapsed_ms) ||
      !['HEALTHY','WARNING','CRITICAL','INCOMPLETE'].includes(r.status) ||
      !digest.test(r.result_digest) || !/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(r.gait_commit) ||
      !Array.isArray(r.steps) || !Array.isArray(r.providers) || !r.chat || !r.usage ||
      ![r.alerts, r.gaps, r.advice, r.notes].every(Array.isArray)) return false;
  if (r.trigger === 'scheduled' ? !uuid.test(r.schedule?.id) || !Number.isFinite(Date.parse(r.schedule.slot)) : r.schedule != null) return false;
  const u = r.usage;
  if (noTurn(r) && [...Object.keys(AUDIT), 'gateway_ms'].some(k => r.chat[k] !== null)) return false;
  if (u.total === null) return u.turnMs === null && Object.keys(COUNTERS).every(k => u[k] === null);
  return !noTurn(r) && Object.keys(COUNTERS).every(k => count(u[k])) && u.calls > 0 &&
    u.cached + u.uncached + u.output === u.total && u.reasoning <= u.output;
}

function validComparison(c, rows) {
  const inRange = n => count(n) && n <= c.pairs;
  if (!inRange(c.first?.native) || !inRange(c.first.swamp) || c.first.native + c.first.swamp !== c.pairs ||
      !inRange(c.status_matches) || !inRange(c.result_matches) || !Array.isArray(c.different_results) ||
      c.different_results.length !== c.pairs - c.result_matches ||
      !c.different_results.every(n => inRange(n) && n > 0)) return false;
  const maxModelPairs = noTurn(rows[0]) ? 0 : c.pairs;
  for (const key of Object.keys(METRICS)) {
    const metric = c.metrics?.[key];
    if (!inRange(metric?.pairs) || (key === 'workflow_ms' ? metric.pairs !== c.pairs : metric.pairs > maxModelPairs)) return false;
    if (metric.pairs ? !Number.isFinite(metric.mean_delta) : metric.mean_delta !== null) return false;
    for (const engine of ['native','swamp']) {
      if (!['total','median','mean'].every(stat => {
        const v = metric[engine]?.[stat];
        return metric.pairs ? Number.isFinite(v) && v >= 0 : v === null;
      })) return false;
    }
  }
  return Object.keys(AUDIT).every(key => {
    const score = c.chat_accuracy?.[key];
    return inRange(score?.pairs) && score.pairs <= maxModelPairs &&
      ['native','swamp','both'].every(k => score.pairs ? count(score[k]) && score[k] <= score.pairs : score[k] === null);
  });
}

export function validSnapshot(data, flow, limit) {
  if (!data || !same(data, flow) || !Array.isArray(data.runs) || data.runs.length > limit ||
      !data.runs.every(r => validRun(r, flow)) || new Set(data.runs.map(r => r.run)).size !== data.runs.length ||
      !data.comparisons || Array.isArray(data.comparisons) || typeof data.comparisons !== 'object') return false;
  return Object.entries(data.comparisons).every(([key, c]) => {
    const n = Number(key) * 2;
    const rows = data.runs.slice(0, n);
    return c?.schema === 'netclaw.comparison.v1' && same(c, flow) && WINDOWS.includes(n) &&
      count(c.pairs) && String(c.pairs) === key && rows.length === n && validComparison(c, rows) &&
      rows.every((r, i) => r.scenario === c.scenario && r.trigger === rows[0].trigger &&
        (i % 2 === 0 || rows[i - 1].engine !== r.engine));
  });
}

// Counts are over individual runs. Comparisons come only from the server's paired selection.
export function summarize(runs, engine) {
  const rows = runs.filter(r => r.engine === engine);
  const measured = rows.filter(r => r.usage.total !== null);
  const direct = rows.filter(r => r.trigger === 'direct').length;
  const scheduled = rows.filter(r => r.trigger === 'scheduled').length;
  const totals = Object.fromEntries(Object.keys(COUNTERS).map(k =>
    [k, measured.length ? measured.reduce((total, r) => total + r.usage[k], 0) : null]));
  return { count: rows.length, measured: measured.length, direct, scheduled,
    unknown: rows.length - measured.length - direct - scheduled, totals };
}
