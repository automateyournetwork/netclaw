// Exercise the real dashboard in a private, isolated DOM with an in-memory GET transport.
import test from 'node:test';
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';
import { build } from 'esbuild';
import { JSDOM, VirtualConsole } from 'jsdom';
import { studioVisible, validLibrary, validSnapshot, summarize, COUNTERS, AUDIT } from './studio-model.js';

const bundle = await build({ entryPoints: [new URL('./main.jsx', import.meta.url).pathname],
  bundle: true, write: false, outfile: 'studio.js', format: 'iife', define: { 'process.env.NODE_ENV': '"production"' } });
const js = bundle.outputFiles.find(file => file.path.endsWith('.js')).text;
const root = '/api/hud/studio';
const id = n => '20000000-abcd-4012-8abc-' + String(n).padStart(12, '0');
const local = { kind: 'openclaw', installationId: id(100), label: 'OpenClaw',
  readiness: { ready: true }, capabilities: { studio: true } };
const flow = { name: 'night-check', version: 2, definition: 'a'.repeat(64),
  steps: [{ id: 'power', op: 'cml-lab-lifecycle.status', after: [] },
    { id: 'report', op: 'studio.report', after: ['power'] }] };
const other = { ...flow, version: 1, definition: 'b'.repeat(64) };
const index = { workflows: [flow, other] };

function run(n, trigger = 'assisted', workflow = flow) {
  const measured = trigger === 'assisted', swamp = n % 2 === 0;
  return { ...workflow, schema: 'netclaw.report.v1', trigger, run: id(n), at: '2027-01-02T02:00:00Z',
    ...(trigger === 'scheduled' && { schedule: { id: id(900 + n), slot: '2027-01-02T01:59:00Z' } }),
    engine: swamp ? 'swamp' : 'native', scenario: 'ops', status: 'HEALTHY', elapsed_ms: 125,
    alerts: [], gaps: [], notes: ['<img src=x>'], advice: [], threshold: null,
    steps: workflow.steps.map((s, i) => ({ ...s, state: 'succeeded', ms: 30, value: i ? null : { kind: 'status', booted: 6 } })),
    providers: [{provider:'cml', tool:'status', calls:1, command:null, ms: 13}],
    usage: measured ? { calls: 1, cached: 0, uncached: 1200, output: 50, reasoning: 30, total: 1250, turnMs: 500 }
      : { ...Object.fromEntries(Object.keys(COUNTERS).map(k => [k, null])), turnMs: null },
    chat: { model_reply_exact: measured ? false : null, ids_exact: null, values_exact: null, gateway_ms: null },
    gait_commit: 'c'.repeat(39) + (n % 10), result_digest: (swamp ? 'f' : 'd').repeat(64),
    swamp_run: swamp ? id(n + 500) : null };
}

function pair() {
  const score = { pairs: 1, native: 0, swamp: 0, both: 0 };
  const row = value => ({ mean:value, median:value, total:value });
  const entry = value => ({ pairs: value == null ? 0 : 1, native:row(value), swamp:row(value), mean_delta:value == null ? null : 0 });
  return { ...flow, schema: 'netclaw.comparison.v1', scenario: 'ops', pairs: 1, first: { native:1, swamp:0 },
    status_matches:1, result_matches:0, different_results:[1],
    metrics: { workflow_ms:entry(125), turn_ms:entry(500), gateway_ms:entry(null),
      ...Object.fromEntries(Object.keys(COUNTERS).map(k => [k, entry(run(1).usage[k])])) },
    chat_accuracy:Object.fromEntries(Object.keys(AUDIT).map(k => [k,k === 'model_reply_exact' ? score :
      {pairs:0, native:null, swamp:null, both:null}])) };
}
const page = (runs, options = {}) => ({ ...flow, offset:0, hasMore:false, runs, comparisons:{}, ...options });
const ok = data => ({ ok:true, json: async () => data });

async function until(check) {
  for (let i = 0; i < 300; i++) { if (check()) return; await wait(12); }
  assert.fail('Timed out waiting for ' + check.toString());
}

async function app(t, handler, runtime = local) {
  const calls = [], copied = [], errors = [];
  const vc = new VirtualConsole();
  vc.on('jsdomError', e => errors.push(e.cause?.stack || e.message));
  vc.on('error', (...args) => errors.push(args.map(e => e?.stack || String(e)).join(' ')));
  const { window } = new JSDOM('<div id="root"></div>', {
    url:'http://localhost:3000', runScripts:'outside-only', pretendToBeVisual:true, virtualConsole:vc });
  const doc = window.document;
  window.NETCLAW_PREVIEW = false;
  window.Headers = Headers;
  window.AbortSignal = AbortSignal;
  window.AbortController = AbortController;
  Object.defineProperty(window.navigator, 'clipboard', { value: { writeText: async text => copied.push(text) } });
  window.fetch = async (url, options = {}) => {
    if (url === '/api/runtime') return ok(runtime);
    if (url.startsWith(root)) {
      calls.push([url, options]);
      return handler(url, options);
    }
    if (url === '/api/chat' || url.startsWith('/api/terminal/')) errors.push(url);
    return ok(url === '/api/chat/models' ? { models:[] } : {});
  };
  t.after(() => { window.close(); assert.deepEqual(errors, []); });
  window.eval(js);
  const button = label => [...doc.querySelectorAll('button')].find(b => b.textContent.trim() === label);
  const change = (selector, value) => {
    const input = doc.querySelector(selector);
    input.value = value;
    input.dispatchEvent(new window.Event('change', { bubbles:true }));
  };
  await until(() => doc.querySelector('h1') || errors.length || doc.querySelector('#root > [role=alert]'));
  assert.ok(doc.querySelector('h1'), 'Dashboard failed to start: ' +
    JSON.stringify({ errors, body: doc.body.textContent.slice(0, 350) }));
  return { doc, button, calls, copied, change, content: () => doc.querySelector('.workflow-studio')?.textContent || '' };
}

