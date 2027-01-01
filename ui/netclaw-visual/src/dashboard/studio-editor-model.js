// Temporary keys keep edges attached while the operator renames a step.
// Only the four contract fields on each step are sent to Studio.
export const REPORT = 'studio.report';
export const STATUS = 'cml-lab-lifecycle.status';
export const SUBNET = 'subnet-calculator.summary';
const FLEET = 'pyats-parallel-ops.bgp';
const IMAGES = 'pyats-upgrade-readiness.images';
const aliases = 'SPINE1,SPINE2,LEAF1,LEAF2,LEAF3,LEAF4';
const label = /^[a-z][a-z0-9-]{0,31}$/;
export const digest = /^[a-f0-9]{64}$/;
export const engines = ['native', 'swamp'];
export const argumentNames = { cidr:'Network prefix (CIDR)', reference:'Snapshot alias', export:'CSV export alias' };

export function reviewedCatalog(rows) {
  if (!Array.isArray(rows) || !rows.length || rows.some(r => !r || typeof r.op !== 'string' ||
      typeof r.output !== 'string' || typeof r.provider !== 'string' || typeof r.local !== 'boolean' ||
      !['none','status'].includes(r.dependency) || !['none','cidr','reference','export'].includes(r.argument) ||
      !['read','compute','private-snapshot'].includes(r.effect))) throw Error('unsupported');
  return new Map(rows.filter(r => r.op !== REPORT).map(r => [r.op, r]));
}

export function starter(kind) {
  const lab = kind === 'lab';
  const nodes = lab ? [
    { key:0, id:'power', op:STATUS, argument:'', parents:[] },
    { key:1, id:'peers', op:FLEET, argument:'', parents:[0] },
    { key:2, id:'images', op:IMAGES, argument:'', parents:[0] },
  ] : kind === 'subnet' ? [{ key:0, id:'network', op:SUBNET, argument:'192.0.2.0/24', parents:[] }] : [];
  return { name:'', base:0, engine:'native', aliases:lab ? aliases : '', nodes, reportId:'report' };
}

export function fromDraft(draft) {
  const ops = draft.steps.slice(0, -1);
  return { name:draft.name, base:draft.base, engine:draft.engine, aliases:draft.routers.join(','),
    reportId:draft.steps.at(-1).id, nodes:ops.map(({id, op, argument, after}, key) => ({
      id, key, op, argument, parents:after.map(ref => ops.findIndex(node => node.id === ref)),
    })) };
}

export function toDraft({ name, base, engine, aliases, nodes, reportId }) {
  const ids = new Map(nodes.map(n => [n.key, n.id]));
  const steps = nodes.map(({id, op, argument, parents}) => ({id, op, argument, after:parents.map(ref => ids.get(ref))}));
  steps.push({id:reportId, op:REPORT, argument:'', after:[...ids.values()]});
  return { name, base, engine, routers:aliases.trim() ? aliases.split(',').map(a => a.trim()) : [], steps };
}

export function addNode(form, rule, catalog) {
  const { nodes, reportId } = form;
  const used = new Set([reportId, ...nodes.map(n => n.id)]);
  const stem = label.test(rule.output) ? rule.output.slice(0, 28) : 'step';
  let id = stem;
  for (let i = 2; used.has(id); i++) id = stem + '-' + i;
  const guard = nodes.find(n => catalog.get(n.op)?.output === 'status');
  const node = { key:1 + Math.max(-1, ...nodes.map(n => n.key)), id, op:rule.op, argument:'',
    parents:rule.dependency === 'status' && guard ? [guard.key] : [] };
  return {...form, nodes:[...nodes, node]};
}

export function moveNode(nodes, i, by) {
  const j = i + by;
  if (!nodes[i] || !nodes[j] || nodes[i].parents.includes(nodes[j].key) || nodes[j].parents.includes(nodes[i].key)) return null;
  const sorted = [...nodes];
  [sorted[i], sorted[j]] = [sorted[j], sorted[i]];
  return sorted;
}

export function draftIssue(draft, catalog) {
  if (draft.steps.some(s => s.op === 'pyats-state-compare.snapshot') &&
      draft.steps.some(s => s.op === 'pyats-state-compare.compare'))
    return 'Capture a snapshot and compare it in separate workflows.';
  if (!/^[a-z][a-z0-9-]{0,47}$/.test(draft.name)) return 'Use a name starting with a lowercase letter, followed by lowercase letters, digits or hyphens. Limit 48 characters.';
  if (draft.steps.length < 2 || draft.steps.length > 16) return 'Add 1–15 operations before the private report.';
  const labels = new Map();
  let lab = false;
  for (const step of draft.steps) {
    if (!label.test(step.id) || labels.has(step.id)) return 'Give every step a unique lowercase ID of 1–32 characters, including the report.';
    if (step === draft.steps.at(-1)) break;
    const rule = catalog.get(step.op);
    if (!rule) return 'An operation is unavailable in this catalog.';
    lab ||= !rule.local;
    if (rule.argument !== 'none' && !step.argument) return 'Enter the required argument for ' + step.id + '.';
    if (['reference','export'].includes(rule.argument) && !label.test(step.argument)) return 'Use a private alias for ' + step.id + '.';
    if (rule.dependency === 'status' && (step.after.length !== 1 || labels.get(step.after[0]) !== 'status'))
      return 'Add a lab status step before ' + step.id + ' and select it as the dependency.';
    if (step.op !== SUBNET && [...labels.values()].includes(rule.output)) return 'Choose only one operation for ' + rule.output + '.';
    labels.set(step.id, rule.output);
  }
  if (lab && (draft.routers.length < 1 || draft.routers.length > 6 || new Set(draft.routers).size !== draft.routers.length ||
      draft.routers.some(alias => !/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}$/.test(alias))))
    return 'Enter one to six distinct approved router aliases, separated by commas.';
  if (!lab && draft.routers.length) return 'Clear the router aliases for a local workflow.';
  return '';
}

export function sameSteps(a, b) {
  return Array.isArray(a) && a.length === b.length && a.every((s,i) =>
    s.id === b[i].id && s.op === b[i].op && s.argument === b[i].argument &&
    JSON.stringify(s.after) === JSON.stringify(b[i].after));
}
export function sameDraft(a, b) {
  return a?.name === b.name && a.base === b.base && a.engine === b.engine &&
    JSON.stringify(a.routers) === JSON.stringify(b.routers) && sameSteps(a.steps, b.steps);
}
