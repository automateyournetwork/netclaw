#!/usr/bin/env node
/** Trusted standalone Border upgrade. Never dispatch legacy messages as new agent work. */
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { readProtectedServerConfig } from '../ui/netclaw-visual/src/hud-server/protected-server.js';
import { createProtectedClient } from '../ui/netclaw-visual/src/hud-server/protected-client.js';
import { boundedFile, noSymlink } from '../ui/netclaw-visual/src/hud-server/protected-assets.js';
import { Bindings, readTranscript } from '../ui/netclaw-visual/src/hud-server/bindings.js';
import { visibleChatMessages } from '../ui/netclaw-visual/src/hud-server/chat-history.js';
import { createHermesRuntime } from '../ui/netclaw-visual/src/hud-server/runtime/hermes.js';

const root = fileURLToPath(new URL('..', import.meta.url));
const hash = (value) => createHash('sha256').update(value).digest('hex');
const privateValue = (file) =>
  boundedFile(path.resolve(file), 4096, true).toString('utf8').replace(/\n$/, '');
const refuse = () => {
  throw Error('workspace_import_refused');
};

function legacyImages(messages, home) {
  const files = [];
  let total = 0;
  const inbound = path.join(home, 'media', 'inbound');
  const supported = new Set(['image/png', 'image/jpeg', 'image/gif', 'image/webp']);
  function add(mime, data) {
    if (!data.length || data.length > 32768 || Buffer.from(data, 'base64').toString('base64') !== data)
      refuse();
    total += data.length;
    if (total > 2 * 1024 * 1024 || files.length >= 255) refuse();
    files.push({ title: `attachment-${files.length + 1}.${mime.slice(6)}`, content: data });
  }
  for (const message of messages) {
    if (!['user', 'assistant'].includes(message?.role)) continue;
    // The original gateway records inbound media in structured message metadata.
    // Never interpret a path or URL in chat text as a file to import.
    if (message.role === 'user' && message.MediaPaths !== undefined) {
      const { MediaPaths: paths, MediaTypes: types } = message;
      if (
        !Array.isArray(paths) ||
        !Array.isArray(types) ||
        paths.length !== types.length ||
        paths.length > 255 ||
        (paths.length && (message.MediaPath !== paths[0] || message.MediaType !== types[0]))
      )
        refuse();
      for (const [i, file] of paths.entries()) {
        if (!supported.has(types[i])) continue;
        if (
          typeof file !== 'string' ||
          path.dirname(file) !== inbound ||
          !/---[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.(?:png|jpe?g|gif|webp)$/i.test(
            path.basename(file)
          ) ||
          fs.lstatSync(file).nlink !== 1
        )
          refuse();
        add(types[i], boundedFile(file, 24576, true).toString('base64'));
      }
    }
    if (!Array.isArray(message.content)) continue;
    for (const block of message.content) {
      let mime, data;
      if (block?.type === 'image' && typeof block.data === 'string') {
        mime = block.mimeType;
        data = block.data;
      } else if (block?.type === 'image_url' && typeof block.image_url?.url === 'string') {
        const match = /^data:(image\/(?:png|jpeg|gif|webp));base64,([^,]+)$/.exec(block.image_url.url);
        if (!match) continue;
        [, mime, data] = match;
      } else continue;
      if (supported.has(mime)) add(mime, data);
    }
  }
  return files;
}

export async function importLegacyWorkspace({
  config,
  bridge,
  cookie,
  username,
  password,
  sourceKind,
  historyForHermes,
}) {
  if (
    config.cluster ||
    config.access?.mode === 'open-lab' ||
    !config.privateWorkspace ||
    !['hermes', 'openclaw'].includes(sourceKind) ||
    !/^[a-f0-9]{48}$/.test(cookie)
  )
    refuse();
  const installation = { ...config.installation, kind: sourceKind };
  const named = await bridge.call('owner.features', {});
  if (named?.named !== true) refuse();
  const login = await bridge.call('owner.login', { username, password });
  const principal = login.principal?.subject;
  const current = async () => {
    const active = await bridge.call('owner.session', { cookie: login.cookie });
    if (
      !principal ||
      active.installation_id !== installation.installationId ||
      active.principal?.issuer !== 'local' ||
      active.principal.subject !== principal ||
      active.principal.roles?.length !== 1 ||
      active.principal.roles[0] !== 'owner' ||
      Object.hasOwn(active, 'reference_subject')
    )
      refuse();
  };
  let imported = 0,
    messages = 0;
  try {
    await current();
    const workspace = config.privateWorkspace.select(principal);
    const policy = await bridge.call('owner.workspace_placement', {
      cookie: login.cookie,
      placement: workspace.placementDigest,
    });
    if (!workspace.placementDigest || policy?.placement !== workspace.placementDigest) refuse();
    const directory = path.join(installation.home, 'hud-bindings');
    noSymlink(directory);
    const bindings = new Bindings(directory, Date.now, installation);
    // The ordinary single-user reader can adopt version-one records. Import needs
    // affirmative installation and runtime provenance before that compatibility path.
    const original = JSON.parse(boundedFile(bindings.file(cookie), 8 * 1024 * 1024, true).toString('utf8'));
    if (
      original.version !== 2 ||
      original.installationId !== installation.installationId ||
      original.runtime !== sourceKind
    )
      refuse();
    const state = bindings.read(cookie);
    for (const task of Object.values(state.tasks)) {
      const match = /^agent:([A-Za-z0-9][A-Za-z0-9_-]*):hud:([a-f0-9]{48})$/.exec(task.gatewayKey);
      if (!match || match[2] !== task.id) refuse();
      const agent = match[1];
      if (sourceKind === 'hermes' && agent !== 'hermes') refuse();
      bindings.ownedChat(cookie, task.id, agent);
      let visible,
        files = [];
      if (sourceKind === 'openclaw') {
        const sessions = path.join(installation.home, 'agents', agent, 'sessions');
        noSymlink(sessions);
        const rows = readTranscript(sessions, task.gatewayKey);
        if (!rows) refuse();
        const messages = rows.filter((row) => row.type === 'message').map((row) => row.message);
        visible = visibleChatMessages(messages);
        files = legacyImages(messages, installation.home);
      } else {
        visible = await historyForHermes(task.id);
      }
      const proof = async () => {
        await current();
        if (bindings.ownedChat(cookie, task.id, agent).gatewayKey !== task.gatewayKey) refuse();
      };
      const source = hash(JSON.stringify([installation.installationId, sourceKind, hash(cookie), task.id]));
      const receipt = await workspace.importHistory(
        principal,
        source,
        String(task.title || 'Chat').slice(0, 160),
        visible,
        proof,
        files
      );
      messages += receipt.messages;
      imported++;
    }
    return { conversations: imported, messages };
  } finally {
    await bridge.call('owner.logout', { cookie: login.cookie, csrf_token: login.csrf_token });
  }
}

async function main() {
  const { values } = parseArgs({
    options: {
      'server-config': { type: 'string' },
      'legacy-cookie-file': { type: 'string' },
      'legacy-runtime': { type: 'string' },
      username: { type: 'string' },
      'password-file': { type: 'string' },
    },
  });
  if (Object.keys(values).length !== 5) refuse();
  const config = readProtectedServerConfig(path.resolve(values['server-config']));
  let hermes;
  const historyForHermes = async (id) => {
    hermes ??= createHermesRuntime({ ...config.installation, kind: 'hermes' }, root);
    const visible = [];
    for (let cursor = 0; ; ) {
      const page = await hermes.call('history', { conversationId: id, cursor, limit: 200 });
      if (!Array.isArray(page.messages)) refuse();
      visible.push(...page.messages);
      if (!page.hasMore) return visible;
      if (!Number.isSafeInteger(page.nextCursor) || page.nextCursor <= cursor || visible.length > 256)
        refuse();
      cursor = page.nextCursor;
    }
  };
  try {
    const result = await importLegacyWorkspace({
      config,
      bridge: createProtectedClient(config.installation),
      cookie: privateValue(values['legacy-cookie-file']),
      sourceKind: values['legacy-runtime'],
      username: values.username,
      password: privateValue(values['password-file']),
      historyForHermes,
    });
    process.stdout.write(JSON.stringify(result) + '\n');
  } finally {
    await hermes?.close?.();
  }
}
if (process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url) {
  main().catch(() => {
    process.stderr.write(
      'Workspace import incomplete. Inspect the original binding and retention limits before retrying.\n'
    );
    process.exitCode = 1;
  });
}