test('Studio requires the private capability and stays out of unsupported runtime profiles', async t => {
  assert.ok(studioVisible(local));
  for (const incompatible of [{kind:'hermes'}, {access:{mode:'open-lab'}}, {access:{mode:'named-local'}},
    {capabilities:{}}, {capabilities:{studio:true,protectedProfile:true}}, {capabilities:{studio:true,unauthenticatedDeployment:true}}]) {
    assert.equal(studioVisible({...local, ...incompatible}), false);
  }
  const {button, calls} = await app(t, () => ok(index), {...local,capabilities:{}});
  button('Advanced').click();
  await until(() => button('09Operations'));
  button('09Operations').click();
  await until(() => button('09Operations').getAttribute('aria-current') === 'page');
  assert.equal(button('22Workflow Studio'), undefined);
  assert.equal(button('Open Workflow Studio →'), undefined);
  assert.equal(calls.length, 0);
});

test('Basic navigation opens a verified report, saved dependencies and private copy-only commands', async t => {
  const data = page([run(2,'scheduled'),run(1,'direct')]);
  const {doc, button, calls, copied, content} = await app(t, url => ok(url === root ? index : data));
  assert.equal(calls.length, 0);
  button('22Workflow Studio').click();
  await until(() => doc.querySelector('.ws-report'));
  assert.equal(button('Open visual editor'), undefined);
  await until(() => doc.querySelector('.heading-actions .badge')?.textContent === 'HUD chat unavailable');
  assert.match(doc.querySelector('.page-heading').textContent, /private library. Live HUD chat status is separate/);
  assert.deepEqual([...doc.querySelectorAll('.ws-report h3')].map(h => h.textContent),
    ['Findings','Workflow steps','Measurements','Provider calls','Chat usage','Evidence']);
  assert.match(content(), /After power/);
  assert.match(content(), /OpenClaw ran a direct Studio command for this historical trigger/);
  assert.match(content(), /No model turn/);
  for (const marker of [id(2),id(502),id(902),'<img src=x>']) assert.ok(content().includes(marker));
  assert.equal(doc.querySelector('.workflow-studio img'),null);
  doc.querySelectorAll('.ws-history button')[1].click();
  await until(() => doc.querySelector('.ws-evidence').textContent.includes(id(1)));
  assert.doesNotMatch(content(), /historical trigger/);
  button('Chat commands').click();
  const command = '/studio run night-check v2 with swamp on ops';
  const copy = () => doc.querySelector('[aria-label="Copy ' + command + '"]');
  await until(copy);
  assert.ok(content().includes('/studio-receipt night-check ' + id(1)));
  assert.ok(content().includes('/studio-run night-check v2 native ops'));
  copy().click();
  await until(() => copied.length);
  assert.deepEqual(copied,[command]);
  assert.equal(calls.length, 2);
  for (const [,opts] of calls) {
    assert.equal(opts.method,'GET');
    assert.equal(opts.cache,'no-store');
    assert.equal(opts.credentials,'same-origin');
    assert.equal(opts.headers['X-NetClaw-Installation'], local.installationId);
  }
});

test('overflow cue describes a keyboard-accessible table only while its columns need scrolling', async t => {
  const { doc, button } = await app(t, url => ok(url === root ? index : page([run(1)])));
  let check;
  doc.defaultView.ResizeObserver = class {
    constructor(callback) { this.callback = callback; }
    observe(element) { if (element.classList.contains('table-scroll')) check = this.callback; }
    disconnect() {}
  };
  button('22Workflow Studio').click();
  await until(() => check);
  const box = doc.querySelector('.ws-report .table-scroll');
  assert.equal(box.tabIndex, 0);
  let width = 320;
  Object.defineProperties(box, { scrollWidth: { value: 640 }, clientWidth: { get: () => width } });
  check();
  await until(() => box.hasAttribute('aria-describedby'));
  assert.match(doc.getElementById(box.getAttribute('aria-describedby')).textContent, /Swipe or scroll horizontally/);
  width = 720;
  check();
  await until(() => !box.hasAttribute('aria-describedby'));
  assert.equal(doc.querySelector('.ws-scroll-hint'), null);
});

