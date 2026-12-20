#!/usr/bin/env python3
"""Enterprise compatibility tooling (spec 236, issue #472). Standard library only.

  validate  check the qualification registry and the budget policy (--require-signed --pubkey PEM
            also verifies the operator signature)
  keygen    create an operator P-256 signing key pair (needs `cryptography`)
  sign      sign the registry with the operator key, writing a detached signature file
  matrix    coverage matrix of every configured MCP server, skill and capability
  preview   read-only migration preview of an existing installation

Nothing here grants access or changes enforcement; the signed protected contract stays
authoritative. `preview` never writes a file.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Load only the adjacent helper. Preview must not create a bytecode cache or import from an operator's home.
_inventory = runpy.run_path(str(ROOT / 'scripts/lib/enterprise_inventory.py'))
Inventory = _inventory['Inventory']
discover = _inventory['discover']
STATES = ('SUPPORTED', 'PARTIALLY_SUPPORTED', 'NOT_IMPLEMENTED', 'NOT_QUALIFIED', 'NOT_VERIFIED', 'NOT_APPLICABLE')
EVIDENCE_REQUIRED = ('SUPPORTED', 'PARTIALLY_SUPPORTED')
ENTRY_FIELDS = {'id', 'type', 'state', 'execution_path', 'permissions', 'runtime_compat', 'evidence', 'restrictions'}
SIG_FILE = 'config/enterprise-qualifications.sig.json'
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


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def _crypto():
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        raise SystemExit('signing needs the "cryptography" package')
    return hashes, serialization, ec, InvalidSignature


def key_id(public_key):
    _, serialization, _, _ = _crypto()
    der = public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(der).hexdigest()


def keygen(out_dir):
    hashes, serialization, ec, _ = _crypto()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    priv, pub = out / 'enterprise-qualifications.key.pem', out / 'enterprise-qualifications.pub.pem'
    fd = os.open(priv, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    return priv, pub


def sign_registry(registry, private_pem):
    hashes, serialization, ec, _ = _crypto()
    key = serialization.load_pem_private_key(Path(private_pem).read_bytes(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != 'secp256r1':
        raise ValueError('operator key must be P-256')
    body = canonical(registry)
    return {'schema': 'netclaw.enterprise-qualifications.signature.v1', 'alg': 'ecdsa-p256-sha256',
            'key_id': key_id(key.public_key()), 'registry_sha256': hashlib.sha256(body).hexdigest(),
            'signature': base64.b64encode(key.sign(body, ec.ECDSA(hashes.SHA256()))).decode()}


def verify_signature(registry, signature, public_pem):
    """Return a list of errors. The key is the operator-pinned public key, never one from the signature file."""
    hashes, serialization, ec, InvalidSignature = _crypto()
    try:
        pub = serialization.load_pem_public_key(Path(public_pem).read_bytes())
        if not isinstance(pub, ec.EllipticCurvePublicKey) or pub.curve.name != 'secp256r1':
            return ['signature: pinned public key must be P-256']
        if signature.get('alg') != 'ecdsa-p256-sha256' or signature.get('schema') != 'netclaw.enterprise-qualifications.signature.v1':
            return ['signature: unsupported algorithm or schema']
        if signature.get('key_id') != key_id(pub):
            return ['signature: signed by a different key than the pinned one']
        body = canonical(registry)
        if signature.get('registry_sha256') != hashlib.sha256(body).hexdigest():
            return ['signature: registry changed since it was signed']
        pub.verify(base64.b64decode(signature['signature'], validate=True), body, ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError, KeyError, TypeError, OSError):
        return ['signature: invalid or unreadable']
    return []


def validate_budgets(policy):
    errors = []
    if policy.get('enforced') is not False:
        errors.append('budgets: enforced must be false because v3 uses the ceilings and a grant-specific budget')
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
    result = Inventory()
    result.config(_inventory['read_object'](path), Path(path).absolute().parent)
    return sorted(key[4:] for key in result.components if key.startswith('mcp:'))


def skill_names(skills_dir):
    result = Inventory()
    result.add_root(skills_dir, 'skills')
    result.scan()
    return sorted(key[6:] for key in result.components if key.startswith('skill:'))


def rows_for(result, registry):
    """Keep the reviewed combination separate from installation and caller claims."""
    by_id = {e['id']: e for e in registry['entries']}
    rows = []
    for key in sorted(by_id.keys() | result.components.keys()):
        observed = result.components.get(key, {})
        sources = observed.get('sources', [])
        definition = by_id.get(key) or {
            'id': key, 'type': _inventory['KINDS'][key.partition(':')[0]],
            'state': 'NOT_QUALIFIED', 'execution_path': '', 'evidence': [],
            'permissions': '', 'runtime_compat': '', 'restrictions': 'No reviewed enterprise path recorded.'}
        refs = definition['evidence']
        rows.append({**definition, 'configured': bool(sources), 'sources': sources,
                     'used': observed.get('used'), 'authorized': observed.get('authorized'),
                     'operations': observed.get('operations', []),
                     'operation_coverage': 'NOT_VERIFIED' if observed.get('operations') else None,
                     'regression_tests': [ref for ref in refs if ref.startswith('tests/')],
                     'qualification_records': [ref for ref in refs if ref.startswith('specs/')]})
    return rows


def build_matrix(servers, skills, registry):
    result = Inventory()
    for name in servers:
        result.observe('mcp', name, 'servers')
    for name in skills:
        result.observe('skill', name, 'skills')
    return rows_for(result, registry)


def summarize(rows):
    counts = {state: 0 for state in STATES}
    for row in rows:
        counts[row['state']] += 1
    return counts


def _cell(value):
    if value is None:
        return 'unknown'
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    if isinstance(value, list):
        value = ', '.join(value)
    return (value or '-').replace('|', r'\|').replace('\n', ' ').replace('<', '&lt;').replace('>', '&gt;')


def to_markdown(rows):
    columns = ('Component', 'Type', 'State', 'Configured', 'Used', 'Authorized', 'Sources', 'Operations', 'Operation state',
               'Execution path', 'Permissions', 'Runtime and model', 'Restrictions', 'Evidence')
    lines = ['| ' + ' | '.join(columns) + ' |', '| ' + ' | '.join(['---'] * len(columns)) + ' |']
    for row in rows:
        sources = [s['source'] + (' ' + s['transport'] if 'transport' in s else '') +
                   (' (disabled)' if s.get('disabled') else '') for s in row['sources']]
        cells = (row['id'], row['type'], row['state'], row['configured'], row['used'], row['authorized'],
                 sources, row['operations'], row['operation_coverage'] or '-', row['execution_path'], row['permissions'], row['runtime_compat'],
                 row['restrictions'], row['evidence'])
        lines.append('| ' + ' | '.join(map(_cell, cells)) + ' |')
    return '\n'.join(lines)


def preview(runtime_config, registry, skills_dir=None, **options):
    """Read only the requested metadata. Never load credentials referenced by these inputs."""
    result = discover(runtime_config, skills_dir, **options)
    rows = rows_for(result, registry)
    configured = [row for row in rows if row['configured']]
    relevant = [r for r in rows if r['configured'] or r['used'] or r['authorized'] or r['operations']]
    blocking = [r['id'] for r in relevant if r['state'] not in ('SUPPORTED', 'PARTIALLY_SUPPORTED')]
    return {
        'mcp_servers': sum(r['type'] == 'mcp-server' for r in configured),
        'mcp_instances': sum(len(r['sources']) for r in configured if r['type'] == 'mcp-server'),
        'skills': sum(r['type'] == 'skill' for r in configured),
        'summary': summarize(rows), 'configured_summary': summarize(configured), 'not_covered': blocking,
        'partial': [r['id'] for r in relevant if r['state'] == 'PARTIALLY_SUPPORTED'],
        'unverified_operations': {r['id']: r['operations'] for r in relevant if r['operations']},
        'inventory_complete': not result.warnings, 'warnings': result.warnings, 'files_written': 0,
        'notes': [
            'Coverage describes reviewed combinations. Instance identity, requested operations and access still require review.',
            'Used and authorized are operator assertions. Unknown means no assertion. This report grants no permissions.',
            'Completeness applies only to the supplied sources and recognized fields. No external references were loaded.'],
        'rows': rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('validate', 'matrix', 'preview', 'keygen', 'sign'))
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--config', type=Path, help='openclaw.json to read (default: <root>/config/openclaw.json; preview: ~/.openclaw/openclaw.json)')
    parser.add_argument('--skills', type=Path, action='append', help='additional skills directory (repeatable)')
    parser.add_argument('--workspace', type=Path, action='append', help='additional trusted workspace (repeatable)')
    parser.add_argument('--profile', type=Path, action='append', help='protected runtime metadata (repeatable)')
    parser.add_argument('--inventory', type=Path, help='component declarations, including used and authorized flags')
    parser.add_argument('--format', choices=('json', 'markdown'), help='default JSON for preview, Markdown for matrix')
    parser.add_argument('--require-signed', action='store_true')
    parser.add_argument('--pubkey', type=Path, help='operator public key PEM pinned for signature checks')
    parser.add_argument('--key', type=Path, help='operator private key PEM (sign)')
    parser.add_argument('--out', type=Path, help='directory for keygen output')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    registry = load(root, 'config/enterprise-qualifications.json')
    errors = validate_registry(registry, root) + validate_budgets(load(root, 'config/enterprise-budgets.json'))
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    if args.command == 'keygen':
        priv, pub = keygen(args.out or Path.cwd())
        print(f'wrote {priv} (keep private) and {pub} (pin this)')
        return 0
    if args.command == 'sign':
        if not args.key:
            print('sign needs --key', file=sys.stderr)
            return 1
        (root / SIG_FILE).write_text(json.dumps(sign_registry(registry, args.key), indent=2) + '\n')
        print(f'wrote {SIG_FILE}')
        return 0
    if args.require_signed:
        if not args.pubkey:
            print('signature: --pubkey and a signature file are required', file=sys.stderr)
            return 1
        try:
            signature = _inventory['read_object'](root / SIG_FILE)
        except (OSError, ValueError, RecursionError):
            print('signature: invalid or unreadable', file=sys.stderr)
            return 1
        problems = verify_signature(registry, signature, args.pubkey)
        if problems:
            print('\n'.join(problems), file=sys.stderr)
            return 1
    if args.command == 'validate':
        print(f'registry: {len(registry["entries"])} entries valid; budget policy valid')
        return 0
    template = root / 'config/openclaw.json'
    config = args.config or (template if args.command == 'matrix' else Path.home() / '.openclaw/openclaw.json')
    shipped = config.absolute() == template
    try:
        report = preview(config, registry, args.skills, workspaces=args.workspace, inventory=args.inventory,
                         profiles=args.profile, shipped_root=root if shipped else None)
    except (OSError, ValueError, RecursionError):
        print('Inventory input is missing, unreadable, unsafe, oversized or invalid. Check the supplied paths and JSON.',
              file=sys.stderr)
        return 1
    if (args.format or ('json' if args.command == 'preview' else 'markdown')) == 'json':
        print(json.dumps(report, indent=2))
    else:
        print('\n\n'.join(report['notes']))
        print(f"\n{report['mcp_instances']} MCP instances, {report['skills']} skill IDs, "
              f"{len(report['not_covered'])} uncovered, {len(report['partial'])} partial.")
        for warning in report['warnings']:
            print(f"- Incomplete inventory at {warning['source']} ({warning['code']})")
        print('\n' + to_markdown(report['rows']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
