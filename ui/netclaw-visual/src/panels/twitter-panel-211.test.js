// Spec 211 / Appendix C #30: malformed Twitter envelopes are dropped without
// poisoning the panel, and later valid updates still render.
import test from 'node:test';
import assert from 'node:assert/strict';
import { JSDOM } from 'jsdom';

const dom = new JSDOM('<!doctype html><body></body>');
globalThis.window = dom.window;
globalThis.document = dom.window.document;
globalThis.WebSocket ??= { OPEN: 1 };
const { TwitterPanel } = await import('./TwitterPanel.js');

function panel() {
  const p = new TwitterPanel(null);
  document.body.append(p.render());
  p.activeTab = 'mentions';
  return p;
}

test('non-object or missing payloads are ignored, not thrown', () => {
  const p = panel();
  for (const frame of ['not json', 'null', '42', '{"type":"twitter_mention"}',
    '{"type":"twitter_mention","payload":null}', '{"type":"twitter_mention","payload":[1]}',
    '{"type":"twitter_update","payload":"x"}', '{"type":"unknown","payload":{}}']) {
    assert.doesNotThrow(() => p.handleSocketMessage(frame));
  }
  assert.equal(p.mentions.length, 0);
  assert.equal(p.tweets.length, 0);
});

test('a mention without text does not break later renders', () => {
  const p = panel();
  p.handleSocketMessage(JSON.stringify({ type: 'twitter_mention', payload: { id: '1', author_handle: 'a' } }));
  p.handleSocketMessage(JSON.stringify({ type: 'twitter_mention', payload: { id: '2', author_handle: 'b', text: 'hello <b>x</b>' } }));
  assert.equal(p.mentions.length, 2);
  assert.match(p.element.textContent, /hello <b>x<\/b>/);
  p.handleSocketMessage(JSON.stringify({ type: 'twitter_update', payload: { id: '3' } }));
  assert.equal(p.tweets[0].content, '');
});

test('a handler fault is reported, not swallowed silently', (t) => {
  const p = panel();
  const warn = t.mock.method(console, 'warn', () => {});
  t.mock.method(p, 'renderMentions', () => { throw new Error('synthetic render fault'); });
  p.handleSocketMessage(JSON.stringify({ type: 'twitter_mention', payload: { id: '9', text: 't' } }));
  assert.equal(warn.mock.callCount(), 1);
});