test('Operations entry and paired comparison retain mismatches, denominators and measured zeros', async t => {
  const data = page([run(2),run(1)], { comparisons:{1:pair()} });
  const {button, content, doc} = await app(t, url => ok(url === root ? index : data));
  button('Advanced').click();
  await until(() => button('09Operations'));
  button('09Operations').click();
  await until(() => button('Open Workflow Studio →'));
  button('Open Workflow Studio →').click();
  await until(() => doc.querySelector('.ws-report'));
  button('Compare engines').click();
  await until(() => content().includes('Different results in pairs 1'));
  const rows = [...doc.querySelectorAll('.workflow-studio tbody tr')].map(tr => [...tr.cells].map(cell => cell.textContent));
  assert.ok(rows.some(row => row.join('|') === 'Cached input|1 / 1|0|0|0'));
  assert.ok(rows.some(row => row.join('|') === 'Gateway (ms)|0 / 1|—|—|—'));
  assert.ok(rows.some(row => row.join('|') === 'Exact reply|1 / 1|0 / 1|0 / 1|0 / 1'));
  button('Token usage').click();
  await until(() => content().includes('1,250 tokens'));
  assert.match(content(), /Model calls/);
  assert.match(content(), /Uncached input/);
});

test('historical windows, version and limit changes never carry over a stale run', async t => {
  let resolveLate;
  const {button, change, doc, content, calls} = await app(t, url => {
    if (url === root) return ok(index);
    if (url.includes('offset=10')) return new Promise(resolve => { resolveLate = resolve; });
    if (url.includes('version=1')) return ok(page([run(4,'direct',other)],other));
    return ok(page([run(2,'scheduled')],{hasMore:true}));
  });
  button('22Workflow Studio').click();
  await until(() => button('Older →'));
  button('Older →').click();
  await until(() => resolveLate);
  assert.equal(doc.querySelector('.ws-report'), null);
  change('.ws-controls select','night-check v1');
  await until(() => content().includes(id(4)));
  assert.match(calls.at(-1)[0], /version=1&limit=10&offset=0/);
  resolveLate(ok(page([run(3)], {offset:10})));
  await wait(25);
  assert.equal(content().includes(id(3)), false);
  assert.equal(button('Older →').disabled,true);
  change('.ws-controls label:nth-child(2) select','40');
  await until(() => calls.at(-1)[0].includes('limit=40&offset=0'));
  await until(() => button('Compare engines') && button('Older →'));
  button('Compare engines').click();
  await until(() => content().includes('No matched pairs'));
});

test('empty results, changed evidence and unavailable data stay distinct without automatic retry', async t => {
  let state = 'empty';
  const {doc, button, calls, content} = await app(t, url => {
    if (state === 'unavailable') return {ok:false,json:async()=>({message:'private detail'})};
    if (url === root) return ok(index);
    return ok(state === 'empty' ? page([]) : page([run(1)], {definition:'d'.repeat(64)}));
  });
  button('22Workflow Studio').click();
  await until(() => content().includes('No completed runs'));
  assert.equal(doc.querySelector('.ws-command'),null);
  const refresh = () => doc.querySelector('[aria-label="Refresh Workflow Studio"]').click();
  state = 'changed';
  refresh();
  await until(() => content().includes('could not be verified'));
  state = 'unavailable';
  refresh();
  await until(() => doc.body.textContent.includes('library unavailable'));
  assert.doesNotMatch(doc.body.textContent,/private detail/);
  await wait(40);
  assert.equal(calls.length,5);
});

test('usage separates no-turn and unknown, and the overview refuses mixed-trigger pairs', () => {
  const mixed = [run(2,'direct'),run(1)];
  assert.equal(validSnapshot(page(mixed,{comparisons:{1:pair()}}),flow,10),false);
  assert.equal(validLibrary({workflows:[{...flow,name:'bad\ncommand'}]}),false);
  assert.equal(validLibrary({workflows:[]}),true);
  const r = run(3,'scheduled');
  r.usage = run(3).usage;
  assert.equal(validSnapshot(page([r]),flow,10),false);
  const summary = summarize([run(1,'unknown'),run(3,'scheduled'),run(5,'direct')], 'native');
  assert.equal(summary.measured,0);
  assert.equal(summary.direct,1);
  assert.equal(summary.scheduled,1);
  assert.equal(summary.unknown,1);
  assert.equal(summary.totals.total,null);
});

test('refresh pins even the initial version, then hides commands if its digest changes', async t => {
  let catalog = index;
  const {doc, button, calls, content} = await app(t, url =>
    ok(url === root ? catalog : page([run(1,'direct')])));
  button('22Workflow Studio').click();
  await until(() => doc.querySelector('.ws-report'));
  button('Chat commands').click();
  await until(() => doc.querySelector('.ws-command'));
  const refresh = () => doc.querySelector('[aria-label="Refresh Workflow Studio"]').click();
  catalog = {workflows:[{...other, name:'another-flow'}, flow]};
  refresh();
  await until(() => calls.length === 4 && doc.querySelector('.ws-command'));
  assert.match(calls.at(-1)[0], /name=night-check&version=2/);
  assert.match(content(), /studio run night-check v2/);
  catalog = {workflows:[{...flow, definition:'e'.repeat(64)}]};
  refresh();
  await until(() => content().includes('selected version changed'));
  assert.equal(doc.querySelector('.ws-command'), null);
  assert.equal(calls.length, 5);
});

