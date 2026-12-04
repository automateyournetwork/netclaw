"""Qualify R19 authority and approved content through nine disposable local named Border HTTP servers."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack
from types import SimpleNamespace

import httpx

SRC = Path(__file__).resolve().parents[3]
FIXTURE = SRC / 'labs/ha/personal_memory'
sys.path[:0] = [str(FIXTURE), str(SRC), str(SRC / 'mcp-servers/protocol-mcp')]
from cluster import Cohort, Identity, archive_voters, read, spawn, until
from qualify import Exercise, bridge, capture, record
from bgp.federation.protected_owner import write_private
from bgp.federation.team_knowledge import handle, item


class TeamIdentity(Identity):
    def configure(self, directory, cohort):
        self.services = []
        cfg = read(cohort.directory / 'profile0.json')
        roster = sorted([[r['id'], r['location'], r['spkiSha256']] for r in cfg['nodes']])
        encoded = json.dumps(
            [cohort.ns, cfg['cohortId'], sorted(cfg['approvedLocations']), roster], separators=(',', ':')
        )
        placement = hashlib.sha256(encoded.encode()).hexdigest()
        for i, node in enumerate(self.nodes):
            state = directory / f'authority-{i}'
            write_private(
                state / 'team-knowledge.json',
                {'schema': 1, 'collection': 'knowledge:team', 'placement': placement},
            )
            self.services.append(
                SimpleNamespace(
                    owner=node,
                    role='border',
                    open_lab=False,
                    named_state_dir=state,
                    identity={'installation_id': node.installation_id},
                )
            )
        first = self.nodes[0]
        first_a = first.authenticate('owner', self.passwords['owner'])['cookie']
        first.resource_policy(first_a, {'action': 'seed', 'revision': 0})
        engineer = first.authenticate('engineer', self.passwords['engineer'])['principal']['subject']
        rules = []
        for name, role, actions in [
            ('engineer', 'Engineer', ['read', 'prepare']),
            ('reviewer', 'Approver', ['approve']),
            ('reader', 'Viewer', ['read']),
            ('foreign', 'Viewer', ['read']),
        ]:
            if name != 'engineer':
                self.passwords[name] = secrets.token_urlsafe(32)
                subject = first.administer(
                    first_a, 'add', name=name, display='Same Name', password=self.passwords[name]
                )['subject']
            else:
                subject = engineer
            scope = {
                'integration': ['knowledge:foreign' if name == 'foreign' else 'knowledge:team'],
                'other': '*',
            }
            rules.append(
                {
                    'subject': {'account': subject},
                    'role': role,
                    'actions': actions,
                    'scope': scope,
                    'effect': 'allow',
                    'from_ms': 0,
                    'until_ms': 2**53 - 1,
                }
            )
        first.resource_policy(first_a, {'action': 'replace', 'revision': 1, 'bindings': rules})
        for name in ('engineer', 'reviewer'):
            first.attest_person(first_a, name, str(uuid.uuid4()))
        self.renew()

    def rpc(self, i, method, params):
        if method == 'owner.team_knowledge':
            self.renew()
            return handle(self.services[i], params)
        return super().rpc(i, method, params)


class Matrix(Exercise):
    def __init__(self, stack, root, args):
        self.root, self.args, self.observations = root, args, {}
        self.groups, self.rows, self.all_ports, self.cohorts = [], [], [], []
        self.clock(int(time.time() * 1000))
        for g in range(3):
            ident = TeamIdentity(stack, root / f'identity{g}', args.etcd, f'R19-local-{g}')
            private = Cohort(stack, root / f'sql{g}', args.rqlited, ident)
            team = Cohort(stack, root / f'team{g}', args.rqlited, ident)
            ident.renew()
            ident.configure(root / f'identity{g}', team)
            self.groups.append(ident)
            self.cohorts.append(team)
            self.all_ports.extend(ident.ports + private.ports + team.ports)
            for i, node in enumerate(ident.manifest.nodes):
                self.rows.append(
                    {
                        'origin': node['endpoints']['https'],
                        'installationId': node['installation_id'],
                        'cluster': dict(
                            **ident.manifest.audience,
                            anchor_key_id=ident.manifest.anchor_key_id,
                            manifest_revision=ident.manifest.revision,
                        ),
                        'cohortFile': str(private.directory / f'profile{i}.json'),
                        'teamKnowledge': {
                            'cohortFile': str(team.directory / f'profile{i}.json'),
                            'python': sys.executable,
                            'modelDirectory': str(args.model),
                        },
                    }
                )
            print('Prepared signed group', g, flush=True)
        token = secrets.token_urlsafe(32)
        port = stack.enter_context(bridge(self.groups, token, root))
        self.all_ports.append(port)
        record(
            root / 'ingresses.json',
            {'nodes': self.rows, 'bridgeKey': token, 'identityURL': f'http://127.0.0.1:{port}/identity'},
        )
        children = [
            spawn(stack, [args.node, FIXTURE / 'borders.mjs', SRC, root, str(i)], root / f'ingress-{i}.log')
            for i in range(9)
        ]

        def ready():
            assert all(child.poll() is None for child in children)
            return [read(root / f'listener-{i}.json') for i in range(9)]

        self.ports = until(ready)
        self.all_ports.extend(self.ports)
        self.http = stack.enter_context(httpx.Client(timeout=50, trust_env=False))
        self.accounts = [
            {name: self.login(i, name) for name in ('engineer', 'reviewer', 'reader', 'foreign')}
            for i in range(9)
        ]
        self.event(
            'topology',
            {
                'distinct_http_processes': len({c.pid for c in children}),
                'signed_groups': 3,
                'etcd_voters': 9,
                'personal_rqlite_voters': 9,
                'separate_team_rqlite_voters': 9,
                'named_http_sessions': 36,
            },
        )

    def action(self, i, person, action, **req):
        return self.request(i, self.accounts[i][person], dict(action=action, **req))

    def run(self):
        records = []
        for g in range(3):
            author, reviewer, reader = [3 * g + i for i in range(3)]
            owner = self.accounts[author]['engineer']
            conv, _ = capture(self.request, author, owner, 'conversation')
            secret = 'Synthetic unreleased personal remark ' + secrets.token_hex(8)
            capture(
                self.request,
                author,
                owner,
                'message',
                'Resolved synthetic optics issue. ' + secret,
                conv['id'],
            )
            src = self.action(author, 'engineer', 'memory_list')['memories'][0]
            entry = {
                'kind': 'procedure',
                'title': f'Optical troubleshooting group {g}',
                'summary': 'Historical optical link finding.',
                'recommendation': 'Inspect the synthetic optic',
                'technologies': ['fiber'],
                'profile': '',
                'confidence': 'medium',
                'supersedes': None,
            }
            source = {'entry': entry, 'memoryId': src['id'], 'memoryRevision': src['revision']}
            preview = self.action(author, 'engineer', 'knowledge_preview', **source)
            ref = {k: preview[k] for k in ('id', 'digest')}
            assert self.action(reader, 'reader', 'knowledge_search', query='')['entries'] == []
            assert self.action(author, 'engineer', 'knowledge_confirm', **source, **ref)['state'] == 'pending'
            assert self.action(reader, 'reader', 'knowledge_search', query='')['entries'] == []
            assert self.action(author, 'engineer', 'knowledge_inbox')['entries'] == []
            pending = self.action(reviewer, 'reviewer', 'knowledge_inbox')['entries']
            assert len(pending) == 1 and pending[0]['digest'] == ref['digest']
            assert (
                self.action(reviewer, 'reviewer', 'knowledge_decide', **ref, decision='approve')['state']
                == 'approved'
            )
            for i in range(3 * g, 3 * g + 3):
                hits = self.action(i, 'reader', 'knowledge_search', query='fiber troubleshooting')['entries']
                assert (
                    len(hits) == 1 and hits[0]['digest'] == ref['digest'] and secret not in json.dumps(hits)
                )
                assert hits[0]['reviewer'] == self.accounts[reviewer]['reviewer']['subject']
                assert self.action(i, 'foreign', 'knowledge_search', query='')['entries'] == []
            assert self.action(reader, 'reader', 'knowledge_verify', **ref)['verified'] is False
            records.append((ref, secret))
            self.event(
                f'group-{g}',
                {
                    'submitted': 1,
                    'independently_approved': 1,
                    'permitted_ingresses': 3,
                    'denied_scope_ingresses': 3,
                    'history_without_current_evidence': 'no remedy',
                    'ref': ref,
                },
            )
        for border in range(9):
            foreign = self.accounts[(border + 3) % 9]['reader']
            refused = self.request(
                border, foreign, dict(action='knowledge_search', query=''), expect=(401, 403)
            )
            assert refused['code'] in ('invalid_session', 'csrf_refused')
        self.event('foreign-sessions', {'foreign_group_sessions_refused': 9})

        # Stop only processes created by this campaign. Exercise the team cohort separately from identity.
        team = self.cohorts[0]
        leader = team.leader(0)
        team.stop(leader)
        live = [i for i in range(3) if i != leader]
        until(lambda: team.leader(live[0]))
        assert len(self.action(live[0], 'reader', 'knowledge_search', query='')['entries']) == 1
        team.stop(live[1])
        denied = self.request(
            live[0], self.accounts[live[0]]['reader'], dict(action='knowledge_search', query=''), expect=503
        )
        assert 'entries' not in denied
        team.start(live[1])
        until(lambda: team.leader(live[0]))
        team.start(leader)
        until(team.roster)
        recovery = []

        def admitted_after_rejoin():
            response = self.request(
                leader,
                self.accounts[leader]['reader'],
                dict(action='knowledge_search', query=''),
                expect=(200, 503),
                full=True,
            )
            recovery.append(response.status_code)
            assert response.status_code == 200 and len(response.json()['entries']) == 1

        until(admitted_after_rejoin, timeout=50)
        self.event(
            'loss-and-rejoin',
            {
                'majority_read': True,
                'minority_status': 503,
                'restored_voters': 3,
                'post_rejoin_http_statuses': recovery,
            },
        )

        receipts = []
        for g, cohort in enumerate(self.cohorts):
            for i in range(3):
                rows = cohort.local(
                    i, 'SELECT digest, document, length(embedding) FROM nc_team_knowledge ORDER BY digest'
                )
                assert len(rows) == 1 and rows[0][0] == records[g][0]['digest'] and rows[0][2] > 0
                assert all(secret not in rows[0][1] for _, secret in records)
                pointer = self.groups[g].nodes[i].authority.store.read(item(records[g][0]['id']))[0]
                assert pointer['state'] == 'approved' and pointer['digest'] == rows[0][0]
                assert 'Historical optical link finding' not in json.dumps(pointer)
                receipts.append(
                    {
                        'group': g,
                        'voter': i,
                        'local_documents': len(rows),
                        'unique_own_digest': rows[0][0],
                        'r17_pointer_state': pointer['state'],
                    }
                )
        self.event('voters', receipts)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    for name in ('etcd', 'rqlited', 'node', 'model', 'evidence-parent'):
        args.add_argument('--' + name, type=Path, required=True)
    options = args.parse_args()
    if not __debug__:
        raise ValueError('Qualification requires Python assertions')
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(prefix='r19-nine-', dir=options.evidence_parent))
    source_files = [
        'mcp-servers/protocol-mcp/bgp/federation/' + f
        for f in (
            'team_knowledge.py',
            'named_review_store.py',
            'team_knowledge_facts.py',
            'protected_service.py',
        )
    ]
    source_files += [
        'ui/netclaw-visual/src/hud-server/' + f
        for f in (
            'team-knowledge.js',
            'team-embedding.js',
            'private-workspace.js',
            'protected-operations.js',
            'protected-server.js',
            'workspace-cohort.js',
        )
    ]
    source_files += [
        'scripts/team-knowledge-embed.py',
        'labs/ha/team_knowledge/qualify.py',
        'labs/ha/personal_memory/borders.mjs',
    ]
    record(
        root / 'source.json', {f: hashlib.sha256((SRC / f).read_bytes()).hexdigest() for f in source_files}
    )
    print('Private run', root, flush=True)
    campaign = None
    try:
        with ExitStack() as stack:
            campaign = Matrix(stack, root, options)
            campaign.run()
    finally:
        if campaign:
            for port in campaign.all_ports:
                with socket.socket() as sock:
                    sock.settimeout(0.3)
                    assert sock.connect_ex(('127.0.0.1', port)) != 0
            record(
                root / 'retired.json',
                {'closed_owned_ports': len(set(campaign.all_ports)), 'closed_ingresses': 9},
            )
            archive_voters(root, [root / f'team{g}' / f'raft{i}' for g in range(3) for i in range(3)])
    print('Completed and retired', root, flush=True)


if __name__ == '__main__':
    main()
