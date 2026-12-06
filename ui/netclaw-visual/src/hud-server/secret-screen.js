/**
 * Spec 209 T043 / FR-021: one secret screen for free text, shared with the Border's
 * `identity_policy.screen_free_text`. Both read `tests/fixtures/secret-screen-209.json`.
 * Returns null when the text is acceptable, else the name of the rule it broke.
 * Never echo the screened text into an error or an audit record.
 */
const RULES = [
  ['token_shape', /[A-Za-z0-9_-]{43,}/],
  ['pem_block', /-----BEGIN /],
  ['bearer_value', /\bBearer\s+\S+/i],
  ['labelled_secret', /\b(password|token|api[ _-]?key|secret)\s*[:=]/i],
];

export function screenFreeText(text, { known = [] } = {}) {
  if (typeof text !== 'string') return 'not_text';
  for (const secret of known) {
    if (typeof secret === 'string' && secret && text.includes(secret)) return 'known_secret';
  }
  for (const [name, pattern] of RULES) if (pattern.test(text)) return name;
  return null;
}
