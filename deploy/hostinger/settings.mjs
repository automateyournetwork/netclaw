// Validate operator settings and derive the Caddy configuration (spec 314).
export const STATE = '/home/netclaw/.openclaw';
export const HUD_DIST = '/opt/netclaw/ui/netclaw-visual/dist';
const DEFAULT_MODELS = [
  ['ANTHROPIC_API_KEY', 'anthropic/claude-sonnet-5'],
  ['OPENROUTER_API_KEY', 'openrouter/anthropic/claude-sonnet-5.5'],
];

export function readSettings(env = process.env) {
  const value = name => (env[name] ?? '').trim();
  const domain = value('NETCLAW_DOMAIN').toLowerCase();
  const user = value('NETCLAW_HUD_USER') || 'netclaw';
  const password = env.NETCLAW_HUD_PASSWORD ?? '';
  const model = value('NETCLAW_MODEL');
  if (domain && (domain.length > 253 || !/^(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$/.test(domain)))
    throw Error('NETCLAW_DOMAIN must be a bare hostname such as netclaw.example.com (no https://, port or path).');
  if (domain && [...password].length < 12)
    throw Error('NETCLAW_DOMAIN publishes the HUD on the internet. Set NETCLAW_HUD_PASSWORD to at least 12 characters.');
  // bcrypt ignores everything after 72 bytes, so refuse instead of silently truncating.
  if (Buffer.byteLength(password) > 72 || /[\r\n\0]/.test(password))
    throw Error('NETCLAW_HUD_PASSWORD must be one line of at most 72 bytes.');
  if (!/^[A-Za-z0-9._-]{1,64}$/.test(user)) throw Error('NETCLAW_HUD_USER may contain only letters, digits, dots, dashes and underscores.');
  if (model && !/^[A-Za-z0-9._-]+(\/[A-Za-z0-9._:-]+)+$/.test(model)) throw Error('NETCLAW_MODEL must look like provider/model.');
  const fallback = DEFAULT_MODELS.find(([key]) => value(key));
  return { domain, user, password, model: model || fallback?.[1] || '', explicitModel: Boolean(model),
    origin: domain ? `https://${domain}` : 'http://localhost:3000' };
}

const site = (address, extra, proxy) => `${address} {
${extra}
	header {
		X-Content-Type-Options nosniff
		X-Frame-Options SAMEORIGIN
		Referrer-Policy no-referrer
		-Server
	}
	@api path /api /api/* /ws
	handle @api {
		reverse_proxy 127.0.0.1:3001 {
			flush_interval -1
${proxy}
		}
	}
	handle {
		root * ${HUD_DIST}
		file_server
	}
}
`;

/** The HUD trusts only loopback origins. Translate exactly the configured one; the HUD refuses the rest. */
export function caddyfile({ domain, user }, passwordHash) {
  let text = `{
	admin off
	persist_config off
	http_port 8080
	https_port 8443
	log {
		level WARN
	}
}

` + site('http://:3000', '', '\t\t\theader_up Host {http.request.hostport}');
  if (domain) {
    if (!/^\$2[aby]\$\d\d\$[A-Za-z0-9./]{53}$/.test(passwordHash || '')) throw Error('Password hashing failed.');
    text += '\n' + site(domain, `	basic_auth {
		${user} ${passwordHash}
	}
	header Strict-Transport-Security "max-age=31536000"`, `			header_up Host localhost:3000
			header_up Origin "^https://${domain.replaceAll('.', '\\.')}$" "http://localhost:3000"
			header_up -Authorization
			header_down Set-Cookie "SameSite=Strict" "SameSite=Strict; Secure"`);
  }
  return text;
}
