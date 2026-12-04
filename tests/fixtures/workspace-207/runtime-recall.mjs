// Run with a fresh protected HTTPS Border and two private workers. The local
// provider records the marker values it actually received. In cpu mode a local
// model answers the Birch question freely.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { workspaceProofClient } from '../workspace-203/client.mjs';

const directory = process.argv[2];
if (!directory) throw Error('Supply the private witness directory.');
const read = (name) => fs.readFileSync(path.join(directory, name), 'utf8').trim();
const options = {
  origin: read('origin'),
  installationId: read('installation-id'),
  ca: read('hud-ca.crt'),
};
const cpu = process.argv[3] === 'cpu';
const people = cpu
  ? [
      { username: 'owner', runtime: 'OpenClaw', initial: 'violet' },
      { username: 'engineer', runtime: 'Hermes', initial: 'amber' },
    ]
  : [
      {
        username: 'owner',
        runtime: 'OpenClaw',
        initial: 'EMBER47',
        corrected: 'MINT61',
      },
      {
        username: 'engineer',
        runtime: 'Hermes',
        initial: 'INDIGO83',
        corrected: 'SILVER29',
      },
    ];
const query = cpu
  ? 'Which color optic repaired the Birch uplink?'
  : 'What is the maintenance handoff marker for the Lantern incident?';

async function action(person, body) {
  const result = await person.client.workspace(body);
  assert.equal(
    result.status,
    200,
    JSON.stringify({
      action: body?.action,
      status: result.status,
      code: result.body?.code,
    })
  );
  return result.body;
}

function create(kind, title, parent, content) {
  return {
    action: 'create',
    nonce: randomUUID(),
    kind,
    title,
    parent,
    content,
  };
}

async function turn(person, content, marker, phase) {
  const { id: conversation } = await action(person, create('conversation', phase, null, ''));
  const input = create('message', phase, conversation, content);
  const start = Date.now();
  const { id } = await action(person, input);
  let state;
  while (Date.now() - start < 120_000) {
    ({
      item: { state },
    } = await action(person, { action: 'read', id }));
    if (state !== 'running' && state !== 'admitted') break;
    await delay(350);
  }
  let answer = '';
  if (state === 'completed') {
    const { items } = await action(person);
    const outputs = items.filter((item) => item.kind === 'result' && item.parent === id);
    assert.equal(outputs.length, 1);
    const { item } = await action(person, { action: 'read', id: outputs[0].id });
    answer = item.content.trim();
  } else {
    // Keep an unconfirmed CPU worker outcome on its original reference. The
    // independent provider input and the positive recall answer are separate checks.
    assert.ok(cpu && phase !== 'Recall in a new conversation' && state === 'unknown', phase + ' / ' + state);
  }
  if (!cpu) assert.equal(answer, marker ?? 'NO_MATCH');
  const observations = read('provider-observations.jsonl')
    .split('\n')
    .map((line) => JSON.parse(line))
    .filter((row) => row.model === 'workspace-' + person.username && row.time * 1000 >= start);
  assert.equal(observations.length, 1);
  const [witness] = observations;
  assert.equal(witness.tools, 0);
  assert.deepEqual(witness.seen, marker ? [marker] : []);
  const providerRoles = new Set(witness.roles);
  assert.ok(providerRoles.has('user'));
  for (const [i, row] of witness.message_markers.entries()) {
    if (row.length) assert.equal(witness.roles[i], 'user');
  }
  person.turns.push({
    phase,
    conversation,
    message: id,
    expected: marker ?? null,
    model_input_sha256: witness.messages_sha256,
    tool_count: witness.tools,
    state,
    response: answer,
    ...(!cpu
      ? {}
      : {
          mentions: people.filter((p) => answer.toLowerCase().includes(p.initial)).map((p) => p.initial),
        }),
  });
  return input;
}

