import { workspaceFetch } from '../shared/runtime-client.js';

export async function post(installationId, request) {
  const response = await workspaceFetch('/api/hud/studio/editor', {
    method:'POST', credentials:'same-origin', cache:'no-store',
    headers:{ 'Content-Type':'application/json', 'X-NetClaw-Installation':installationId },
    body:JSON.stringify(request),
  });
  const result = await response.json();
  if (!response.ok) {
    const error = Error('Studio refused');
    error.code = result?.error;
    throw error;
  }
  return result;
}