test('refuse missing comparison values, invalid denominators and contradictory no-model evidence', () => {
  const data = () => page([run(2),run(1)], {comparisons:{1:pair()}});
  assert.ok(validSnapshot(data(),flow,10));
  for (const change of [
    c => delete c.metrics.cached,
    c => delete c.metrics.cached.native.mean,
    c => { c.metrics.calls.pairs = 2; },
    c => { c.chat_accuracy.ids_exact.pairs = 2; },
    c => { c.chat_accuracy.model_reply_exact.native = 2; },
    c => { c.different_results = [3]; },
  ]) {
    const invalid = data();
    change(invalid.comparisons[1]);
    assert.equal(validSnapshot(invalid,flow,10),false);
  }
  for (const trigger of ['direct','scheduled']) {
    const r = run(1,trigger);
    r.chat.gateway_ms = 20;
    assert.equal(validSnapshot(page([r]),flow,10),false);
    r.chat.gateway_ms = null;
    r.chat.model_reply_exact = false;
    assert.equal(validSnapshot(page([r]),flow,10),false);
  }
});

// The editor uses the same HUD bootstrap and real React controls. Only HTTP is simulated.
const editorRuntime = {...local, capabilities:{studio:true, studioEditor:true}};
const op = (op, output, extra = {}) => ({op,output,provider:'pyats-mcp',argument:'none',dependency:'none',
  effect:'read',local:false,...extra});
const operations = [
  op('cml-lab-lifecycle.status','status',{provider:'cml-mcp'}),
  op('pyats-parallel-ops.bgp','fleetbgp',{dependency:'status'}),
  op('pyats-upgrade-readiness.images','images',{dependency:'status'}),
  op('subnet-calculator.summary','subnet',{provider:'subnet-calc-mcp',argument:'cidr',effect:'compute',local:true}),
  op('pyats-state-compare.snapshot','snapshot',{argument:'reference',dependency:'status',effect:'private-snapshot'}),
];
const saveTicket = '1'.repeat(64), runTicket = '2'.repeat(64);
const definition = 'f'.repeat(64);

async function editor(t, { workflows = [], intercept, readRuns, runtime = editorRuntime } = {}) {
  const requests = [];
  let draft, saved, engine;
  const body = await app(t, (url, options) => {
    if (url === root) return ok({workflows});
    if (url.startsWith(root + '/runs?')) return readRuns?.(url) || ok(page([],workflows[0]));
    const req = JSON.parse(options.body);
    requests.push(req);
    const substitute = intercept?.(req);
    if (substitute) return substitute;
    switch (req.action) {
      case 'catalog': return ok({operations});
      case 'preview':
        draft = req.draft;
        return ok({draft, review:definition, version:draft.base+1, ticket:saveTicket});
      case 'save':
        saved = {name:draft.name, version:draft.base+1, definition};
        return ok(saved);
      case 'load':
        saved = workflows[0];
        draft = {name:saved.name, base:saved.version, engine:'native', routers:['SPINE1'],
          steps:saved.steps.map(s => ({...s, argument:''}))};
        return ok({draft, definition:saved.definition});
      case 'prepareRun':
        engine = req.engine;
        return ok({...saved, engine, steps:draft.steps, routers:draft.routers, ticket:runTicket});
      case 'run': return ok({report:run(engine === 'native' ? 1 : 2,'direct',{...saved,steps:draft.steps})});
      default: throw Error('Unexpected editor action');
    }
  }, runtime);
  const {button,doc} = body;
  button('22Workflow Studio').click();
  await until(() => button('Open visual editor') && !button('Open visual editor').disabled);
  assert.equal(requests.length,0);
  button('Open visual editor').click();
  await until(() => doc.querySelector('.we-starters'));
  const clickStarter = async name => {
    [...doc.querySelectorAll('.we-starters button')].find(b => b.textContent.includes(name)).click();
    await until(() => doc.querySelector('.we-layout'));
  };
  const input = async (label, value) => {
    const el = [...doc.querySelectorAll('.we-editor label')].find(l => l.textContent.startsWith(label)).querySelector('input');
    const win = doc.defaultView;
    Object.getOwnPropertyDescriptor(win.HTMLInputElement.prototype,'value').set.call(el,value);
    el.dispatchEvent(new win.Event('input',{bubbles:true}));
    await wait(15);
  };
  return {...body, requests, clickStarter, input};
}

