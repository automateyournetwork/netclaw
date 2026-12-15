// Spec 227: presentation helpers for the Entra single sign-on wizard. The Border validates
// everything again; nothing here decides access.

export const CHECK_LABELS = Object.freeze({
  tenant: 'Tenant', client_id: 'Client ID', credential: 'Credential', provider_config: 'NetClaw provider row',
  discovery: 'Tenant discovery and signing keys', redirect_uri: 'Redirect URI', signout_uri: 'Sign-out return URL',
  logout_url: 'Front-channel logout URL', sign_in_audience: 'Supported account types', claims: 'Group and role claims',
  permissions: 'API permissions', mappings: 'Admission and mappings',
});
export const STATUS_LABELS = Object.freeze({ pass: 'Passed', warn: 'Warning', fail: 'Failed', not_checked: 'Not checked' });
export const RESOURCE_ROLE_CHOICES = Object.freeze(['', 'Viewer', 'Engineer', 'Approver', 'Auditor', 'Administrator']);
export const ADMISSION_MODES = Object.freeze([
  ['tenant', 'Tenant: any user of the tenant'], ['mapped', 'Mapped: only listed groups, or only listed app roles'],
  ['prelinked', 'Prelinked: only identities an administrator linked'],
]);

const MESSAGES = {
  administrator_required: 'Only an identity administrator can change single sign-on.',
  draft_exists: 'A draft already exists. Discard it, or confirm to replace it.',
  draft_revision_changed: 'The draft changed in another window. It has been reloaded.',
  no_draft: 'Start a draft first.',
  draft_incomplete: 'Enter the tenant ID, client ID and a credential first.',
  invalid_provider_id: 'Use a provider ID of lowercase letters, digits, "-" or "_" (up to 32, starting with a letter).',
  invalid_label: 'Use a button label of 1 to 80 characters.',
  invalid_tenant_id: 'The tenant ID is the Directory (tenant) ID GUID.',
  invalid_client_id: 'The client ID is the Application (client) ID GUID.',
  invalid_secret: 'Paste the client secret value (not its ID).',
  client_id_conflict: 'The manifest belongs to a different application than this draft.',
  manifest_too_large: 'The manifest is larger than 64 KiB.',
  manifest_invalid_json: 'The manifest is not valid JSON (or has duplicate keys).',
  manifest_not_object: 'The manifest must be a JSON object.',
  manifest_format_unknown: 'This is not an Entra application manifest.',
  manifest_format_ambiguous: 'The manifest mixes the legacy and Microsoft Graph formats.',
  manifest_contains_secret: 'The manifest contains a secret value. Remove it and try again. Nothing was stored.',
  manifest_invalid_field: 'A manifest field is not valid.',
  export_invalid: 'This is not a valid NetClaw SSO export.',
  mapping_invalid: 'A mapping is not valid.',
  mixed_admission: 'Mapped admission uses groups or app roles, not both: NetClaw would require both to match.',
  openssl_unavailable: 'openssl is not installed on the Border host. Install it, or use a client secret.',
  certificate_generation_failed: 'The Border could not create the certificate.',
  sso_routes_not_enabled: 'This Border has no sign-in routes yet. Use "Enable sign-in routes" first.',
  validation_required: 'Run Validate for the current draft first.',
  test_required: 'Run a successful test sign-in for the current draft first.',
  test_expired: 'The test sign-in is older than 24 hours. Test again.',
  activation_invalid: 'The new configuration was refused. The active configuration is unchanged.',
  routes_required_for_activation: 'Enable sign-in routes and restart the HUD before activating.',
  no_history: 'There is no earlier configuration to restore.',
  active_provider_not_found: 'That provider is not active on this Border.',
  active_row_not_representable: 'This hand-written provider uses options the wizard cannot represent. Keep editing its file.',
  sso_already_enabled: 'Sign-in routes are already enabled.',
  sso_file_exists: 'The SSO file exists already. Run the printed step and restart the HUD.',
  cluster_requires_operator: 'An HA group must add its first provider on each Border with scripts/enterprise-setup.py.',
};

export function wizardMessage(error) {
  const d = error?.details ?? {};
  const base = MESSAGES[d.code ?? error?.code] ?? error?.message ?? 'The request failed.';
  const where = d.path ? ' (' + d.path + ')' : d.field ? ' (' + d.field + (Number.isInteger(d.index) ? ' in row ' + (d.index + 1) : '') + ')' : '';
  return base + where + (d.reason ? ' [' + d.reason + ']' : '');
}

export const blankMapping = () => ({ kind: 'group', id: '', label: '', admit: false, resourceRole: '' });

/** Rows from the editor to the request shape. */
export function cleanMappings(rows) {
  return rows.filter(r => r.id.trim()).map(r => ({ kind: r.kind, id: r.id.trim(), label: r.label.trim(), admit: Boolean(r.admit),
    resourceRole: r.resourceRole ? r.resourceRole : null }));
}
export const editorRows = mappings => (mappings ?? []).map(m => ({ ...m, resourceRole: m.resourceRole ?? '' }));

/** DER bytes of a PEM certificate, for a .cer download. */
export function certificateDer(pem) {
  const body = String(pem).replace(/-----(BEGIN|END) CERTIFICATE-----/g, '').replace(/\s+/g, '');
  if (!/^[A-Za-z0-9+/]+=*$/.test(body)) throw Error('Invalid certificate.');
  const text = atob(body), bytes = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);
  return bytes;
}

export const pretty = value => JSON.stringify(value, null, 2);

/** The next step the administrator should take, for the progress line. */
export function nextStep(state) {
  const d = state?.draft;
  if (!d) return 'Start a draft, load the active configuration, or import an export.';
  if (!d.clientId) return 'Import the Entra manifest, or enter the client ID.';
  if (!d.tenantId) return 'Enter the tenant ID.';
  if (!d.credential?.ready) return 'Generate a certificate or enter a client secret.';
  if (!d.validationCurrent) return 'Validate the draft.';
  if (!d.validation?.ok) return 'Fix the failed checks, then validate again.';
  if (!state.routes) return 'Enable sign-in routes to run a test sign-in.';
  if (!d.testCurrent) return 'Run a test sign-in.';
  return 'Ready to activate.';
}
