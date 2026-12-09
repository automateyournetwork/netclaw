#!/usr/bin/env node
// Spec 210 T045: the lab workspace runtime's harness when no model is provisioned. A message is
// saved (and its personal memory captured) before dispatch; dispatch then ends `failed`.
process.stderr.write('openclaw-unavailable: this R20A lab workspace has no model\n');
process.exit(1);
