"""Spec 209 T057/T058: R20A campaign tooling with fake cloud CLIs (no real cloud call is made).

Covers run identity, labels/tags and expiry, the plan, the R20A_GO gate, the $20 projected
ledger stop, run-scoped deletion, verified-zero teardown with sanitized receipts, the DNS
name guard and the watchdog.
"""
import importlib.util
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
LAB = REPO / 'labs/cloud/r20a'


def load(name):
    spec = importlib.util.spec_from_file_location('t_' + name, LAB / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


teardown = load('teardown')
watchdog = load('watchdog')
clouds, dns, campaign = teardown.clouds, teardown.dns, teardown.campaign

FAKE = """#!{python}
import json, os, sys
name = os.path.basename(sys.argv[0])
argv = [name] + sys.argv[1:]
with open(os.environ['FAKE_LOG'], 'a') as f:
    f.write(json.dumps(argv) + '\\n')
responses = json.load(open(os.environ['FAKE_RESPONSES']))
line = ' '.join(argv)
best = max((k for k in responses if line.startswith(k)), key=len, default=None)
if best is None:
    print('{{}}' if name == 'aws' else '[]')
else:
    value = responses[best]
    if isinstance(value, dict) and '__exit__' in value:
        sys.exit(value['__exit__'])
    print(json.dumps(value))
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    for name in ('gcloud', 'az', 'aws'):
        path = bin_dir / name
        path.write_text(FAKE.format(python=sys.executable))
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    log, responses = tmp_path / 'log.jsonl', tmp_path / 'responses.json'
    responses.write_text('{}')
    monkeypatch.setenv('PATH', f'{bin_dir}{os.pathsep}{os.environ["PATH"]}')
    monkeypatch.setenv('FAKE_LOG', str(log))
    monkeypatch.setenv('FAKE_RESPONSES', str(responses))
    monkeypatch.setenv('R20A_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('R20A_GCP_PROJECT', 'fixture-project')
    monkeypatch.delenv('R20A_GO', raising=False)

    class Env:
        home = tmp_path / 'home'

        def respond(self, mapping):
            responses.write_text(json.dumps(mapping))

        def calls(self):
            return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

        def creates(self):
            return [c for c in self.calls() if any(w in c for w in ('create', 'run-instances', 'create-load-balancer'))]
    return Env()


def new_run(window='W1', hours=None):
    return campaign.init_run(window, hours)['run_id']


# ---------------------------------------------------------------- identity, labels, plan

def test_run_identity_prefix_and_labels(env):
    run = new_run()
    assert campaign.RUN_RE.match(run) and campaign.prefix(run) == 'r20a-' + run[-4:]
    data = campaign.load_run(run)
    assert oct(os.stat(env.home / run).st_mode)[-3:] == '700'
    assert oct(os.stat(env.home / run / 'run.json').st_mode)[-3:] == '600'
    labels = campaign.gcp_labels(run, data['deadline_epoch'])
    for pair in labels.split(','):
        key, value = pair.split('=')
        assert re.fullmatch(r'[a-z][a-z0-9_-]{0,62}', key) and re.fullmatch(r'[a-z0-9_-]{0,63}', value), pair
    assert labels.startswith('roadmap=r20a,run-id=' + run + ',expiry=')
    assert campaign.tags(run, data['deadline_epoch'])['roadmap'] == 'R20A'
    spec = campaign.aws_tag_spec('instance', run, data['deadline_epoch'])
    assert spec.startswith('ResourceType=instance,Tags=[{Key=roadmap,Value=R20A},{Key=run-id,Value=' + run)
    with pytest.raises(ValueError):
        campaign.check_run('r20a-bad')
    # The deadline is the window plus one hour of grace by default.
    assert abs(data['deadline_epoch'] - data['created_epoch'] - 4 * 3600) < 1


def test_plan_covers_every_live_cell_and_stays_under_the_stop():
    p = campaign.plan()
    assert sum(w['live_cells'] for w in p['windows'].values()) == 34
    for cloud, t in p['totals'].items():
        assert t['within_stop'] and t['with_rerun_allowance_usd'] < 20, cloud
        assert 0.5 < t['campaign_usd'] < 2.5, cloud          # research-cloud.md: about $1 per cloud
    assert p['deferred'] == ['T4d'] and not p['windows']['W0']['billable']
    assert {'r20a-aws-az-3', 'r20a-mc-az', 'kc-r20a'} <= campaign.ALL_HOSTS
    assert set(p['windows']['W1']['clouds']) == {'gcp', 'aws'} and 'azure' in p['windows']['W2']['clouds']


def test_plan_cli_exit_and_hosts(capsys):
    assert campaign.main(['plan']) == 0
    assert 'with 3× reruns' in capsys.readouterr().out
    assert campaign.main(['hosts', 'T4b']) == 0
    assert 'r20a-az-mr-3.lobsternet.automateyournetwork.com' in capsys.readouterr().out


# ------------------------------------------------------------------------------- the gate

def test_billable_windows_need_their_exact_go(env, monkeypatch):
    with pytest.raises(campaign.GateError):
        campaign.require_go('W1')
    monkeypatch.setenv('R20A_GO', 'W2')
    with pytest.raises(campaign.GateError):
        campaign.require_go('W1')
    monkeypatch.setenv('R20A_GO', 'W1')
    campaign.require_go('W1')
    monkeypatch.delenv('R20A_GO')
    campaign.require_go('W0')          # local, $0: no gate
    assert campaign.main(['gate', 'W1']) == 3


@pytest.mark.parametrize('cloud', ['gcp', 'azure', 'aws'])
def test_up_and_lb_without_go_create_nothing(env, cloud):
    run = new_run()
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    p = campaign.prefix(run)
    assert clouds.main([cloud, 'up', '--run', run, '--name', f'{p}-b1', '--region', 'r', '--zone', 'z',
                        '--ssh-key', str(key)]) == 3
    assert clouds.main([cloud, 'lb', '--run', run, '--cell', 'T3a', '--region', 'r', '--zone', 'z',
                        '--member', f'{p}-b1', '--allow', '198.51.100.7/32']) == 3
    assert env.creates() == []


@pytest.mark.parametrize('cloud,marker', [('gcp', 'budgets'), ('azure', 'put'), ('aws', 'create-budget')])
def test_budget_create_reaches_the_cloud(env, monkeypatch, cloud, marker):
    # W1 (2026-12-07): `budget create` printed {"created": true} and never called the cloud.
    monkeypatch.setenv('R20A_GO', 'W2')
    monkeypatch.setenv('R20A_GCP_BILLING_ACCOUNT', '000000-000000-000000')
    monkeypatch.setenv('R20A_ALERT_EMAIL', 'alerts@example.invalid')
    env.respond({'az account show': 'sub-fixture', 'aws sts get-caller-identity': {'Account': '000000000000'}})
    assert clouds.main([cloud, 'budget', 'create']) == 0
    assert any(marker in call and ('create' in call or 'put' in call or 'create-budget' in call) for call in env.calls())
    monkeypatch.delenv('R20A_GO')
    before = len(env.calls())
    assert clouds.main([cloud, 'budget', 'create']) == 3
    assert len(env.calls()) == before


def test_gcp_budget_uses_the_billing_accounts_currency(env, monkeypatch):
    monkeypatch.setenv('R20A_GO', 'W2')
    monkeypatch.setenv('R20A_GCP_BILLING_ACCOUNT', '000000-000000-000000')
    env.respond({'gcloud billing accounts describe': {'currencyCode': 'CAD'}})
    assert clouds.main(['gcp', 'budget', 'create']) == 0
    create = [c for c in env.calls() if 'create' in c and 'budgets' in c][0]
    assert '--budget-amount=34CAD' in create


def test_a_run_for_another_window_or_past_its_deadline_is_refused(env, monkeypatch):
    run = new_run('W1')
    monkeypatch.setenv('R20A_GO', 'W2')
    with pytest.raises(campaign.GateError):
        clouds.gated(run)
    monkeypatch.setenv('R20A_GO', 'W1')
    path = env.home / run / 'run.json'
    data = json.loads(path.read_text())
    data['deadline_epoch'] = time.time() - 1
    path.write_text(json.dumps(data))
    with pytest.raises(campaign.GateError, match='expired'):
        clouds.gated(run)


def test_names_outside_the_run_prefix_are_refused(env, monkeypatch):
    run = new_run()
    monkeypatch.setenv('R20A_GO', 'W1')
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    assert clouds.main(['gcp', 'up', '--run', run, '--name', 'production-vm', '--region', 'r', '--zone', 'z',
                        '--ssh-key', str(key)]) == 3
    assert env.creates() == []


# ----------------------------------------------------------- creates carry tags and expiry

def test_gcp_up_and_lb_carry_labels_expiry_and_the_research_shape(env, monkeypatch):
    run = new_run()
    monkeypatch.setenv('R20A_GO', 'W1')
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    p = campaign.prefix(run)
    env.respond({'gcloud compute addresses describe': {'address': '203.0.113.9'}})
    assert clouds.main(['gcp', 'up', '--run', run, '--name', f'{p}-b1', '--region', 'us-central1',
                        '--zone', 'us-central1-a', '--ssh-key', str(key)]) == 0
    create = next(c for c in env.calls() if c[2:4] == ['instances', 'create'])
    assert '--instance-termination-action=DELETE' in create and any(a.startswith('--max-run-duration=') for a in create)
    assert create[create.index('--labels') + 1].startswith(f'roadmap=r20a,run-id={run},expiry=')
    assert create[create.index('--network') + 1] == 'default'
    assert clouds.main(['gcp', 'lb', '--run', run, '--cell', 'T3a', '--region', 'us-central1', '--zone', 'us-central1-a',
                        '--member', f'{p}-b1', '--allow', '198.51.100.7/32']) == 0
    calls = [' '.join(c) for c in env.calls()]
    backend = next(c for c in calls if 'backend-services create' in c)
    assert '--load-balancing-scheme=EXTERNAL' in backend and '--protocol=TCP' in backend
    assert '--session-affinity=CLIENT_IP' in backend
    fw = next(c for c in calls if 'firewall-rules create' in c)
    assert '35.191.0.0/16' in fw and '209.85.152.0/22' in fw and '198.51.100.7/32' in fw and 'tcp:443' in fw
    assert any('forwarding-rules create' in c and '--ports=443' in c for c in calls)
    assert any('health-checks create tcp' in c and '--port 443' in c for c in calls)


def test_azure_up_and_lb_carry_tags_auto_shutdown_and_source_ip(env, monkeypatch):
    run = new_run()
    monkeypatch.setenv('R20A_GO', 'W1')
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    p = campaign.prefix(run)
    assert clouds.main(['azure', 'up', '--run', run, '--name', f'{p}-b1', '--region', 'eastus2',
                        '--ssh-key', str(key)]) == 0
    calls = env.calls()
    group = next(c for c in calls if c[1:3] == ['group', 'create'])
    vm = next(c for c in calls if c[1:3] == ['vm', 'create'])
    for argv in (group, vm):
        assert 'roadmap=R20A' in argv and f'run-id={run}' in argv and any(a.startswith('expiry=') for a in argv)
    assert next(c for c in calls if c[1:3] == ['vm', 'auto-shutdown'])
    assert clouds.main(['azure', 'lb', '--run', run, '--cell', 'T3b', '--region', 'eastus2',
                        '--member', f'{p}-b1', '--allow', '198.51.100.7/32']) == 0
    rule = next(' '.join(c) for c in env.calls() if c[1:5] == ['network', 'lb', 'rule', 'create'])
    assert '--load-distribution SourceIP' in rule and '--disable-outbound-snat true' in rule and '--floating-ip false' in rule
    lb = next(c for c in env.calls() if c[1:4] == ['network', 'lb', 'create'])
    assert '--sku' in lb and lb[lb.index('--sku') + 1] == 'Standard' and 'roadmap=R20A' in lb
    # The health probe's service tag and the allow list are separate rules: Azure refuses them mixed.
    rules = [c for c in env.calls() if c[1:5] == ['network', 'nsg', 'rule', 'create']]
    sources = [c[c.index('--source-address-prefixes') + 1:c.index('--destination-port-ranges')] for c in rules]
    assert sources == [['198.51.100.7/32'], ['AzureLoadBalancer']]


def test_azure_group_is_created_once_and_vms_go_to_other_regions(env, monkeypatch):
    run = new_run('W2')
    monkeypatch.setenv('R20A_GO', 'W2')
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    env.respond({'az group exists': True})
    assert clouds.main(['azure', 'up', '--run', run, '--name', f'{campaign.prefix(run)}-b2', '--region', 'centralus',
                        '--ssh-key', str(key)]) == 0
    assert not [c for c in env.calls() if c[1:3] == ['group', 'create']]
    vm = next(c for c in env.calls() if c[1:3] == ['vm', 'create'])
    assert vm[vm.index('-l') + 1] == 'centralus'
    # The shutdown schedule lives in the VM's region, not the group's.
    stop = next(c for c in env.calls() if c[1:3] == ['vm', 'auto-shutdown'])
    assert stop[stop.index('--location') + 1] == 'centralus'


FAMILY = {'Standard_B2s': 'standardBSFamily', 'Standard_B2als_v2': 'standardBasv2Family',
          'Standard_D2als_v7': 'StandardDalsv7Family', 'Standard_D2s_v7': 'StandardDsv7Family',
          'Standard_B2pls_v2': 'standardBplsv2Family'}


@pytest.mark.parametrize('usable,zero,size,nvme', [
    ([], (), 'Standard_B2s', False),
    (['Standard_B2s', 'Standard_D2als_v7'], (), 'Standard_B2s', False),
    (['Standard_D2s_v7', 'Standard_D2als_v7', 'Standard_B2pls_v2'], (), 'Standard_D2als_v7', True),
    # Offered but no quota (centralus 2026-12-08: standardBasv2Family limit 0): skip to the next size.
    (['Standard_B2als_v2', 'Standard_D2als_v7'], ('standardBasv2Family',), 'Standard_D2als_v7', True)])
def test_azure_takes_the_smallest_size_the_subscription_may_use(env, monkeypatch, usable, zero, size, nvme):
    run = new_run('W2')
    monkeypatch.setenv('R20A_GO', 'W2')
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    usage = [{'name': {'value': f}, 'currentValue': 0, 'limit': 0 if f in zero else 10} for f in FAMILY.values()]
    env.respond({'az vm list-skus': [{'name': n, 'family': FAMILY[n]} for n in usable], 'az vm list-usage': usage}
                if usable else {})
    assert clouds.main(['azure', 'up', '--run', run, '--name', f'{campaign.prefix(run)}-b1', '--region', 'canadacentral',
                        '--ssh-key', str(key)]) == 0
    vm = next(c for c in env.calls() if c[1:3] == ['vm', 'create'])
    assert vm[vm.index('--size') + 1] == size and ('NVMe' in vm) is nvme


def test_aws_up_terminates_at_the_deadline_and_lb_is_sticky(env, monkeypatch):
    run = new_run()
    monkeypatch.setenv('R20A_GO', 'W1')
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    p = campaign.prefix(run)
    env.respond({
        'aws ssm get-parameter': {'Parameter': {'Value': 'ami-fixture'}},
        'aws ec2 describe-vpcs': {'Vpcs': [{'VpcId': 'vpc-fixture'}]},
        'aws ec2 describe-subnets': {'Subnets': [{'SubnetId': 'subnet-a'}]},
        'aws ec2 describe-security-groups': {'SecurityGroups': []},
        'aws ec2 create-security-group': {'GroupId': 'sg-fixture'},
        'aws ec2 run-instances': {'Instances': [{'InstanceId': 'i-fixture'}]},
        'aws ec2 describe-instances': {'Reservations': [{'Instances': [
            {'InstanceId': 'i-fixture', 'SubnetId': 'subnet-a', 'Tags': [{'Key': 'Name', 'Value': f'{p}-b1'}]}]}]},
        'aws elbv2 create-target-group': {'TargetGroups': [{'TargetGroupArn': 'tg-fixture'}]},
        'aws elbv2 create-load-balancer': {'LoadBalancers': [{'LoadBalancerArn': 'lb-fixture', 'DNSName': 'nlb.example'}]},
    })
    assert clouds.main(['aws', 'up', '--run', run, '--name', f'{p}-b1', '--region', 'us-east-2',
                        '--zone', 'us-east-2a', '--ssh-key', str(key)]) == 0
    ri = next(c for c in env.calls() if c[1:3] == ['ec2', 'run-instances'])
    assert ri[ri.index('--instance-initiated-shutdown-behavior') + 1] == 'terminate'
    assert re.search(r'shutdown, -h, "\+\d+"', ri[ri.index('--user-data') + 1])
    specs = [ri[i + 1] for i, a in enumerate(ri) if a == '--tag-specifications'] + ri[ri.index('--tag-specifications') + 2:][:2]
    assert all('{Key=roadmap,Value=R20A}' in s and f'{{Key=run-id,Value={run}}}' in s for s in specs)
    assert clouds.main(['aws', 'lb', '--run', run, '--cell', 'T3c', '--region', 'us-east-2',
                        '--member', f'{p}-b1', '--allow', '198.51.100.7/32']) == 0
    calls = [' '.join(c) for c in env.calls()]
    assert any('stickiness.type,Value=source_ip' in c for c in calls)
    assert any('create-load-balancer' in c and '--type network' in c and '--scheme internet-facing' in c for c in calls)
    assert any('create-target-group' in c and '--protocol TCP' in c and '--health-check-protocol TCP' in c for c in calls)
    assert any('authorize-security-group-ingress' in c and '--source-group sg-fixture' in c for c in calls)


# ----------------------------------------------------------------------------- the ledger

def test_reserve_opens_ledger_entries_and_stops_at_twenty_projected(env, monkeypatch):
    run = new_run('W1')
    with pytest.raises(campaign.GateError):
        campaign.reserve(run, 'gcp')                     # no R20A_GO
    monkeypatch.setenv('R20A_GO', 'W1')
    total = campaign.reserve(run, 'gcp')
    ledger = json.loads(campaign.ledger_path('gcp').read_text())
    assert 0.5 < total < 1.5 and {e['resource'] for e in ledger['entries']} >= {'gcp-vm', 'gcp-lb_rule'}
    assert oct(os.stat(campaign.ledger_path('gcp')).st_mode)[-3:] == '600'
    with pytest.raises(campaign.GateError):
        campaign.reserve(run, 'azure')                   # nothing planned for Azure in W1
    # $19.50 already spent on AWS: the window's $0.66 crosses the $20 stop.
    path = campaign.ledger_path('aws')
    path.write_text(json.dumps({'ceiling_usd': 25, 'pause_usd': 15, 'approved_over_pause': True,
                                'entries': [{'phase': 'earlier', 'resource': 'x', 'fixed_usd': 19.5,
                                             'started_at': 0, 'stopped_at': 0}]}))
    with pytest.raises(campaign.GateError, match='stop'):
        campaign.reserve(run, 'aws')
    campaign.release(run, 'gcp')
    ledger = json.loads(campaign.ledger_path('gcp').read_text())
    assert all(e['stopped_at'] is not None for e in ledger['entries'])


# ------------------------------------------------------------------- run-scoped deletion

def test_gcp_down_deletes_only_this_runs_objects(env):
    run = new_run()
    p = campaign.prefix(run)
    env.respond({
        'gcloud compute instances list': [
            {'name': f'{p}-b1', 'zone': 'zones/us-central1-a', 'labels': {'roadmap': 'r20a', 'run-id': run}},
            {'name': 'r20a-ffff-b1', 'zone': 'zones/us-central1-a', 'labels': {'roadmap': 'r20a', 'run-id': 'r20a-20990101-ffff'}},
            {'name': 'prod-db', 'zone': 'zones/us-central1-a', 'labels': {}}],
        'gcloud compute firewall-rules list': [{'name': f'{p}-t3a-fw'}, {'name': 'default-allow-ssh'}],
    })
    assert clouds.main(['gcp', 'down', '--run', run]) == 0
    deleted = [c[c.index('delete') + 1] for c in env.calls() if 'delete' in c]
    assert sorted(deleted) == sorted([f'{p}-b1', f'{p}-t3a-fw'])


def test_azure_down_deletes_only_the_runs_group(env):
    run = new_run()
    env.respond({'az group list': [{'name': f'rg-{campaign.prefix(run)}', 'tags': {'roadmap': 'R20A', 'run-id': run}},
                                   {'name': 'rg-other', 'tags': {'roadmap': 'R20A', 'run-id': 'r20a-20990101-ffff'}}]})
    assert clouds.main(['azure', 'down', '--run', run]) == 0
    deletes = [c for c in env.calls() if c[1:3] == ['group', 'delete']]
    assert [c[c.index('-n') + 1] for c in deletes] == [f'rg-{campaign.prefix(run)}']


def test_azure_down_refuses_a_tagged_group_with_another_name(env):
    run = new_run()
    env.respond({'az group list': [{'name': 'rg-impostor', 'tags': {'roadmap': 'R20A', 'run-id': run}}]})
    assert clouds.main(['azure', 'down', '--run', run]) == 3
    assert not [c for c in env.calls() if 'delete' in c]


# ------------------------------------------------------------------ teardown and receipts

def fake_surfaces(monkeypatch, entra_counts, signed=True, dns_records=0):
    monkeypatch.setattr(teardown, 'signed_in', lambda s: signed if s != 'dns' else True)
    monkeypatch.setattr(teardown, 'entra', lambda cmd: (0, dict(entra_counts)))
    monkeypatch.setattr(teardown, 'local_inventory', lambda scope_run=None: {'processes': 0, 'containers': 0, 'watchdogs': 1})
    monkeypatch.setattr(teardown, 'gcp_project', lambda: 'fixture-project')

    class FakeDns:
        def records(self):
            return {f'r20a-gcp.lobsternet{i}': ('A', '203.0.113.1') for i in range(dns_records)}
    monkeypatch.setattr(teardown.dns, 'client', lambda: FakeDns())


def test_inventory_reports_entra_as_expected_present_and_writes_a_sanitized_receipt(env, monkeypatch, capsys):
    run = new_run()
    fake_surfaces(monkeypatch, {'applications': 1, 'servicePrincipals': 1, 'groups': 202, 'users': 3})
    assert teardown.main(['--inventory', '--run', run]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out['verified_zero'] and out['surfaces']['entra']['expected_present']
    receipt = (env.home / run / 'teardown-receipt.json').read_text()
    assert oct(os.stat(env.home / run / 'teardown-receipt.json').st_mode)[-3:] == '600'
    assert not re.search(r'@|arn:|subscriptions/|fixture-project|[0-9a-f]{8}-[0-9a-f]{4}-', receipt)
    # With --verify-zero the Entra objects are a failure.
    assert teardown.main(['--inventory', '--run', run, '--verify-zero']) == 1


def test_any_remaining_resource_or_unsigned_surface_is_not_zero(env, monkeypatch):
    run = new_run()
    fake_surfaces(monkeypatch, {'applications': 0})
    env.respond({'aws ec2 describe-instances': {'Reservations': [{'Instances': [{'InstanceId': 'i-1'}]}]}})
    assert teardown.main(['--inventory', '--run', run, '--no-receipt']) == 1
    env.respond({})
    assert teardown.main(['--inventory', '--run', run, '--no-receipt']) == 0
    fake_surfaces(monkeypatch, {'applications': 0}, signed=False)
    assert teardown.main(['--inventory', '--run', run, '--no-receipt']) == 1


def test_apply_with_entra_calls_entra_purge_never_a_reimplementation(env, monkeypatch):
    run = new_run()
    fake_surfaces(monkeypatch, {'applications': 0, 'servicePrincipals': 0, 'groups': 0, 'users': 0})
    seen = []
    monkeypatch.setattr(teardown, 'entra', lambda cmd: (seen.append(cmd), (0, {'applications': 0}))[1])
    monkeypatch.setattr(teardown, 'stop_local', lambda scope_run=None: seen.append(('local', scope_run)))
    assert teardown.main(['--apply', '--run', run, '--wait', '0']) == 0
    assert 'purge' not in seen                                         # Entra is campaign-wide
    assert teardown.main(['--apply', '--run', run, '--entra', '--wait', '0']) == 0
    assert seen.count('purge') == 1 and ('local', run) in seen          # local stop is scoped to the run


# ----------------------------------------------------------------------------------- DNS

class FakeGoDaddy:
    def __init__(self, records):
        self.store, self.calls = dict(records), []

    def records(self):
        return {k: v for k, v in self.store.items() if dns.is_r20a(k)}

    def put(self, name, kind, target):
        self.calls.append(('PUT', name, kind))
        self.store[name] = (kind, target)
        return 200

    def delete(self, name, kind):
        self.calls.append(('DELETE', name, kind))
        self.store.pop(name, None)
        return 204


def test_dns_touches_only_r20a_names_and_writes_need_go(monkeypatch):
    with pytest.raises(dns.DnsError):
        dns.parse(['www=203.0.113.1'])
    wanted = dns.parse(['r20a-gcp=203.0.113.1', 'r20a-aws=nlb-1.elb.us-east-2.amazonaws.com'])
    assert wanted['r20a-aws.lobsternet'][0] == 'CNAME'
    c = FakeGoDaddy({'www': ('A', '192.0.2.1'), 'r20a-gcp.lobsternet': ('A', '192.0.2.2')})
    monkeypatch.delenv('R20A_GO', raising=False)
    with pytest.raises(dns.DnsError):
        dns.apply(wanted, c, out=lambda *_: None)
    monkeypatch.setenv('R20A_GO', 'W1')
    dns.apply(wanted, c, out=lambda *_: None)
    assert c.store['r20a-gcp.lobsternet'] == ('A', '203.0.113.1')
    assert dns.delete_all(c, out=lambda *_: None) == {} and c.store == {'www': ('A', '192.0.2.1')}


def test_local_processes_match_only_this_checkout(tmp_path, monkeypatch):
    other = '/elsewhere/.claude/worktrees/agent-x/labs/cloud/r20a/edge.mjs'
    mine = str(LAB / 'edge.mjs')
    lines = ['101 node ' + other, '102 node ' + mine,
             '103 java -cp /home/u/.local/share/netclaw/r20a-keycloak/dist/lib/x.jar', '104 vim notes']
    data = tmp_path / 'ps.out'
    data.write_text('\n'.join(lines) + '\n')
    ps = tmp_path / 'ps'
    ps.write_text(f'#!/bin/sh\ncat {data}\n')
    ps.chmod(0o755)
    monkeypatch.setenv('PATH', f'{tmp_path}{os.pathsep}{os.environ["PATH"]}')
    assert sorted(pid for pid, _ in teardown.local_processes()) == [102, 103]


def test_local_processes_find_a_runs_components_started_from_another_checkout(tmp_path, monkeypatch):
    # A Border started by site.py from an agent worktree carries no run path in its arguments; its
    # pid file under the run directory identifies it. Another run's processes are left alone.
    home = tmp_path / 'home'
    monkeypatch.setenv('R20A_HOME', str(home))
    run, other_run = 'r20a-20261209-aaaa', 'r20a-20261209-bbbb'
    (home / run / 't2/node0/run').mkdir(parents=True)
    (home / run / 't2/node0/run/border.pid').write_text('201')
    (home / run / 't2/node0/run/stale.pid').write_text('204')
    (home / other_run / 't2/node0/run').mkdir(parents=True)
    (home / other_run / 't2/node0/run/border.pid').write_text('203')
    wt = '/elsewhere/.claude/worktrees/agent-x'
    lines = [f'201 python3 {wt}/mcp-servers/protocol-mcp/bgp-daemon-v2.py',
             f'202 etcd --data-dir {home}/{run}/t2/node0/data/identity',
             f'203 python3 {wt}/mcp-servers/protocol-mcp/bgp-daemon-v2.py',
             '204 vim notes',
             f'205 rqlited {home}/{other_run}/t2/node0/data/workspace']
    data = tmp_path / 'ps.out'
    data.write_text('\n'.join(lines) + '\n')
    ps = tmp_path / 'ps'
    ps.write_text(f'#!/bin/sh\ncat {data}\n')
    ps.chmod(0o755)
    monkeypatch.setenv('PATH', f'{tmp_path}{os.pathsep}{os.environ["PATH"]}')
    lines.append('206 java -cp /home/u/.local/share/netclaw/r20a-keycloak/dist/lib/x.jar')
    lines.append(f'207 node {LAB}/edge.mjs --config {home}/{other_run}/t1/node0/edge.json')
    data.write_text('\n'.join(lines) + '\n')
    assert sorted(pid for pid, _ in teardown.local_processes(run)) == [201, 202]
    assert sorted(pid for pid, _ in teardown.local_processes()) == [201, 202, 203, 205, 206, 207]


def test_run_scoped_stop_leaves_the_campaign_keycloak_running(monkeypatch):
    calls = []
    monkeypatch.setattr(teardown, 'quiet', lambda argv, timeout=60: calls.append(argv) or 0)
    monkeypatch.setattr(teardown, 'local_processes', lambda scope_run=None: [])
    teardown.stop_local('r20a-20261209-aaaa')
    assert calls == []
    teardown.stop_local()
    assert any('kc.sh' in ' '.join(a) for a in calls)


# ------------------------------------------------------------------------------ watchdog

def test_watchdog_waits_then_tears_down_once(env):
    run = new_run('W1', hours=1)
    manifest = env.home / run / 'run.json'
    calls = []
    assert watchdog.tick(manifest, teardown=lambda a: calls.append(a) or 0) == 'waiting' and not calls
    later = time.time() + 2 * 3600
    assert watchdog.tick(manifest, now=later, teardown=lambda a: calls.append(a) or 1) == 'retry'
    assert watchdog.tick(manifest, now=later, teardown=lambda a: calls.append(a) or 0) == 'torn-down'
    assert watchdog.tick(manifest, now=later, teardown=lambda a: calls.append(a) or 0) == 'done'
    assert len(calls) == 2 and calls[0][:3] == ['--apply', '--run', run] and 'entra' not in calls[0][-3]


def test_gcp_down_deletes_the_runs_network_last_and_up_uses_it(env, monkeypatch):
    # W1 2026-12-07: the project had no VPC at all, so the run brings its own (r20a-<hex4>-net).
    run = new_run()
    p = campaign.prefix(run)
    monkeypatch.setenv('R20A_GO', 'W1')
    monkeypatch.setenv('R20A_GCP_NETWORK', f'{p}-net')
    key = env.home / 'key.pub'
    key.write_text('ssh-ed25519 AAAAfixture')
    assert clouds.main(['gcp', 'up', '--run', run, '--name', f'{p}-b1', '--region', 'us-east1',
                        '--zone', 'us-east1-b', '--ssh-key', str(key)]) == 0
    create = next(c for c in env.calls() if c[2:4] == ['instances', 'create'])
    assert create[create.index('--network') + 1] == f'{p}-net'
    env.respond({
        'gcloud compute instances list': [{'name': f'{p}-b1', 'zone': 'zones/us-east1-b', 'labels': {'roadmap': 'r20a', 'run-id': run}}],
        'gcloud compute firewall-rules list': [{'name': f'{p}-ssh'}],
        'gcloud compute networks list': [{'name': f'{p}-net'}, {'name': 'default'}, {'name': 'r20a-ffff-net'}],
    })
    assert clouds.main(['gcp', 'down', '--run', run]) == 0
    deleted = [c[2:c.index('delete') + 2] for c in env.calls() if 'delete' in c]
    assert [d[-1] for d in deleted] == [f'{p}-b1', f'{p}-ssh', f'{p}-net']