test('editor stays opt-in and creates a local version only after an unchanged review', async t => {
  const {button,doc,content,clickStarter,input,requests,calls,change} = await editor(t);
  await clickStarter('Local subnet');
  await input('Workflow name','prefix-test');
  await until(() => !button('Review version').disabled);
  button('Review version').click();
  await until(() => button('Approve and save v1'));
  assert.match(doc.querySelector('.we-review').textContent,/192.0.2.0\/24/);
  assert.equal(requests.at(-1).draft.steps.at(-1).op,'studio.report');
  await input('Network prefix','198.51.100.0/24');
  await until(() => !button('Approve and save v1'));
  button('Review version').click();
  await until(() => button('Approve and save v1'));
  const save = button('Approve and save v1');
  save.click();
  save.click();
  await until(() => button('Review run'));
  assert.deepEqual(requests.map(r => r.action), ['catalog','preview','preview','save']);
  assert.deepEqual(requests.at(-1), {action:'save',ticket:saveTicket});
  button('Review run').click();
  await until(() => button('Approve and run once'));
  assert.match(doc.querySelector('.we-review').textContent, /Execution engine · Native/);
  change('.we-footer select','swamp');
  await until(() => !button('Approve and run once'));
  assert.ok(!requests.some(r => r.action === 'run'));
  button('Review run').click();
  await until(() => button('Approve and run once'));
  assert.deepEqual(requests.at(-1),{action:'prepareRun',name:'prefix-test',version:1,definition,engine:'swamp'});
  assert.match(doc.querySelector('.we-review').textContent, /Execution engine · Swamp/);
  const approve = button('Approve and run once');
  approve.click();
  approve.click();
  await until(() => doc.querySelector('.we-result .ws-report'));
  assert.equal(requests.filter(r => r.action === 'run').length,1);
  assert.deepEqual(requests.at(-1), {action:'run',ticket:runTicket});
  assert.match(content(),/Verified Swamp report/);
  assert.match(content(),/No model turn/);
  assert.equal(doc.querySelectorAll('.ws-report h3').length,6);
  assert.doesNotMatch(content(),new RegExp(runTicket));
  for (const [url,opts] of calls.filter(([,opts]) => opts.method !== 'GET')) {
    assert.equal(url,root + '/editor');
    assert.equal(opts.method,'POST');
    assert.equal(opts.headers['Content-Type'],'application/json');
    assert.equal(opts.headers['X-NetClaw-Installation'],local.installationId);
    assert.equal(opts.credentials,'same-origin');
    assert.equal(opts.cache,'no-store');
  }
});

test('six-router editor keeps graph edges through renames and moves, and warns about one-use writes', async t => {
  const {doc,button,input,clickStarter,requests,change} = await editor(t);
  await clickStarter('Six-router BGP');
  assert.equal(doc.querySelectorAll('.we-map svg > path').length,5);
  assert.equal(button('Remove step').disabled,true);
  assert.equal(button('Move down').disabled,true);
  await input('Workflow name','fleet-test');
  await input('Step ID','ready');
  doc.querySelectorAll('.we-map button')[2].click();
  await until(() => doc.querySelector('.we-info h3').textContent === 'Image inventory');
  button('Move up').click();
  await until(() => doc.querySelectorAll('.we-map button')[1].textContent.includes('Image inventory'));
  button('Remove step').click();
  await until(() => doc.querySelectorAll('.we-map button').length === 3);
  change('.we-layout .we-fields select','pyats-state-compare.snapshot');
  await until(() => !button('Add step').disabled);
  button('Add step').click();
  await until(() => doc.querySelector('.we-info .we-warning'));
  await input('Snapshot alias','baseline');
  await until(() => !button('Review version').disabled);
  button('Review version').click();
  await until(() => button('Approve and save v1'));
  const {draft} = requests.at(-1);
  assert.deepEqual(draft.routers,['SPINE1','SPINE2','LEAF1','LEAF2','LEAF3','LEAF4']);
  assert.deepEqual(draft.steps.map(s => s.after),[[],['ready'],['ready'],['ready','peers','snapshot']]);
  assert.match(doc.querySelector('.we-review').textContent,/One-use private write/);
  assert.equal(requests.length,2);
});

test('opening a saved version can prepare an exact native execution, then recover an uncertain commit without retry', async t => {
  const {doc,button,change,requests,content} = await editor(t, {
    workflows:[flow], intercept:r => r.action === 'run' ? Promise.reject(Error('private diagnostics')) : null,
  });
  change('.we-fields select','night-check v2');
  await until(() => !button('Load version').disabled);
  button('Load version').click();
  await until(() => button('Review run'));
  assert.equal(doc.querySelector('.we-fields input').readOnly,true);
  assert.equal(button('Schedule workflow'),undefined);
  assert.equal(button('Manage schedules'),undefined);
  button('Review run').click();
  await until(() => button('Approve and run once'));
  assert.deepEqual(requests.at(-1),{action:'prepareRun',name:flow.name,version:flow.version,definition:flow.definition,engine:'native'});
  assert.match(content(), /10-minute launch window/);
  button('Approve and run once').click();
  await until(() => content().includes('Run unconfirmed'));
  assert.match(content(), /Native requested around .* UTC/);
  assert.doesNotMatch(content(), /private diagnostics/);
  assert.equal(button('Approve and run once'),undefined);
  assert.equal(button('Review run'),undefined);
  button('Back to library').click();
  await until(() => content().includes('No completed runs'));
  button('01Overview').click();
  await until(() => doc.querySelector('h1').textContent.startsWith('Overview'));
  button('22Workflow Studio').click();
  await until(() => button('Dismiss after checking history'));
  assert.equal(button('Open visual editor').disabled,true);
  assert.match(doc.body.textContent,/Run unconfirmed/);
  assert.deepEqual(requests.map(r => r.action),['catalog','load','prepareRun','run']);
});

