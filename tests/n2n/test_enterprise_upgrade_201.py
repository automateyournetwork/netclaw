"""Reopen a populated 1.x installation. The historical executor is a fixture."""
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]


def select_source(source):
    os.environ['NETCLAW_171_TEST_SOURCE'] = str(source)
    sys.path[:0] = [str(source/'scripts/lib'), str(source/'mcp-servers/protocol-mcp'),
                    str(source/'tests'), str(ROOT/'tests/n2n')]


def home_id(home):
    return json.loads((home/'netclaw-hud/installation.json').read_bytes())['installationId']


def write(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('x') as stream:
        json.dump(value, stream, sort_keys=True)


def setup_pair(source, root):
    from test_setup_plan import sample_plan
    from setup_deploy import Deployment
    plan = sample_plan(str(root))
    border = plan['claws'][0]
    border.update(id='enterprise', role='border')
    member = copy.deepcopy(border)
    member.update(id='onsite', role='member', runtimeHome=str(root/'onsite'),
                  workspace=str(root/'onsite/workspace'))
    plan.update(shape='risk', claws=[border, member])
    ctx = {'runId': str(uuid.uuid4()), 'planHash': 'b'*64, 'plan': plan,
           'artifactIntent': lambda *_: None}
    for claw in plan['claws']:
        dep = Deployment(source, claw, ctx)
        dep.home({'id': 'home'})
        record = dep.root/'.setup/risk-input.json'
        write(record, {k: ctx[k] for k in ('runId','planHash')} |
              {'schema': 1, 'border': border, 'claw': claw, 'python': sys.executable})
        subprocess.run([sys.executable, str(source/'scripts/setup-federation.py'),
                        'materialize', '--record', str(record)], check=True, capture_output=True)


async def populate(source, root):
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    from bgp.federation import protected_contract as c
    from bgp.federation.authorization import Authorizer
    from bgp.federation.manager import FederationManager
    from bgp.federation.protected_owner import OwnerAuthority
    from bgp.federation.risk import RiskManager
    from protected_support_171 import OperationPair
    setup_pair(source, root)
    border, member = root/'claw', root/'onsite'
    bm, mm = (FederationManager(base_dir=str(h/'n2n')) for h in (border, member))
    try:
        Authorizer(bm).grant('adjacent-enterprise', 'skill', 'subnet-calculator', access_class='read')
        hub, spoke = RiskManager(bm), RiskManager(mm)
        enrollment = hub.get_member('enterprise/onsite')
        # Exercise the release's signing, storage and owner services in the installed
        # homes. The fixture supplies a controlled executor and in-process transport.
        pair = OperationPair(root/'fixture')
        pair.now = int(time.time()*1000)
        def signer(certificate, pem):
            return {'cert_pem': certificate, 'key': load_pem_private_key(pem.encode(), password=None),
                    'key_id': c.key_id(certificate)}
        pair.border_signer = signer(*hub.hub_credential())
        pair.member_signer = signer(spoke.self_cert_pem(), (spoke.keys_dir/'self.key').read_text())
        pair.template['border'].update(installation_id=home_id(border), identity='enterprise/border',
                                       key_id=pair.border_signer['key_id'])
        pair.template['member'].update(installation_id=home_id(member), member_id=enrollment['member_id'],
                                       enrollment_generation=enrollment['enrollment_generation'],
                                       key_id=pair.member_signer['key_id'])
        pair.managers = {'border': bm, 'member': mm}
        pair.owner = OwnerAuthority(border/'netclaw-federation', home_id(border))
        pair.principal = pair.owner.init('R14 historical owner')
        pair.auth = pair.login()
        pair._build()
        review = await pair.prepare(nonce='historical-read')
        await pair.decide(review)
        await pair.drain()
        original = await pair.reconcile(review['operation_id'])
        assert original['state'] == 'completed' and len(pair.effects) == 1
        await pair.border.close()
        await pair.member.close()
        session_id = str(uuid.uuid4())
        history = border/'agents/main/sessions'
        write(history/'sessions.json', {'agent:main:main': {'sessionId': session_id}})
        with (history/(session_id+'.jsonl')).open('x') as stream:
            print(json.dumps({'type':'session','version':3,'id':session_id}),file=stream)
            print(json.dumps({'type':'message','message':{'role':'user','content':'R14 historical read'}}),file=stream)
        write(root/'original.json', {'operation': original['operation_id'], 'session': session_id,
                                    'cookie': pair.session['cookie']})
    finally:
        bm.close()
        mm.close()


def snapshot(root):
    from bgp.federation import protected_contract as c
    from bgp.federation.authorization import Authorizer
    from bgp.federation.manager import FederationManager
    from bgp.federation.protected_owner import OwnerAuthority
    from bgp.federation.protected_store import ProtectedStore
    from bgp.federation.risk import RiskManager
    original = json.loads((root/'original.json').read_bytes())
    border, member = root/'claw', root/'onsite'
    owner = OwnerAuthority(border/'netclaw-federation', home_id(border))
    principal = owner.session(original['cookie'])['principal']
    bm = FederationManager(base_dir=str(border/'n2n'))
    try:
        enrollment = RiskManager(bm).get_member('enterprise/onsite')
        row = ProtectedStore(bm.db_path).get('border', original['operation'])
        effect = ProtectedStore(member/'n2n/federation.db').get('member', original['operation'])
        approval = c.verify(row['approval'], row['trust_snapshot']['border'], c.APPROVAL)
        receipt = c.verify(row['receipt'], row['trust_snapshot']['member'], c.RESULT)
        ack = c.verify(row['ack'], row['trust_snapshot']['border'], c.ACK)
        assert all(v['operation_id'] == original['operation'] for v in (approval, receipt, ack))
        assert ack['receipt_sha256'] == c.digest(c.RESULT, receipt) == row['receipt_digest']
        assert approval['principal'] == principal and effect['effect_finished'] == 1
        assert receipt['member']['key_id'] == enrollment['key_fingerprint']
        assert receipt['member']['enrollment_generation'] == enrollment['enrollment_generation']
        history = border/'agents/main/sessions'
        return {'principal': principal, 'installation': home_id(border),
                'grant': Authorizer(bm).list_grants('adjacent-enterprise'),
                'enrollment': {k: enrollment[k] for k in ('member_id','enrollment_generation','installation_id','scope','key_fingerprint')},
                'history': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in history.iterdir()},
                'operation': original['operation'], 'attempt': ack['attempt_id'], 'receipt': row['receipt_digest'],
                'ack': c.digest(c.ACK, ack), 'effect_finished': effect['effect_finished']}
    finally:
        bm.close()


def test_existing_owner_history_enrollment_grant_and_signed_original(tmp_path):
    prior = Path(os.environ.get('NETCLAW_201_PRIOR_SOURCE', ROOT)).resolve()
    home = tmp_path.resolve()
    for action, source in [('populate', prior), ('before', prior), ('after', ROOT)]:
        proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), action, str(source), str(home)],
                              capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr
    before = json.loads((home/'before.json').read_bytes())
    assert before == json.loads((home/'after.json').read_bytes())
    assert before['grant'][0]['access_class'] == 'read' and len(before['history']) == 2


if __name__ == '__main__':
    action, source_arg, home_arg = sys.argv[1:]
    source, home = Path(source_arg), Path(home_arg)
    os.umask(0o077)
    select_source(source)
    if action == 'populate':
        asyncio.run(populate(source, home))
    elif action in ('before', 'after'):
        write(home/(action+'.json'), snapshot(home))
    else:
        raise ValueError(action)
