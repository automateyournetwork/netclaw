// Spec 210 T021–T023, T031 (FR-011, FR-012): what the HUD shows about who is signed in, what is
// theirs, and which administrator screens they get. Presentation only: the Border authorizes every
// action again, and a control hidden here is one the Border would refuse anyway.

/** The account role on this Border. */
export function accountRole(principal) {
  return principal?.roles?.includes('owner') ? 'Identity administrator' : 'Operator';
}

// R17 resource roles, inferred from the navigation actions the Border reports for this session.
const RESOURCE_ROLES = [
  ['Administrator', actions => actions.has('policy_replace')],
  ['Approver', actions => actions.has('decide')],
  ['Engineer', actions => actions.has('execute') || actions.has('prepare')],
  ['Auditor', actions => actions.has('audit')],
  ['Viewer', actions => actions.has('diagnose') || actions.has('knowledge_search')],
];

/** Resource roles in a fixed order, from the session's `capabilities` actions. */
export function resourceRoles(actions) {
  const set = new Set(Array.isArray(actions) ? actions : []);
  return RESOURCE_ROLES.filter(([, test]) => test(set)).map(([name]) => name);
}

/** How the session was established: the configured provider label, else a local account. */
export function signInMethod(session, providers = []) {
  const provider = providers.find(p => p.id === session?.sso_provider);
  return provider ? 'via ' + provider.label : session?.sso_provider ? 'via single sign-on' : 'local account';
}

/** One line for the identity bar: "Name · role · resource roles · method". */
export function identityLine(session, { providers = [], actions = null } = {}) {
  const principal = session?.principal;
  if (!principal) return '';
  const parts = [principal.display_name, accountRole(principal)];
  if (actions !== null) {
    const roles = resourceRoles(actions);
    parts.push(roles.length ? 'Resource roles: ' + roles.join(', ') : 'No resource role');
  }
  parts.push(signInMethod(session, providers));
  return parts.join(' · ');
}

// Where an item lives decides who can see it. Workspace items and personal memory are scoped to the
// signed-in account by the server; team knowledge is shared under its reviewed scope.
const SCOPES = {
  workspace: { label: 'Personal', title: 'Only you can see this item.' },
  memory: { label: 'Personal', title: 'Only you can see this memory.' },
  knowledge: { label: 'Shared', title: 'Visible to everyone within this entry’s scope after review.' },
  suggestion: { label: 'Shared', title: 'Shared with reviewers until it is approved or rejected.' },
};

export function scopeBadge(source) {
  const value = SCOPES[source];
  if (!value) throw Error('Unknown item scope.');
  return { ...value, className: 'scope-badge scope-' + value.label.toLowerCase() };
}

/** Administrator screens for this session. Non-administrators get none. */
export function adminScreens(principal, identityAdministration) {
  if (!identityAdministration || !principal?.roles?.includes('owner')) return [];
  return ['Audit', 'Retention', 'Recovery', 'Single sign-on'];
}

const RETENTION_STORES = ['conversations', 'memory', 'audit', 'knowledge'];

/** Validate an edited retention policy exactly like the Border before sending it. */
export function retentionDraft(days, auditExport) {
  const out = {};
  for (const store of RETENTION_STORES) {
    const value = Number(days[store]);
    if (!Number.isInteger(value) || value < 1 || value > 3650) throw Error(`Keep ${store} for 1 to 3650 days.`);
    if (store === 'audit' && value < 7) throw Error('Keep audit for at least 7 days.');
    out[store] = value;
  }
  if (!['directory', 'none'].includes(auditExport)) throw Error('Choose how audit is exported.');
  return { schemaVersion: 1, days: out, audit: { export: auditExport } };
}

export function auditQuery({ actor = '', event = '', outcome = '', hours = '' } = {}, now = Date.now()) {
  const query = { action: 'identity_audit', limit: 50 };
  if (actor.trim()) query.actor = actor.trim();
  if (event.trim()) query.event = event.trim();
  if (['ok', 'refused'].includes(outcome)) query.outcome = outcome;
  const window = Number(hours);
  if (hours !== '' && Number.isFinite(window) && window > 0) query.since = Math.max(0, Math.floor(now - window * 3_600_000));
  return query;
}