test('a saved version is immutable, and stale approval clears the one-use control', async t => {
  const {doc,button,change,requests,content} = await editor(t, {
    workflows:[flow], intercept:r => r.action === 'save' ? {ok:false,json:async()=>({error:'expired'})} : null,
  });
  change('.we-fields select','night-check v2');
  await until(() => !button('Load version').disabled);
  button('Load version').click();
  await until(() => button('Edit as new version'));
  button('Edit as new version').click();
  await until(() => button('Review version'));
  change('.we-fields select','swamp');
  await until(() => doc.querySelector('.we-fields select').value === 'swamp');
  button('Review version').click();
  await until(() => button('Approve and save v3'));
  assert.equal(requests.at(-1).draft.base,2);
  assert.equal(requests.at(-1).draft.engine,'swamp');
  button('Approve and save v3').click();
  await until(() => content().includes('review expired'));
  assert.equal(button('Approve and save v3'),undefined);
  assert.deepEqual(requests.map(r => r.action),['catalog','load','preview','save']);
});

const fullIndex = Array.from({length:100},(_,i) => ({...flow,name:'a-' + i}));
function loadedVersion(item) {
  return ok({definition:item.definition, draft:{name:item.name, base:item.version, engine:'native', routers:['SPINE1'],
    steps:item.steps.map(s => ({...s,argument:''}))}});
}

test('exact version beyond the full index reopens only verified history and discards a changed digest', async t => {
  let changed = false;
  const {doc,button,input,requests,calls,content} = await editor(t, {
    workflows:fullIndex, intercept:r => r.action === 'load' && loadedVersion(flow),
    readRuns:url => url.includes('name=night-check&version=2') &&
      ok(page([run(1,'direct')],changed ? {definition:'3'.repeat(64)} : {})),
  });
  await input('Exact workflow name',flow.name);
  for (const value of ['0','latest','-1','2.3']) {
    await input('Version number',value);
    assert.ok(button('Load exact version').disabled);
  }
  await input('Version number','2');
  button('Load exact version').click();
  await until(() => button('Review run'));
  assert.deepEqual(requests.at(-1),{action:'load',name:flow.name,version:2});
  button('Back to library').click();
  await until(() => doc.querySelector('.ws-report'));
  assert.match(calls.at(-1)[0],/name=night-check&version=2/);
  assert.ok(content().includes(flow.definition));
  assert.equal(doc.querySelector('.ws-controls select').value,'night-check v2');
  changed = true;
  doc.querySelector('[aria-label="Refresh Workflow Studio"]').click();
  await until(() => content().includes('could not be verified'));
  assert.equal(doc.querySelector('.ws-report'),null);
  assert.equal(doc.querySelector('.ws-plan'),null);
});

test('exact lookup rejects an indexed digest mismatch and a malformed digest', async t => {
  const {button,input,requests,content} = await editor(t, {
    workflows:fullIndex, intercept:r => r.action === 'load' && loadedVersion({...flow,name:r.name,
      definition:r.name === 'a-0' ? '3'.repeat(64) : 'malformed'}),
  });
  await input('Version number','2');
  for (const name of ['a-0', 'night-check']) {
    await input('Exact workflow name',name);
    button('Load exact version').click();
    await until(() => requests.at(-1).name === name && content().includes('Studio is unavailable'));
    assert.equal(button('Review run'),undefined);
  }
  assert.deepEqual(requests.map(r => r.action),['catalog','load','load']);
});

const scheduleRuntime = {...local, capabilities:{...editorRuntime.capabilities,studioSchedules:true}};
const retained = {
  id:id(902), name:flow.name, version:2, definition:flow.definition, engine:'swamp',source:'ops',
  when:['daily','07:00','America/Toronto'], state:'active',next:'2035-01-02T12:00:00Z',slot:null,run:null,
};
const previewSchedule = r => ok({...r,action:undefined,routers:['SPINE1'],steps:flow.steps.map(s => ({...s,argument:''})),ticket:saveTicket});

async function scheduling(t, intercept, readRuns) {
  const state = await editor(t, {workflows:[flow],intercept,readRuns,runtime:scheduleRuntime});
  const {button,change,doc} = state;
  change('.we-fields select','night-check v2');
  await until(() => !button('Load version').disabled);
  button('Load version').click();
  await until(() => button('Schedule workflow'));
  button('Schedule workflow').click();
  await until(() => doc.querySelector('.sc-form'));
  return state;
}

