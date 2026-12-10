// Spec 209 FR-016, FR-017, A-15: the HUD reads the same retention policy as the Border
// (`mcp-servers/protocol-mcp/bgp/federation/retention.py`), from
// `<home>/netclaw-federation/retention.json`, with the same rules:
//   missing file  -> every store 90 days, audit exported to <home>/netclaw-federation/audit-archive;
//   invalid file  -> nothing is purged and `retention_config_invalid` is raised; sign-in is unaffected;
//   export "none" -> valid; audit is never pruned locally, the other stores still are.
// `memoryRetentionDays` in the HUD profile is a deprecated alias. When it and the file disagree the
// shorter value wins (shortening only removes data, D-5) and `retention_conflict` is raised.
import fs from 'node:fs';
import path from 'node:path';
import { strictJson } from './protected-client.js';

export const STORES = Object.freeze(['conversations', 'memory', 'audit', 'knowledge']);
export const DEFAULT_DAYS = 90;
export const PURGE_INTERVAL_MS = 15 * 60_000;
const MIN = 1, MAX = 3650, AUDIT_MIN = 7, MAX_FILE = 4096;

function invalid(reason) { const e = Error('retention_config_invalid'); e.reason = reason; return e; }

function readPrivate(file) {
  let fd;
  try { fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW); }
  catch (e) { if (e.code === 'ENOENT') return null; throw invalid('not a regular file'); }
  try {
    const info = fs.fstatSync(fd);
    if (!info.isFile() || info.uid !== process.getuid() || (info.mode & 0o077) || info.nlink !== 1 || info.size > MAX_FILE)
      throw invalid('owner-private regular file (0600) required');
    const buffer = Buffer.alloc(MAX_FILE + 1);
    const length = fs.readSync(fd, buffer, 0, buffer.length, 0);
    return buffer.subarray(0, length).toString('utf8');
  } finally { fs.closeSync(fd); }
}

function days(value, store) {
  if (!Number.isInteger(value) || value < MIN || value > MAX) throw invalid(`days.${store} must be an integer from ${MIN} to ${MAX}`);
  if (store === 'audit' && value < AUDIT_MIN) throw invalid(`days.audit must be at least ${AUDIT_MIN}`);
  return value;
}

function exactKeys(value, keys) {
  return value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value, k));
}

export function checkExportDirectory(directory) {
  if (typeof directory !== 'string' || !path.isAbsolute(directory)) throw invalid('audit.directory must be absolute');
  let info;
  try { info = fs.lstatSync(directory); }
  catch (e) {
    if (e.code !== 'ENOENT') throw invalid('audit.directory unreadable');
    try { if (!fs.statSync(path.dirname(directory)).isDirectory()) throw Error(); }
    catch { throw invalid('audit.directory parent does not exist'); }
    return directory;
  }
  if (!info.isDirectory() || info.uid !== process.getuid() || (info.mode & 0o077))
    throw invalid('audit.directory must be a private 0700 directory owned by the service user');
  return directory;
}

export function parseRetention(raw, state) {
  let value;
  try { value = strictJson(raw); } catch { throw invalid('not JSON or duplicate key'); }
  if (!exactKeys(value, ['schemaVersion', 'days', 'audit']) || value.schemaVersion !== 1)
    throw invalid('schemaVersion 1 with exactly days and audit required');
  if (!exactKeys(value.days, STORES)) throw invalid('days must name exactly ' + STORES.join(', '));
  const parsed = Object.fromEntries(STORES.map(s => [s, days(value.days[s], s)]));
  const audit = value.audit;
  if (!audit || typeof audit !== 'object' || !['directory', 'none'].includes(audit.export)) throw invalid('audit.export must be "directory" or "none"');
  if (audit.export === 'none') {
    if (!exactKeys(audit, ['export'])) throw invalid('audit.export "none" takes no directory');
    return { days: parsed, export: 'none', directory: null, source: 'file' };
  }
  if (Object.keys(audit).some(k => !['export', 'directory'].includes(k))) throw invalid('unknown audit field');
  const directory = 'directory' in audit ? audit.directory : path.join(state, 'audit-archive');
  return { days: parsed, export: 'directory', directory: checkExportDirectory(directory), source: 'file' };
}

/** The effective policy and alarms. `alias` is the deprecated `memoryRetentionDays`. */
export function readRetention(home, { alias } = {}) {
  const state = path.join(home, 'netclaw-federation');
  const alarms = [];
  let policy;
  try {
    const raw = readPrivate(path.join(state, 'retention.json'));
    policy = raw === null
      ? { days: Object.fromEntries(STORES.map(s => [s, DEFAULT_DAYS])), export: 'directory', directory: path.join(state, 'audit-archive'), source: 'default' }
      : parseRetention(raw, state);
  } catch (e) {
    if (e.message !== 'retention_config_invalid') throw e;
    // Nothing is purged. New memories still need an expiry: the alias, else the default.
    return { policy: null, captureDays: { memory: alias ?? DEFAULT_DAYS }, purge: false, alarms: ['retention_config_invalid'], reason: e.reason };
  }
  if (alias !== undefined) {
    if (policy.source === 'default') policy = { ...policy, days: { ...policy.days, memory: alias }, source: 'alias' };
    else if (alias !== policy.days.memory) {
      alarms.push('retention_conflict');
      policy = { ...policy, days: { ...policy.days, memory: Math.min(alias, policy.days.memory) } };
    }
  }
  if (policy.export === 'none') alarms.push('audit_export_disabled');
  return { policy, captureDays: { memory: policy.days.memory }, purge: true, alarms };
}

/**
 * Spec 209 T041: the Border's verified GAIT export watermark
 * (`netclaw-federation/audit-export-state.json`). Null when absent or not verified: then no
 * workspace audit row is pruned.
 */
export function readExportWatermark(home) {
  let raw;
  try { raw = readPrivate(path.join(home, 'netclaw-federation', 'audit-export-state.json')); }
  catch { return null; }
  if (raw === null) return null;
  let value;
  try { value = strictJson(raw); } catch { return null; }
  const keys = value && typeof value === 'object' && !Array.isArray(value) ? Object.keys(value) : [];
  if (!keys.every(k => ['schemaVersion', 'exported_through_ms', 'segment', 'verified'].includes(k)) ||
      value.schemaVersion !== 1 || value.verified !== true || !Number.isSafeInteger(value.exported_through_ms) ||
      value.exported_through_ms < 0) return null;
  return value.exported_through_ms;
}

/** Rows older than the cutoff are expired. Audit has no cutoff when export is off. */
export function retentionCutoffs(policy, now = Date.now()) {
  return Object.fromEntries(STORES.map(s => [s, s === 'audit' && policy.export === 'none' ? null : now - policy.days[s] * 86_400_000]));
}

/**
 * One timer for every HUD-side purge (memories now; conversation trees and workspace audit in T041).
 * Single-flight: a slow purge is never overlapped. Returns {start, stop, tick}.
 */
export function purgeRetention(run, { interval = PURGE_INTERVAL_MS, enabled = true } = {}) {
  let timer, active = false;
  async function tick() {
    if (!enabled || active) return false;
    active = true;
    try { await run(); return true; }
    catch { return false; /* readers also check each row's expiry */ }
    finally { active = false; }
  }
  return {
    tick,
    start() { void tick(); timer = setInterval(tick, interval); timer.unref?.(); },
    stop() { clearInterval(timer); timer = undefined; },
  };
}
