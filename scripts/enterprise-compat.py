#!/usr/bin/env python3
"""Enterprise compatibility tooling (spec 236, issue #472). Standard library only.

  validate  check the qualification registry and the budget policy
  matrix    coverage matrix of every configured MCP server, skill and capability
  preview   read-only migration preview of an existing installation

Nothing here grants access or changes enforcement; the signed protected contract stays
authoritative. `preview` never writes a file.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATES = ('SUPPORTED', 'PARTIALLY_SUPPORTED', 'NOT_IMPLEMENTED', 'NOT_QUALIFIED', 'NOT_VERIFIED', 'NOT_APPLICABLE')
EVIDENCE_REQUIRED = ('SUPPORTED', 'PARTIALLY_SUPPORTED')
ENTRY_FIELDS = {'id', 'type', 'state', 'execution_path', 'permissions', 'runtime_compat', 'evidence', 'restrictions'}
BUDGET_KEYS = ('max_model_calls', 'max_input_tokens', 'max_output_tokens', 'max_tool_calls',
               'max_wall_seconds', 'max_output_bytes', 'max_devices')


def load(root, rel):
    return json.loads((root / rel).read_text())


def validate_registry(registry, root=ROOT):
    errors, seen = [], set()
    if registry.get('schema_version') != 1:
        errors.append('registry: schema_version must be 1')
    for entry in registry.get('entries', []):
        name = entry.get('id', '?')
        if set(entry) != ENTRY_FIELDS:
            errors.append(f'{name}: fields must be exactly {sorted(ENTRY_FIELDS)}')
            continue
        if name in seen:
            errors.append(f'{name}: duplicate id')
        seen.add(name)
        if entry['state'] not in STATES:
            errors.append(f'{name}: unknown state {entry["state"]!r}')
        if entry['state'] in EVIDENCE_REQUIRED and not entry['evidence']:
            errors.append(f'{name}: {entry["state"]} needs evidence')
        if not isinstance(entry['evidence'], list):
            errors.append(f'{name}: evidence must be a list')
            continue
        for ref in entry['evidence']:
            target = (root / ref).resolve()
            if not target.is_relative_to(root.resolve()) or not target.exists():
                errors.append(f'{name}: evidence not found: {ref}')
    return errors


def validate_budgets(policy):
    errors = []
    if policy.get('enforced') is not False:
        errors.append('budgets: enforced must be false until the protected contract consumes this policy')
    for section in ('ceilings', 'default'):
        if set(policy.get(section, {})) != set(BUDGET_KEYS):
            errors.append(f'budgets.{section}: keys must be exactly {list(BUDGET_KEYS)}')
            return errors
    for key in BUDGET_KEYS:
        ceiling, value = policy['ceilings'][key], policy['default'][key]
        if type(ceiling) is not int or type(value) is not int or not 0 < value <= ceiling:
            errors.append(f'budgets.default.{key}: must be an integer in 1..{ceiling}')
    return errors


def check_budget(requested, policy):
    """Return the keys of `requested` that are missing, non-integer or above the ceiling."""
    return [k for k in BUDGET_KEYS
            if type(requested.get(k)) is not int or not 0 < requested[k] <= policy['ceilings'][k]]


def configured_servers(path):
    data = json.loads(Path(path).read_text())
    servers = data.get('mcpServers') or data.get('mcp', {}).get('servers') or {}
    return sorted(servers)


def skill_names(skills_dir):
    skills_dir = Path(skills_dir)
    return sorted(p.name for p in skills_dir.iterdir() if p.is_dir()) if skills_dir.is_dir() else []


def _row(kind, name, entry=None):
    if entry is None:
        return {'id': f"{'mcp' if kind == 'mcp-server' else kind}:{name}", 'type': kind, 'state': 'NOT_QUALIFIED', 'execution_path': '',
                'evidence': [], 'restrictions': 'Not covered by any enterprise execution path.', 'configured': True}
    return {**entry, 'configured': True}


def build_matrix(servers, skills, registry):
    by_id = {e['id']: e for e in registry['entries']}
    rows = [{**e, 'configured': e['type'] in ('runtime', 'model-provider', 'capability', 'authentication')}
            for e in registry['entries'] if e['type'] != 'mcp-server']
    configured = set()
    for name in servers:
        key = f'mcp:{name}'
        configured.add(key)
        rows.append(_row('mcp-server', name, by_id.get(key)))
    for entry in registry['entries']:
        if entry['type'] == 'mcp-server' and entry['id'] not in configured:
            rows.append({**entry, 'configured': False})
    rows.extend(_row('skill', name) for name in skills)
    return rows


def summarize(rows):
    counts = {state: 0 for state in STATES}
    for row in rows:
        counts[row['state']] += 1
    return counts


def to_markdown(rows):
    lines = ['| Component | Type | State | Configured | Execution path | Restrictions |', '|---|---|---|---|---|---|']
    for row in rows:
        lines.append('| {id} | {type} | {state} | {c} | {p} | {r} |'.format(
            id=row['id'], type=row['type'], state=row['state'], c='yes' if row['configured'] else 'no',
            p=row['execution_path'] or '-', r=row['restrictions'] or '-'))
    return '\n'.join(lines)


def preview(runtime_config, registry, skills_dir=None):
    """Read-only. Returns a report; touches no file."""
    path = Path(runtime_config)
    servers = configured_servers(path)
    skills = skill_names(skills_dir) if skills_dir else []
    rows = build_matrix(servers, skills, registry)
    blocking = [r['id'] for r in rows if r['configured'] and r['state'] in ('NOT_QUALIFIED', 'NOT_IMPLEMENTED', 'NOT_VERIFIED')]
    return {'runtime_config': str(path), 'mcp_servers': len(servers), 'skills': len(skills),
            'summary': summarize(rows), 'not_covered': blocking, 'files_written': 0,
            'notes': ['Preview only. Nothing was changed, re-signed or enrolled.',
                      'Rows listed in not_covered have no enterprise execution path today; the interactive installation keeps working.',
                      'Credentials, memory data and audit history are neither read nor moved by this preview.']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('validate', 'matrix', 'preview'))
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--config', type=Path, help='openclaw.json to read (default: <root>/config/openclaw.json; preview: ~/.openclaw/openclaw.json)')
    parser.add_argument('--skills', type=Path, help='skills directory (default: <root>/workspace/skills)')
    parser.add_argument('--format', choices=('json', 'markdown'), default='markdown')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    registry = load(root, 'config/enterprise-qualifications.json')
    errors = validate_registry(registry, root) + validate_budgets(load(root, 'config/enterprise-budgets.json'))
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    if args.command == 'validate':
        print(f'registry: {len(registry["entries"])} entries valid; budget policy valid')
        return 0
    if args.command == 'preview':
        config = args.config or Path.home() / '.openclaw/openclaw.json'
        skills = args.skills or Path.home() / '.openclaw/workspace/skills'
        if not config.is_file():
            print(f'no installation config at {config}', file=sys.stderr)
            return 1
        print(json.dumps(preview(config, registry, skills), indent=2))
        return 0
    rows = build_matrix(configured_servers(args.config or root / 'config/openclaw.json'),
                        skill_names(args.skills or root / 'workspace/skills'), registry)
    print(json.dumps({'summary': summarize(rows), 'rows': rows}, indent=2) if args.format == 'json' else to_markdown(rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
