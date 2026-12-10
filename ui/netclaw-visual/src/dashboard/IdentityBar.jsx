import React from 'react';
import { identityLine, scopeBadge } from './identity-model.js';

// Spec 210 T021 (FR-011): the same identity line on every protected view.
export default function IdentityBar({ session, providers = [], actions = null }) {
  if (!session?.principal) return null;
  return <p className="identity-bar" role="status" aria-label="Signed-in identity">
    Signed in as <strong>{identityLine(session, { providers, actions })}</strong>
  </p>;
}

/** Spec 210 T022: a Personal or Shared badge. */
export function ScopeBadge({ source }) {
  const badge = scopeBadge(source);
  return <span className={badge.className} title={badge.title}>{badge.label}</span>;
}
