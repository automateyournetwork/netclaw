#!/usr/bin/env node
// Print a single-use, two-minute HUD sign-in link for the configured address.
import { resolveRuntime } from '/opt/netclaw/scripts/runtime-selection.mjs';
import { openUrl, readLocalAccess } from '/opt/netclaw/ui/netclaw-visual/src/security/local-auth.js';
import { readSettings } from './settings.mjs';

try {
  const { home, installationId } = resolveRuntime();
  if (!installationId) throw Error('NetClaw is still starting. Try again in a minute.');
  console.log(openUrl(readSettings().origin, readLocalAccess(home, installationId), installationId));
} catch (error) {
  console.error(error.code === 'ENOENT' ? 'NetClaw is still starting. Try again in a minute.' : error.message);
  process.exitCode = 1;
}
