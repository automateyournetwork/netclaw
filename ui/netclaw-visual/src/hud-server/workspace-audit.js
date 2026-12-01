import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const helper = fileURLToPath(new URL('../../../../scripts/workspace-audit.py', import.meta.url));

export function workspaceAuditProjector(installation) {
  return (rows) =>
    new Promise((resolve, reject) => {
      const child = execFile(
        'python3',
        [helper, installation.home],
        { timeout: 45000, maxBuffer: 65536 },
        (error, stdout) => {
          if (error) return reject(Error('workspace_audit_unavailable'));
          try {
            const result = JSON.parse(stdout);
            if (
              !Array.isArray(result) ||
              result.length !== rows.length ||
              result.some((r, i) => r.event !== rows[i].event || !/^[a-f0-9]{7,64}$/.test(r.commit))
            )
              throw Error();
            resolve(result);
          } catch {
            reject(Error('workspace_audit_unavailable'));
          }
        }
      );
      child.stdin.on('error', () => {});
      child.stdin.end(JSON.stringify(rows));
    });
}
