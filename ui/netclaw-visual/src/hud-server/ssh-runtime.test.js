import test from 'node:test';
import { checkSshExit } from '../../scripts/check-ssh-runtime.mjs';

test('SSH client permits natural shutdown', () => checkSshExit());
test('SSH client preserves deliberate exit 1', () => checkSshExit(1));
