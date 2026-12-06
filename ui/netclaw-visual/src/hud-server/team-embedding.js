import { execFile } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ProtectedError } from './protected-client.js';

const helper = fileURLToPath(new URL('../../../../scripts/team-knowledge-embed.py', import.meta.url));
export function localEncoder(python, directory) {
  if (![python, directory].every((p) => typeof p === 'string' && path.isAbsolute(p) && path.normalize(p) === p))
    throw Error('invalid_knowledge_embedding');
  let active = 0;
  return async (text) => {
    if (active >= 4) throw new ProtectedError('knowledge_encoder_busy', 429);
    active++;
    try {
      return await new Promise((resolve, reject) => {
        const child = execFile(
          python,
          ['-I', helper, directory],
          {
            timeout: 15000,
            killSignal: 'SIGKILL',
            maxBuffer: 32768,
            env: { PATH: '/usr/bin:/bin', TOKENIZERS_PARALLELISM: 'false' },
          },
          (err, stdout) => {
            try {
              if (err) throw err;
              const vector = JSON.parse(stdout);
              if (!Array.isArray(vector) || vector.length !== 384 || !vector.every(Number.isFinite))
                throw Error();
              resolve(vector);
            } catch {
              reject(new ProtectedError('knowledge_encoder_unavailable', 503));
            }
          },
        );
        child.stdin.on('error', () => {});
        child.stdin.end(JSON.stringify(text));
      });
    } finally {
      active--;
    }
  };
}
