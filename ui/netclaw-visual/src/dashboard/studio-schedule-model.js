import { digest, engines, sameSteps } from './studio-editor-model.js';

const clock = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
const zone = /^(?:UTC|[A-Za-z]+(?:\/[A-Za-z0-9_+-]+){1,3})$/;
const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
const sources = ['ops', 'cml', 'mcp', 'healthy', 'busy', 'down', 'missing', 'gap'];
const states = ['active','pending','removing','unlinked','disabled','unconfirmed','completed','running','queued'];
const fields = ['id','name','version','engine','source','definition','when','state','next','slot','run'];
const stamp = s => typeof s === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s) &&
  Number.isFinite(Date.parse(s)) && new Date(s).toISOString() === s.slice(0,-1) + '.000Z';
const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);

export function validWhen(when) {
  return Array.isArray(when) && when.every(v => typeof v === 'string') && (
    (when.length === 2 && when[0] === 'once' && stamp(when[1])) ||
    (when.length === 3 && when[0] === 'daily' && clock.test(when[1]) &&
      when[2].length <= 64 && zone.test(when[2])));
}

// Treat the datetime-local control as a UTC wall clock. Do not apply the browser offset.
export function toWhen({ frequency, daily, timeZone, once }) {
  if (frequency === 'daily') return ['daily',daily,timeZone];
  return ['once',once.replace(/\.000$/, '') + (once.length === 16 ? ':00' : '') + 'Z'];
}

export function validSchedule(s) {
  return s && typeof s === 'object' && Object.keys(s).length === fields.length &&
    fields.every(k => Object.hasOwn(s,k)) && typeof s.id === 'string' && uuid.test(s.id) &&
    typeof s.name === 'string' && /^[a-z][a-z0-9-]{0,47}$/.test(s.name) &&
    Number.isSafeInteger(s.version) && s.version > 0 && s.version < 100000000 &&
    engines.includes(s.engine) && sources.includes(s.source) && typeof s.definition === 'string' &&
    digest.test(s.definition) && validWhen(s.when) && states.includes(s.state) &&
    [s.next,s.slot].every(v => v === null || stamp(v)) &&
    (s.state !== 'completed' || (s.when[0] === 'once' && s.next === null && s.run !== null)) &&
    (s.run === null || (s.slot !== null && typeof s.run === 'string' && uuid.test(s.run)));
}

export function validSchedules(items) {
  return Array.isArray(items) && items.length <= 20 && items.every(validSchedule) &&
    new Set(items.map(s => s.id)).size === items.length;
}

export function samePlan(item, plan) {
  return item.name === plan.name && item.version === plan.version && item.engine === plan.engine &&
    item.definition === plan.definition && equal(item.when,plan.when);
}

export function sameSchedule(item, selected, exact = false) {
  return validSchedule(item) && item.id === selected.id && item.source === selected.source &&
    samePlan(item,selected) && (!exact || fields.every(k => equal(item[k],selected[k])));
}

export function sameReview(data, plan, saved) {
  return samePlan(data,plan) && equal(data.routers,saved.routers) && sameSteps(data.steps,saved.steps);
}