test('scheduling binds the reviewed daily zone and engine, consumes one ticket and removes only after separate approval', async t => {
  const {button,change,input,requests,content,doc} = await scheduling(t,r => {
    if (r.action === 'prepareSchedule') return previewSchedule(r);
    if (r.action === 'createSchedule') return ok({status:'created',item:retained});
    if (r.action === 'prepareRemove') return ok({ticket:runTicket,item:retained});
    if (r.action === 'removeSchedule') return ok({status:'removed',id:retained.id});
    if (r.action === 'schedules') return ok({items:[]});
  });
  assert.deepEqual(requests.map(r => r.action),['catalog','load']);
  await input('Time zone','America/Toronto');
  button('Review schedule').click();
  await until(() => button('Approve schedule'));
  assert.match(doc.querySelector('.we-review').textContent,/Daily · 07:00 America\/Toronto · Native/);
  change('.sc-form select','swamp');
  await until(() => button('Review schedule'));
  assert.equal(button('Approve schedule'),undefined);
  button('Review schedule').click();
  await until(() => button('Approve schedule'));
  assert.match(doc.querySelector('.we-review').textContent,/SPINE1/);
  assert.match(content(),/Daily · 07:00 America\/Toronto · Swamp/);
  assert.deepEqual(requests.at(-1),{action:'prepareSchedule',name:flow.name,version:2,definition:flow.definition,
    engine:'swamp',when:retained.when});
  const create = button('Approve schedule');
  create.click();
  create.click();
  await until(() => content().includes('Schedule created'));
  assert.deepEqual(requests.at(-1),{action:'createSchedule',ticket:saveTicket});
  assert.ok(content().includes(retained.id));
  assert.match(content(),/2035-01-02 12:00:00 UTC/);
  assert.doesNotMatch(content(),new RegExp(saveTicket));
  button('Review removal').click();
  await until(() => button('Approve removal'));
  assert.match(content(),/claimed run may finish/);
  assert.deepEqual(requests.at(-1),{action:'prepareRemove',id:retained.id,definition:flow.definition});
  const remove = button('Approve removal');
  remove.click();
  remove.click();
  await until(() => content().includes('Schedule removed'));
  assert.deepEqual(requests.at(-1),{action:'removeSchedule',ticket:runTicket});
  button('Refresh schedules').click();
  await until(() => content().includes('No retained schedules'));
  assert.deepEqual(requests.map(r => r.action),['catalog','load','prepareSchedule','prepareSchedule',
    'createSchedule','prepareRemove','removeSchedule','schedules']);
});

test('one-time UTC inputs preserve wall time and seconds, reject changed preview and identify a duplicate', async t => {
  let changed = true;
  const when = ['once','2035-01-02T07:15:36Z'];
  const {button,change,input,content,requests} = await scheduling(t,r => {
    if (r.action === 'prepareSchedule') return previewSchedule(changed ? {...r,when:retained.when} : r);
    if (r.action === 'createSchedule') return ok({status:'existing',item:{...retained,engine:'native',when}});
  });
  change('.sc-form label:nth-child(2) select','once');
  await until(() => button('Review schedule').disabled);
  await input('Run once','2035-01-02T07:15');
  assert.equal(button('Review schedule').disabled,false);
  button('Review schedule').click();
  await until(() => content().includes('gateway job changed'));
  assert.deepEqual(requests.at(-1).when,['once','2035-01-02T07:15:00Z']);
  assert.equal(button('Approve schedule'),undefined);
  changed = false;
  await input('Run once','2035-01-02T07:15:36');
  button('Review schedule').click();
  await until(() => button('Approve schedule'));
  assert.match(content(),/2035-01-02 07:15:36 UTC/);
  assert.deepEqual(requests.at(-1).when,when);
  button('Approve schedule').click();
  await until(() => content().includes('No duplicate was created'));
  assert.equal(requests.filter(r => r.action === 'createSchedule').length,1);
  button('Back to editor').click();
  await until(() => button('Review run'));
  assert.equal(requests.filter(r => r.action === 'run').length,0);
});

