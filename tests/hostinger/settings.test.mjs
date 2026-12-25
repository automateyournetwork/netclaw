import assert from 'node:assert/strict';
import test from 'node:test';
import { caddyfile, readSettings } from '../../deploy/hostinger/settings.mjs';

const HASH = '$2a$14$' + 'a'.repeat(53);
const PASSWORD = 'long enough password';

test('defaults stay private to the VPS', () => {
  const settings = readSettings({ NETCLAW_DOMAIN: '', NETCLAW_MODEL: '' });
  assert.equal(settings.origin, 'http://localhost:3000');
  assert.equal(settings.model, '');
  const text = caddyfile(settings, '');
  assert.doesNotMatch(text, /basic_auth|header_up Origin/);
});

test('a public domain needs a usable password', () => {
  for (const password of [undefined, '', 'short', 'x'.repeat(73), 'two lines\nof password'])
    assert.throws(() => readSettings({ NETCLAW_DOMAIN: 'a.example.com', NETCLAW_HUD_PASSWORD: password }), /NETCLAW_HUD_PASSWORD/);
  assert.equal(readSettings({ NETCLAW_DOMAIN: 'A.example.com', NETCLAW_HUD_PASSWORD: PASSWORD }).origin, 'https://a.example.com');
});

test('settings cannot inject proxy configuration', () => {
  for (const domain of ['https://a.example.com', 'a.example.com:80', 'a.example.com {', '*.example.com', 'localhost', 'a..com', ':80'])
    assert.throws(() => readSettings({ NETCLAW_DOMAIN: domain, NETCLAW_HUD_PASSWORD: PASSWORD }), /NETCLAW_DOMAIN/);
  assert.throws(() => readSettings({ NETCLAW_HUD_USER: 'a b' }), /NETCLAW_HUD_USER/);
  assert.throws(() => caddyfile(readSettings({ NETCLAW_DOMAIN: 'a.example.com', NETCLAW_HUD_PASSWORD: PASSWORD }), 'bad'), /hashing/);
});

test('public mode requires the password and translates only its own origin', () => {
  const text = caddyfile(readSettings({ NETCLAW_DOMAIN: 'a.example.com', NETCLAW_HUD_PASSWORD: PASSWORD }), HASH);
  const block = text.slice(text.indexOf('\na.example.com {'));
  assert.match(block, /basic_auth \{\n\s+netclaw \$2a\$14\$/);
  assert.ok(block.includes('header_up Origin "^https://a\\.example\\.com$" "http://localhost:3000"'));
  assert.ok(!text.includes(PASSWORD));
});

test('the model follows the provider key unless set explicitly', () => {
  assert.match(readSettings({ ANTHROPIC_API_KEY: 'k' }).model, /^anthropic\//);
  assert.match(readSettings({ OPENROUTER_API_KEY: 'k' }).model, /^openrouter\//);
  assert.equal(readSettings({ ANTHROPIC_API_KEY: 'k', NETCLAW_MODEL: 'openai/x' }).model, 'openai/x');
  assert.throws(() => readSettings({ NETCLAW_MODEL: 'no-provider' }), /NETCLAW_MODEL/);
});