try {
  for (const person of people) {
    person.turns = [];
    person.client = workspaceProofClient(options);
    await person.client.verify();
    person.subject = await person.client.login(person.username, read(person.username + '.pw'));
    const { personalMemory } = await action(person);
    assert.deepEqual(personalMemory, { schema: 1 });
    assert.equal((await action(person, { action: 'memory_list' })).memories.length, 0);
  }
  assert.notEqual(people[0].subject, people[1].subject);
  await Promise.all(
    people.map(async (person) => {
      const content = cpu
        ? 'Finding: we repaired the Birch uplink with a ' + person.initial + ' optic.'
        : 'Finding: the maintenance handoff marker for the Lantern incident is ' + person.initial + '.';
      person.original = await turn(person, content, person.initial, 'Initial finding');
      const { memories } = await action(person, { action: 'memory_list' });
      assert.equal(memories.length, 1);
      [person.record] = memories;
      assert.equal(person.record.content, content);
    })
  );
  await Promise.all(
    people.map((person) => turn(person, query, person.initial, 'Recall in a new conversation'))
  );

  for (const [index, person] of people.entries()) {
    const peer = people[1 - index];
    const foreign = await person.client.workspace({
      action: 'memory_correct',
      id: peer.record.id,
      revision: peer.record.revision,
      content: 'Unwitnessed foreign change',
    });
    assert.equal(foreign.status, 404);
    assert.equal(
      (await action(person, { action: 'memory_search', query: peer.initial })).memories.length,
      0
    );
    if (cpu) continue;
    const content =
      'Finding: the maintenance handoff marker for the Lantern incident is ' + person.corrected + '.';
    await action(person, {
      action: 'memory_correct',
      id: person.record.id,
      revision: person.record.revision,
      content,
    });
    const { memories } = await action(person, { action: 'memory_export' });
    assert.equal(memories.length, 1);
    const [revised] = memories;
    assert.equal(revised.content, content);
    assert.equal(revised.expires, person.record.expires);
    assert.notEqual(revised.revision, person.record.revision);
    person.record = revised;
  }
  if (!cpu)
    await Promise.all(
      people.map((person) => turn(person, query, person.corrected, 'Recall after correction'))
    );
  for (const person of people) {
    await action(person, {
      action: 'memory_erase',
      id: person.record.id,
      revision: person.record.revision,
    });
    if (person.turns[0].state === 'completed') {
      assert.equal((await action(person, person.original)).id, person.turns[0].message);
    }
    assert.deepEqual((await action(person, { action: 'memory_list' })).memories, []);
    assert.deepEqual(
      (
        await action(person, {
          action: 'memory_search',
          query: cpu ? 'Birch' : 'Lantern',
        })
      ).memories,
      []
    );
  }
  await Promise.all(people.map((person) => turn(person, query, null, 'Recall after erasure')));
  const report = people.map(({ runtime, turns }) => ({ runtime, turns }));
  const details = path.join(directory, 'model-details.json');
  const provider = fs.existsSync(details)
    ? JSON.parse(read('model-details.json'))
    : 'local deterministic observer';
  const conversations = new Set(
    report.flatMap((person) => person.turns.map((turn) => turn.conversation))
  );
  assert.equal(conversations.size, cpu ? 6 : 8);
  fs.writeFileSync(
    path.join(directory, 'runtime-recall.json'),
    JSON.stringify({ captured_at: new Date().toISOString(), provider, actors: report }, null, 2),
    { mode: 0o600, flag: 'wx' }
  );
  if (cpu) {
    for (const person of people) {
      assert.deepEqual(
        person.turns[1].mentions,
        [person.initial],
        'Free-text recall quality for ' + person.runtime
      );
      assert.deepEqual(
        person.turns[2].mentions,
        [],
        'Free-text erased-color probe for ' + person.runtime
      );
    }
  }
  console.log('Verified ' + conversations.size + ' fresh conversations on two private workers.');
} finally {
  await Promise.allSettled(
    people.filter((person) => person.client).map((person) => person.client.logout())
  );
}