test('lost schedule response keeps inspection available, never retries and verifies previous queued result by ID and slot', async t => {
  const prior = run(2,'scheduled');
  const queued = {...retained,state:'queued',slot:prior.schedule.slot,run:prior.run};
  let evidence = 'mismatch';
  const {button,doc,content,change,input,requests} = await scheduling(t,r => {
    if (r.action === 'prepareSchedule') return previewSchedule(r);
    if (r.action === 'createSchedule') return Promise.reject(Error('sensitive payload'));
    if (r.action === 'schedules') return ok({items:[queued]});
    if (r.action === 'schedule') return ok({item:{...queued,state:'active'}});
  },() => {
    if (evidence === 'refused') return {ok:false, json:async () => ({error:'private diagnostics'})};
    if (evidence === 'empty') return ok(page([]));
    return ok(page([{...prior,schedule:evidence === 'mismatch' ? {...prior.schedule,id:id(1)} : prior.schedule}]));
  });
  change('.sc-form select','swamp');
  await input('Time zone','America/Toronto');
  button('Review schedule').click();
  await until(() => button('Approve schedule'));
  button('Approve schedule').click();
  await until(() => content().includes('Schedule creation unconfirmed'));
  assert.doesNotMatch(content(),/sensitive payload/);
  assert.equal(button('Approve schedule'),undefined);
  button('Back to library').click();
  await until(() => button('Manage schedules'));
  assert.equal(button('Open visual editor').disabled,true);
  button('Manage schedules').click();
  await until(() => doc.querySelector('.sc-history button'));
  assert.equal(doc.querySelector('.sc-detail'),null);
  doc.querySelector('.sc-history button').click();
  await until(() => button('Open verified report'));
  assert.equal(button('Review removal'),undefined);
  assert.match(content(),/earlier attempt/);
  assert.match(content(),/Previous slot/);
  button('Open verified report').click();
  await until(() => content().includes('Could not verify the scheduled report'));
  assert.equal(doc.querySelector('.ws-report'),null);
  evidence = 'empty';
  button('Open verified report').click();
  await until(() => content().includes('No exact match'));
  assert.equal(doc.querySelector('.ws-report'),null);
  evidence = 'refused';
  button('Open verified report').click();
  await until(() => content().includes('Could not verify the scheduled report'));
  assert.doesNotMatch(content(),/No exact match|private diagnostics/);
  evidence = 'ok';
  button('Refresh selected').click();
  // Wait for React to render the refreshed status. The fetch spy records the
  // request synchronously, before the reply has re-enabled the report action.
  await until(() => doc.querySelector('.sc-detail .sc-status')?.dataset.state === 'active' &&
    !doc.querySelector('.sc-manager fieldset').disabled);
  assert.deepEqual(requests.at(-1),{action:'schedule',id:retained.id});
  button('Open verified report').click();
  await until(() => doc.querySelector('.ws-report'));
  assert.match(doc.querySelector('.ws-report').textContent,new RegExp(prior.gait_commit));
  assert.equal(requests.filter(r => r.action === 'createSchedule').length,1);
});

test('schedule management refuses duplicates and stale removal, hides diagnostics and uses the exact selected record', async t => {
  const first = {...retained,id:id(900),engine:'native'};
  let list = [first,first];
  const {button,doc,content,requests} = await editor(t, {runtime:scheduleRuntime,intercept:r => {
    if (r.action === 'schedules') return ok({items:list});
    if (r.action === 'prepareRemove') return ok({ticket:runTicket,item:{...retained,state:'running'}});
  }});
  button('Back to library').click();
  await until(() => button('Manage schedules'));
  button('Manage schedules').click();
  await until(() => content().includes('Could not verify schedules'));
  assert.equal(button('Review removal'),undefined);
  list = [first,retained];
  button('Refresh schedules').click();
  await until(() => doc.querySelectorAll('.sc-history button').length === 2);
  doc.querySelectorAll('.sc-history button')[1].click();
  await until(() => doc.querySelector('.sc-detail')?.textContent.includes(retained.id));
  button('Review removal').click();
  await until(() => content().includes('gateway job changed'));
  assert.equal(button('Approve removal'),undefined);
  assert.deepEqual(requests.at(-1),{action:'prepareRemove',id:retained.id,definition:retained.definition});
});

test('refresh pins the exact schedule and never transfers the selection when it disappears', async t => {
  const first = {...retained,id:id(900),engine:'native'};
  let list = [first,retained];
  const {button,doc,content} = await editor(t, {runtime:scheduleRuntime,intercept:r =>
    r.action === 'schedules' && ok({items:list})});
  button('Back to library').click();
  await until(() => button('Manage schedules'));
  button('Manage schedules').click();
  await until(() => doc.querySelectorAll('.sc-history button').length === 2);
  doc.querySelectorAll('.sc-history button')[1].click();
  await until(() => doc.querySelector('.sc-detail')?.textContent.includes(retained.id));
  list = [{...retained,state:'disabled',next:null},first];
  button('Refresh schedules').click();
  await until(() => doc.querySelector('.sc-detail')?.textContent.includes('disabled'));
  assert.ok(doc.querySelector('.sc-detail').textContent.includes(retained.id));
  list = [first];
  button('Refresh schedules').click();
  await until(() => content().includes('Selection cleared'));
  assert.equal(button('Review removal'),undefined);
  assert.equal(doc.querySelector('.sc-history button').getAttribute('aria-pressed'),'false');
  button('Refresh schedules').click();
  await until(() => !content().includes('Selection cleared') && doc.querySelector('.sc-history button'));
  assert.equal(doc.querySelector('.sc-detail'),null);
});

test('disabled scheduling reports setup guidance and never offers an immediate run fallback', async t => {
  const {button,content,requests} = await scheduling(t,r => r.action === 'prepareSchedule' &&
    {ok:false,json:async()=>({error:'disabled',info:'sensitive payload'})});
  button('Review schedule').click();
  await until(() => content().includes('Scheduling is disabled'));
  assert.doesNotMatch(content(),/sensitive payload/);
  assert.equal(button('Review run'),undefined);
  assert.deepEqual(requests.map(r => r.action),['catalog','load','prepareSchedule']);
});
