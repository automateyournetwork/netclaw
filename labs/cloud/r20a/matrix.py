#!/usr/bin/env python3
"""Spec 209 T057/T066: build the identity × topology × authorization matrix (stdlib only).

Inputs:
  - the canonical cell table in `contracts/matrix-cell.md` (T055a);
  - sanitized receipts `receipts/<topology>__<identity>__<authz>.json` (data-model.md);
  - `receipts/unqualified.json`: {cell: reason} for live-planned cells with no real run
    (missing credentials, a missed sitting, a provider prerequisite from T059a).

Outputs `matrix.md` and `receipts/receipt-index.json`. Exit 1, writing nothing, if:
  - a receipt names a cell that is not in the table, or does not match the schema;
  - a fixture row has no test reference, or a deferred row has no reason;
  - a live-planned cell has neither a passing receipt nor an unqualified reason;
  - a receipt recorded a failed case (a failure is never hidden as unqualified);
  - any receipt or the output contains an identifier, email address or token (FR-011 to FR-015).
A cell is `live` only with a receipt from a real run in which every scheduled case passed.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SPEC = Path(__file__).resolve().parents[3] / 'specs/209-r20a-audit-enterprise-gaps'
STATUSES = ('live', 'fixture', 'deferred')
CASES = ('signin', 'current_user', 'allowed', 'denied')
# aws-instance-direct: the instance's own public IP with the R20A TLS edge, used when the AWS account cannot
# create load balancers (W1 2026-12-07: OperationNotPermitted). The load-balancer part of that cell is not claimed.
INGRESS = ('gcp-passthrough-nlb', 'azure-standard-lb', 'aws-nlb', 'aws-instance-direct', 'loopback')
LOCAL = ('T1', 'T2')
ROW = re.compile(r'^\| `(?P<cell>T[1-5][a-d]?/[a-z]+/[a-z-]+)` \| (?P<planned>[a-z]+) \| (?P<evidence>.+) \|$')
# Sanitization: no GUIDs (tenant, client, object or group IDs), email addresses, JWTs,
# long opaque tokens or cloud account numbers. Placeholders such as <dev-tenant-id> pass.
LEAKS = {
    'guid': re.compile(r'\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b'),
    'email': re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+'),
    'jwt': re.compile(r'\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.'),
    'aws-account': re.compile(r'(?<![0-9A-Za-z.])\d{12}(?![0-9A-Za-z.])'),
    'secret': re.compile(r'\b(?:AKIA|ASIA|ghp_|gho_|github_pat_|xox[bp]-)[A-Za-z0-9_-]{8,}'),
}
RECEIPT_KEYS = {'cell', 'topology', 'identity', 'authz', 'status', 'run_id', 'at', 'observations',
                'border', 'ingress', 'private_archive', 'sha256'}


class MatrixError(Exception):
    pass


def leaks(text, extra=()):
    found = [name for name, pattern in LEAKS.items() if pattern.search(text)]
    found += ['private-denylist' for needle in extra if needle and needle in text][:1]
    return found


def canonical(path):
    cells = {}
    for line in path.read_text().splitlines():
        m = ROW.match(line.strip())
        if not m:
            continue
        cell, planned, evidence = m['cell'], m['planned'], m['evidence'].strip()
        if cell in cells:
            raise MatrixError(f'{cell}: listed twice')
        if planned not in STATUSES:
            raise MatrixError(f'{cell}: unknown planned status {planned}')
        if planned == 'fixture' and 'Test:' not in evidence:
            raise MatrixError(f'{cell}: fixture row without a test reference')
        if planned == 'deferred' and len(evidence) < 10:
            raise MatrixError(f'{cell}: deferred row without a reason')
        cells[cell] = {'planned': planned, 'evidence': evidence,
                       'revocation': planned == 'live' and 'revocation case scheduled' in evidence}
    if not cells:
        raise MatrixError(f'no cells in {path}')
    return cells


def receipt_name(cell):
    return cell.replace('/', '__') + '.json'


def check_receipt(cell, plan, receipt):
    if set(receipt) - {'reason'} != RECEIPT_KEYS:
        raise MatrixError(f'{cell}: receipt keys {sorted(set(receipt) ^ RECEIPT_KEYS)} differ from the schema')
    topology, identity, authz = cell.split('/')
    if (receipt['cell'], receipt['topology'], receipt['identity'], receipt['authz']) != (cell, topology, identity, authz):
        raise MatrixError(f'{cell}: receipt names another cell')
    if receipt['status'] != 'live' or not str(receipt['run_id']).startswith('r20a-'):
        raise MatrixError(f'{cell}: only a live receipt from an r20a run is accepted')
    if receipt['ingress'] not in INGRESS or (receipt['ingress'] == 'loopback') != (topology in LOCAL):
        raise MatrixError(f'{cell}: cloud cells sign in through their load balancer (FR-013)')
    if not str(receipt['private_archive']).startswith('~/.local/share/netclaw/r20a-'):
        raise MatrixError(f'{cell}: the private archive must be under ~/.local/share/netclaw/r20a-*')
    if not re.fullmatch(r'[0-9a-f]{64}', str(receipt['sha256'])):
        raise MatrixError(f'{cell}: sha256 of the private archive is missing')
    cases = {o.get('case'): o for o in receipt['observations']}
    wanted = CASES + (('revocation',) if plan['revocation'] else ())
    missing = [c for c in wanted if c not in cases]
    if missing:
        raise MatrixError(f'{cell}: scheduled cases missing: {missing}')
    failed = [c for c, o in cases.items() if o.get('status') != 'pass']
    if failed:
        raise MatrixError(f'{cell}: failed cases {failed}; a failure is reported, never marked unqualified')
    if plan['revocation'] and not (0 <= cases['revocation'].get('elapsed_ms', -1) <= 330_000):
        raise MatrixError(f'{cell}: revocation exceeded the 330 s bound')


def build(table, receipts, deny=()):
    cells = canonical(table)
    unqualified = {}
    path = receipts / 'unqualified.json'
    if path.exists():
        unqualified = json.loads(path.read_text())
    found = {}
    for file in sorted(receipts.glob('T*__*__*.json')):
        text = file.read_text()
        bad = leaks(text, deny)
        if bad:
            raise MatrixError(f'{file.name}: unsanitized data ({", ".join(bad)})')
        receipt = json.loads(text)
        cell = receipt.get('cell')
        if cell not in cells or file.name != receipt_name(cell):
            raise MatrixError(f'{file.name}: not a canonical cell')
        if cells[cell]['planned'] != 'live':
            raise MatrixError(f'{cell}: receipt for a cell planned as {cells[cell]["planned"]}; update the table first')
        check_receipt(cell, cells[cell], receipt)
        found[cell] = {'receipt': f'receipts/{file.name}', 'run_id': receipt['run_id'], 'at': receipt['at'],
                       'ingress': receipt['ingress'],
                       'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}
    for cell in unqualified:
        if cell not in cells or cells[cell]['planned'] != 'live' or cell in found:
            raise MatrixError(f'{cell}: an unqualified reason is only for a live-planned cell without a receipt')
        if len(str(unqualified[cell])) < 10:
            raise MatrixError(f'{cell}: unqualified without a reason')
    rows = []
    for cell, plan in cells.items():
        if plan['planned'] == 'live':
            if cell in found:
                rows.append({'cell': cell, 'status': 'live', **found[cell]})
            elif cell in unqualified:
                rows.append({'cell': cell, 'status': 'unqualified', 'reason': unqualified[cell]})
            else:
                raise MatrixError(f'{cell}: planned live with no receipt and no unqualified reason')
        else:
            rows.append({'cell': cell, 'status': plan['planned'], 'reason': plan['evidence']})
    return rows


def render(rows):
    counts = {s: sum(r['status'] == s for r in rows) for s in ('live', 'fixture', 'deferred', 'unqualified')}
    lines = ['# Identity × topology × authorization matrix (spec 209 US3)', '',
             ('Generated by `labs/cloud/r20a/matrix.py` from `contracts/matrix-cell.md` and `receipts/`. '
              'Do not edit by hand.'), '',
             'Totals: ' + ', '.join(f'{k} {v}' for k, v in counts.items()) + f' ({len(rows)} cells).', '',
             '| Cell | Status | Evidence or reason |', '|---|---|---|']
    for r in rows:
        evidence = (f'[{r["run_id"]}]({r["receipt"]}) at {r["at"]} via {r["ingress"]}'
                    if r['status'] == 'live' else r['reason'])
        lines.append(f'| `{r["cell"]}` | {r["status"]} | {evidence} |')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--spec', type=Path, default=SPEC)
    p.add_argument('--deny-file', type=Path, help='private list of real identifiers that must not appear')
    p.add_argument('--check', action='store_true', help='validate only; write nothing')
    args = p.parse_args(argv)
    deny = [line.strip() for line in args.deny_file.read_text().splitlines()] if args.deny_file else []
    receipts = args.spec / 'receipts'
    try:
        rows = build(args.spec / 'contracts/matrix-cell.md', receipts, deny)
        text = render(rows)
        index = json.dumps({'schema': 1, 'cells': rows}, indent=1, sort_keys=True) + '\n'
        bad = leaks(text + index, deny)
        if bad:
            raise MatrixError(f'output would contain unsanitized data ({", ".join(bad)})')
    except MatrixError as err:
        print(f'matrix: {err}', file=sys.stderr)
        return 1
    if not args.check:
        receipts.mkdir(exist_ok=True)
        (args.spec / 'matrix.md').write_text(text)
        (receipts / 'receipt-index.json').write_text(index)
    print(json.dumps({s: sum(r['status'] == s for r in rows) for s in ('live', 'fixture', 'deferred', 'unqualified')}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
