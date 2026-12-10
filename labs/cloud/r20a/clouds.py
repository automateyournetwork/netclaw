#!/usr/bin/env python3
"""Spec 209 T057: per-cloud drivers for the R20A campaign (stdlib only).

  clouds.py <gcp|azure|aws> up       --run R --name N --region R [--zone Z] --ssh-key FILE
  clouds.py <gcp|azure|aws> lb       --run R --cell C --region R [--zone Z] --member N... --allow CIDR...
  clouds.py <gcp|azure|aws> lb-down  --run R --cell C --region R [--zone Z]
  clouds.py <gcp|azure|aws> down     --run R [--region R]...
  clouds.py <gcp|azure|aws> inventory [--run R] [--region R]...
  clouds.py <gcp|azure|aws> budget   check|create

`up`, `lb` and `budget create` are writes: each needs the run's window in R20A_GO
(campaign.require_go), a live run manifest and, for `up`/`lb`, a ledger reservation made
with `campaign.py reserve`. `down`, `lb-down` and `inventory` are never gated: removal and
reads are always allowed. Every resource is named with the run prefix (r20a-<hex4>) and
labelled or tagged roadmap=R20A (GCP r20a), run-id and expiry; VMs carry provider-side
expiry. Project, subscription, account and alert address come from the environment or
private files at run time and are never printed.

Load balancers follow research-cloud.md: TLS stays in NetClaw (L4 passthrough on 443),
client-IP affinity, TCP:443 health checks.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name, path):
    # One instance per name, so every tool shares campaign's classes (GateError) and state.
    import importlib.util
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


campaign = _load('r20a_campaign', HERE / 'campaign.py')

GCP_HEALTH_RANGES = ('35.191.0.0/16', '209.85.152.0/22', '209.85.204.0/22')
UBUNTU_SSM = '/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id'


class CloudError(RuntimeError):
    pass


# Azure sizes, smallest first: 2 vCPU, x64 (the kit's binaries are amd64), at least 4 GB.
AZURE_SIZES = ('Standard_B2s', 'Standard_B2als_v2', 'Standard_B2ls_v2', 'Standard_B2s_v2', 'Standard_D2als_v6',
               'Standard_D2als_v7', 'Standard_D2ls_v7')
# Conservative USD conversion for budget amounts in an account's own currency (cap stays $25 USD).
USD_TO = {'USD': 1.0, 'CAD': 1.37, 'EUR': 0.93, 'GBP': 0.80}


class Runner:
    """Runs a CLI and returns parsed JSON. Errors never echo stdout (it can carry identifiers)."""

    def __init__(self, dry=False, log=None):
        self.dry, self.log = dry, log

    def __call__(self, argv, check=True, parse=True):
        if self.log is not None:
            self.log.append(list(argv))
        if self.dry:
            print('DRY ' + ' '.join(argv))
            return None
        if shutil.which(argv[0]) is None:
            raise CloudError(f'{argv[0]} is not installed')
        res = subprocess.run(argv, capture_output=True, text=True, timeout=900, check=False)
        if check and res.returncode:
            tail = res.stderr.strip().splitlines()[-1:] or ['']
            raise CloudError(f'{" ".join(argv[:4])} … failed ({res.returncode}): {tail[0][:200]}')
        if not parse:
            return res.returncode
        out = res.stdout.strip()
        try:
            return json.loads(out) if out else None
        except json.JSONDecodeError:
            return out


def owned(name, run):
    return str(name).startswith(campaign.prefix(run) + '-') or str(name) == campaign.prefix(run)


def check_name(name, run):
    if not owned(name, run):
        raise CloudError(f'name {name!r} must start with {campaign.prefix(run)}-')
    return name


def gated(run, window_from_manifest=True):
    data = campaign.load_run(run)
    campaign.require_go(data['window'])
    return campaign.require_live_run(run, data['window'])


def private(name, env, run=None):
    """A value from the environment or a private file in the run directory."""
    if os.environ.get(env):
        return os.environ[env]
    if run:
        path = campaign.run_dir(run) / name
        if path.exists():
            return path.read_text().strip()
    raise CloudError(f'set {env} or write {name} in the run directory')


def deadline_hours(data):
    import time
    left = (data['deadline_epoch'] - time.time()) / 3600
    if left <= 0:
        raise CloudError('run expired')
    return max(1, int(left + 0.999))


# ----------------------------------------------------------------------------- GCP

class GCP:
    def __init__(self, runner, project=None, run=None):
        self.r = runner
        self.project = project or private('gcp-project', 'R20A_GCP_PROJECT', run)

    def g(self, *args, check=True):
        return self.r(['gcloud', 'compute', *args, '--project', self.project, '--quiet', '--format=json'], check=check)

    def up(self, run, name, region, zone, ssh_key):
        data = gated(run)
        check_name(name, run)
        labels = campaign.gcp_labels(run, data['deadline_epoch'])
        return self.g('instances', 'create', name, '--zone', zone, '--machine-type=e2-medium',
                      '--image-family=ubuntu-2404-lts-amd64', '--image-project=ubuntu-os-cloud',
                      '--boot-disk-type=pd-balanced', '--boot-disk-size=20GB', '--boot-disk-auto-delete',
                      '--network', os.environ.get('R20A_GCP_NETWORK', 'default'),
                      '--labels', labels, '--tags', campaign.prefix(run),
                      f'--max-run-duration={deadline_hours(data)}h', '--instance-termination-action=DELETE',
                      '--no-service-account', '--no-scopes',
                      '--metadata', 'enable-oslogin=FALSE,block-project-ssh-keys=TRUE',
                      '--metadata-from-file', f'ssh-keys={ssh_key}')

    def lb(self, run, cell, region, zone, members, allow):
        data = gated(run)
        base = check_name(f'{campaign.prefix(run)}-{cell.lower()}', run)
        labels = campaign.gcp_labels(run, data['deadline_epoch'])
        for m in members:
            check_name(m, run)
        self.g('firewall-rules', 'create', f'{base}-fw', '--network', os.environ.get('R20A_GCP_NETWORK', 'default'),
               '--allow', 'tcp:443', '--source-ranges', ','.join([*allow, *GCP_HEALTH_RANGES]),
               '--target-tags', campaign.prefix(run))
        self.g('health-checks', 'create', 'tcp', f'{base}-hc', '--region', region, '--port', '443')
        self.g('instance-groups', 'unmanaged', 'create', f'{base}-ig', '--zone', zone)
        self.g('instance-groups', 'unmanaged', 'add-instances', f'{base}-ig', '--zone', zone,
               '--instances', ','.join(members))
        self.g('backend-services', 'create', f'{base}-be', '--region', region, '--load-balancing-scheme=EXTERNAL',
               '--protocol=TCP', '--health-checks', f'{base}-hc', '--health-checks-region', region,
               '--session-affinity=CLIENT_IP')
        self.g('backend-services', 'add-backend', f'{base}-be', '--region', region,
               '--instance-group', f'{base}-ig', '--instance-group-zone', zone)
        self.g('addresses', 'create', f'{base}-ip', '--region', region)
        self.g('forwarding-rules', 'create', f'{base}-fr', '--region', region, '--load-balancing-scheme=EXTERNAL',
               '--ip-protocol=TCP', '--ports=443', '--address', f'{base}-ip', '--backend-service', f'{base}-be')
        # Addresses and forwarding rules take labels after creation; the run prefix scopes them either way.
        self.g('addresses', 'update', f'{base}-ip', '--region', region, '--update-labels', labels, check=False)
        self.g('forwarding-rules', 'update', f'{base}-fr', '--region', region, '--update-labels', labels, check=False)
        address = self.g('addresses', 'describe', f'{base}-ip', '--region', region)
        return {'lb_ip': (address or {}).get('address')}

    def lb_down(self, run, cell, region, zone):
        base = check_name(f'{campaign.prefix(run)}-{cell.lower()}', run)
        for args in (('forwarding-rules', 'delete', f'{base}-fr', '--region', region),
                     ('addresses', 'delete', f'{base}-ip', '--region', region),
                     ('backend-services', 'delete', f'{base}-be', '--region', region),
                     ('instance-groups', 'unmanaged', 'delete', f'{base}-ig', '--zone', zone),
                     ('health-checks', 'delete', f'{base}-hc', '--region', region),
                     ('firewall-rules', 'delete', f'{base}-fw')):
            self.g(*args, check=False)

    # Networks last: a run-scoped VPC (r20a-<hex4>-net) can only go once nothing uses it.
    KINDS = ('forwarding-rules', 'backend-services', 'health-checks', 'instance-groups', 'instances',
             'addresses', 'firewall-rules', 'disks', 'target-pools', 'networks')

    def inventory(self, run=None):
        """Every R20A object: labelled roadmap=r20a, or named r20a-* (kinds that take no labels)."""
        found = {}
        for kind in self.KINDS:
            rows = self.g(kind, 'list') or []
            mine = [o for o in rows if (o.get('labels') or {}).get('roadmap') == 'r20a' or str(o.get('name', '')).startswith('r20a-')]
            if run:
                mine = [o for o in mine if owned(o.get('name'), run) or (o.get('labels') or {}).get('run-id') == run]
            found[kind] = mine
        return found

    def down(self, run):
        inv = self.inventory(run)
        def where(o):
            if o.get('zone'):
                return ['--zone', o['zone'].rsplit('/', 1)[-1]]
            return ['--region', o['region'].rsplit('/', 1)[-1]] if o.get('region') else []
        for kind in self.KINDS:
            for o in inv[kind]:
                name = o['name'] if (o.get('labels') or {}).get('run-id') == run else check_name(o['name'], run)
                verb = ('instance-groups', 'unmanaged') if kind == 'instance-groups' else (kind,)
                self.g(*verb, 'delete', name, *where(o), check=False)

    def budget(self, action, amount=campaign.CAP_USD):
        account = private('gcp-billing-account', 'R20A_GCP_BILLING_ACCOUNT')
        if action == 'check':
            rows = self.r(['gcloud', 'billing', 'budgets', 'list', '--billing-account', account, '--format=json']) or []
            return [b for b in rows if b.get('displayName') == 'r20a-budget-gcp']
        # The amount must be in the billing account's own currency (a CAD account refuses USD).
        currency = (self.r(['gcloud', 'billing', 'accounts', 'describe', account, '--format=json']) or {}).get('currencyCode') or 'USD'
        local = amount * USD_TO.get(currency, 1.0)
        return self.r(['gcloud', 'billing', 'budgets', 'create', '--billing-account', account,
                       '--display-name', 'r20a-budget-gcp', f'--budget-amount={local:.0f}{currency}',
                       '--threshold-rule=percent=0.5', '--threshold-rule=percent=0.8',
                       f'--filter-projects=projects/{self.project}', '--format=json'])


# --------------------------------------------------------------------------- Azure

class Azure:
    def __init__(self, runner):
        self.r = runner

    def a(self, *args, check=True):
        return self.r(['az', *args, '--only-show-errors', '-o', 'json'], check=check)

    def group(self, run):
        return f'rg-{campaign.prefix(run)}'

    def up(self, run, name, region, zone, ssh_key):
        data = gated(run)
        check_name(name, run)
        tags = campaign.azure_tags(run, data['deadline_epoch'])
        rg = self.group(run)
        # One group holds every region's VMs: a group's location is fixed at creation, so create it only once.
        if self.a('group', 'exists', '-n', rg) is not True:
            self.a('group', 'create', '-n', rg, '-l', region, '--tags', *tags)
        size = self.size(region)
        vm = self.a('vm', 'create', '-g', rg, '-n', name, '-l', region, '--size', size, '--image', 'Ubuntu2404',
                    '--admin-username', 'ncqa', '--authentication-type', 'ssh', '--ssh-key-values', ssh_key,
                    '--os-disk-size-gb', '30', '--storage-sku', 'StandardSSD_LRS', '--public-ip-sku', 'Standard',
                    '--nsg-rule', 'NONE', '--os-disk-delete-option', 'Delete', '--nic-delete-option', 'Delete',
                    *(['--disk-controller-type', 'NVMe'] if size.endswith(('_v6', '_v7')) else []),
                    '--tags', *tags)
        expiry = campaign.expiry_iso(data['deadline_epoch'])          # UTC, e.g. 2026-12-07T18:00Z
        self.a('vm', 'auto-shutdown', '-g', rg, '-n', name, '--location', region, '--time', expiry[11:13] + expiry[14:16])
        return {'public_ip': (vm or {}).get('publicIpAddress')}

    def size(self, region):
        """The smallest x64 two-vCPU size this subscription may use in REGION (W2 2026-12-08: Standard_B2s is
        NotAvailableForSubscription in canadacentral and eastus2, which offer only v7 sizes)."""
        skus = self.a('vm', 'list-skus', '-l', region, '--resource-type', 'virtualMachines',
                      '--query', '[?length(restrictions)==`0`].{name:name,family:family}', check=False) or []
        # A size is usable only with two free vCPUs of its family's quota (centralus: standardBasv2Family is 0).
        usage = {(u.get('name') or {}).get('value', '').lower(): int(u.get('limit', 0)) - int(u.get('currentValue', 0))
                 for u in (self.a('vm', 'list-usage', '-l', region, check=False) or []) if isinstance(u, dict)}
        free = {k['name'] for k in skus if isinstance(k, dict) and usage.get(str(k.get('family')).lower(), 0) >= 2}
        return next((s for s in AZURE_SIZES if s in free), AZURE_SIZES[0])

    def lb(self, run, cell, region, zone, members, allow):
        data = gated(run)
        tags = campaign.azure_tags(run, data['deadline_epoch'])
        rg, base = self.group(run), check_name(f'{campaign.prefix(run)}-{cell.lower()}', run)
        self.a('network', 'public-ip', 'create', '-g', rg, '-n', f'{base}-ip', '-l', region, '--sku', 'Standard',
               '--allocation-method', 'Static', '--tags', *tags)
        self.a('network', 'lb', 'create', '-g', rg, '-n', f'{base}-lb', '-l', region, '--sku', 'Standard',
               '--public-ip-address', f'{base}-ip', '--frontend-ip-name', 'fe', '--backend-pool-name', 'be',
               '--tags', *tags)
        self.a('network', 'lb', 'probe', 'create', '-g', rg, '--lb-name', f'{base}-lb', '-n', 'tcp443',
               '--protocol', 'Tcp', '--port', '443')
        self.a('network', 'lb', 'rule', 'create', '-g', rg, '--lb-name', f'{base}-lb', '-n', 'https', '--protocol', 'Tcp',
               '--frontend-port', '443', '--backend-port', '443', '--frontend-ip-name', 'fe', '--backend-pool-name', 'be',
               '--probe-name', 'tcp443', '--load-distribution', 'SourceIP', '--disable-outbound-snat', 'true',
               '--floating-ip', 'false')
        for m in members:
            check_name(m, run)
            self.a('network', 'nic', 'ip-config', 'address-pool', 'add', '-g', rg, '--nic-name', f'{m}VMNic',
                   '--ip-config-name', f'ipconfig{m}', '--lb-name', f'{base}-lb', '--address-pool', 'be')
            # A service tag cannot share a rule with address prefixes (W2 2026-12-08), so the probe gets its own rule.
            for rule, priority, sources in (('https-443', '100', allow), ('https-443-probe', '101', ['AzureLoadBalancer'])):
                self.a('network', 'nsg', 'rule', 'create', '-g', rg, '--nsg-name', f'{m}NSG', '-n', rule,
                       '--priority', priority, '--access', 'Allow', '--protocol', 'Tcp', '--direction', 'Inbound',
                       '--source-address-prefixes', *sources, '--destination-port-ranges', '443')
        ip = self.a('network', 'public-ip', 'show', '-g', rg, '-n', f'{base}-ip')
        return {'lb_ip': (ip or {}).get('ipAddress')}

    def lb_down(self, run, cell, region, zone):
        rg, base = self.group(run), check_name(f'{campaign.prefix(run)}-{cell.lower()}', run)
        self.a('network', 'lb', 'delete', '-g', rg, '-n', f'{base}-lb', check=False)
        self.a('network', 'public-ip', 'delete', '-g', rg, '-n', f'{base}-ip', check=False)

    def inventory(self, run=None):
        groups = self.a('group', 'list', '--tag', 'roadmap=R20A') or []
        resources = self.a('resource', 'list', '--tag', 'roadmap=R20A') or []
        if run:
            groups = [g for g in groups if (g.get('tags') or {}).get('run-id') == run]
            resources = [r for r in resources if (r.get('tags') or {}).get('run-id') == run]
        return {'resource-groups': groups, 'resources': resources}

    def down(self, run):
        for g in self.inventory(run)['resource-groups']:
            if (g.get('tags') or {}).get('run-id') != run or g.get('name') != self.group(run):
                raise CloudError('refused: a tagged group does not belong to this run')
            self.a('group', 'delete', '-n', g['name'], '--yes')

    def budget(self, action, amount=campaign.CAP_USD):
        scope = '/subscriptions/' + self.a('account', 'show', '--query', 'id')
        url = f'https://management.azure.com{scope}/providers/Microsoft.Consumption/budgets/r20a-budget-azure?api-version=2023-05-01'
        if action == 'check':
            return self.a('rest', '--method', 'get', '--url', url, check=False)
        import datetime as dt
        start = dt.datetime.now(dt.timezone.utc).date().replace(day=1)
        email = private('alert-email', 'R20A_ALERT_EMAIL')

        def note(pct):
            return {'enabled': True, 'operator': 'GreaterThanOrEqualTo', 'threshold': pct,
                    'contactEmails': [email], 'thresholdType': 'Actual'}
        body = {'properties': {'category': 'Cost', 'amount': amount, 'timeGrain': 'Monthly',
                               'timePeriod': {'startDate': start.isoformat() + 'T00:00:00Z'},
                               'notifications': {'r20a50': note(50), 'r20a80': note(80)}}}
        return self.a('rest', '--method', 'put', '--url', url, '--body', json.dumps(body))


# ----------------------------------------------------------------------------- AWS

class AWS:
    def __init__(self, runner, region=None):
        self.r = runner
        self.region = region or os.environ.get('R20A_AWS_REGION', 'us-east-2')

    def x(self, *args, check=True):
        return self.r(['aws', *args, '--region', self.region, '--output', 'json'], check=check)

    def vpc(self):
        rows = (self.x('ec2', 'describe-vpcs', '--filters', 'Name=is-default,Values=true') or {}).get('Vpcs', [])
        if len(rows) != 1:
            raise CloudError('no default VPC in the region')
        return rows[0]['VpcId']

    def subnet(self, zone):
        rows = (self.x('ec2', 'describe-subnets', '--filters', 'Name=default-for-az,Values=true',
                      f'Name=availability-zone,Values={zone}') or {}).get('Subnets', [])
        if len(rows) != 1:
            raise CloudError(f'no default subnet in {zone}')
        return rows[0]['SubnetId']

    def security_group(self, run, data, name, description):
        found = (self.x('ec2', 'describe-security-groups', '--filters', f'Name=group-name,Values={name}') or {}).get('SecurityGroups', [])
        if found:
            return found[0]['GroupId']
        return self.x('ec2', 'create-security-group', '--group-name', name, '--description', description,
                      '--vpc-id', self.vpc(), '--tag-specifications',
                      campaign.aws_tag_spec('security-group', run, data['deadline_epoch']))['GroupId']

    def up(self, run, name, region, zone, ssh_key):
        data = gated(run)
        check_name(name, run)
        self.region = region or self.region
        ami = self.x('ssm', 'get-parameter', '--name', UBUNTU_SSM)['Parameter']['Value']
        sg = self.security_group(run, data, f'{campaign.prefix(run)}-inst', 'R20A Border instances')
        minutes = max(5, int((data['deadline_epoch'] - __import__('time').time()) / 60))
        key = Path(ssh_key).read_text().strip()
        # Provider-side expiry: the OS halts at the deadline and shutdown means terminate.
        user_data = ('#cloud-config\nusers:\n  - name: ncqa\n    sudo: ALL=(ALL) NOPASSWD:ALL\n    shell: /bin/bash\n'
                     f'    ssh_authorized_keys:\n      - {key}\nruncmd:\n  - [shutdown, -h, "+{minutes}"]\n')
        def spec(kind):
            return campaign.aws_tag_spec(kind, run, data['deadline_epoch'])
        name_tag = f'ResourceType=instance,Tags=[{{Key=Name,Value={name}}},' + spec('instance').split('Tags=[', 1)[1]
        out = self.x('ec2', 'run-instances', '--image-id', ami, '--instance-type', 't3.medium', '--count', '1',
                     '--subnet-id', self.subnet(zone), '--security-group-ids', sg,
                     '--instance-initiated-shutdown-behavior', 'terminate',
                     '--metadata-options', 'HttpTokens=required,HttpEndpoint=enabled',
                     '--block-device-mappings', 'DeviceName=/dev/sda1,Ebs={VolumeSize=20,VolumeType=gp3,DeleteOnTermination=true}',
                     '--user-data', user_data,
                     '--tag-specifications', name_tag, spec('volume'), spec('network-interface'))
        return {'instance': out['Instances'][0]['InstanceId']}

    def instances(self, run=None, names=None):
        filters = ['Name=tag:roadmap,Values=R20A', 'Name=instance-state-name,Values=pending,running,stopping,stopped']
        if run:
            filters.append(f'Name=tag:run-id,Values={run}')
        rows = (self.x('ec2', 'describe-instances', '--filters', *filters) or {}).get('Reservations', [])
        found = [i for r in rows for i in r['Instances']]
        if names:
            found = [i for i in found if {t['Key']: t['Value'] for t in i.get('Tags', [])}.get('Name') in names]
        return found

    def lb(self, run, cell, region, zone, members, allow):
        data = gated(run)
        self.region = region or self.region
        base = check_name(f'{campaign.prefix(run)}-{cell.lower()}', run)
        tags = [f'Key={k},Value={v}' for k, v in campaign.tags(run, data['deadline_epoch']).items()]
        nlb_sg = self.security_group(run, data, f'{base}-nlb', 'R20A NLB 443')
        inst_sg = self.security_group(run, data, f'{campaign.prefix(run)}-inst', 'R20A Border instances')
        for cidr in allow:
            self.x('ec2', 'authorize-security-group-ingress', '--group-id', nlb_sg, '--protocol', 'tcp',
                   '--port', '443', '--cidr', cidr, check=False)
        self.x('ec2', 'authorize-security-group-ingress', '--group-id', inst_sg, '--protocol', 'tcp', '--port', '443',
               '--source-group', nlb_sg, check=False)
        targets = self.instances(run, set(members))
        if len(targets) != len(members):
            raise CloudError('not every member instance is running')
        subnets = sorted({i['SubnetId'] for i in targets})
        tg = self.x('elbv2', 'create-target-group', '--name', f'{base}-tg', '--protocol', 'TCP', '--port', '443',
                    '--vpc-id', self.vpc(), '--target-type', 'instance', '--health-check-protocol', 'TCP',
                    '--tags', *tags)['TargetGroups'][0]['TargetGroupArn']
        self.x('elbv2', 'modify-target-group-attributes', '--target-group-arn', tg, '--attributes',
               'Key=stickiness.enabled,Value=true', 'Key=stickiness.type,Value=source_ip')
        self.x('elbv2', 'register-targets', '--target-group-arn', tg, '--targets',
               *[f'Id={i["InstanceId"]}' for i in targets])
        lb = self.x('elbv2', 'create-load-balancer', '--name', f'{base}-nlb', '--type', 'network',
                    '--scheme', 'internet-facing', '--subnets', *subnets, '--security-groups', nlb_sg,
                    '--tags', *tags)['LoadBalancers'][0]
        self.x('elbv2', 'create-listener', '--load-balancer-arn', lb['LoadBalancerArn'], '--protocol', 'TCP',
               '--port', '443', '--default-actions', f'Type=forward,TargetGroupArn={tg}')
        return {'lb_dns': lb['DNSName']}

    def lb_down(self, run, cell, region, zone):
        self.region = region or self.region
        base = check_name(f'{campaign.prefix(run)}-{cell.lower()}', run)
        for lb in self.load_balancers(run):
            if lb['LoadBalancerName'] == f'{base}-nlb':
                self.x('elbv2', 'delete-load-balancer', '--load-balancer-arn', lb['LoadBalancerArn'])
                self.x('elbv2', 'wait', 'load-balancers-deleted', '--load-balancer-arns', lb['LoadBalancerArn'], check=False)
        for tg in self.target_groups(run):
            if tg['TargetGroupName'] == f'{base}-tg':
                self.x('elbv2', 'delete-target-group', '--target-group-arn', tg['TargetGroupArn'], check=False)

    def load_balancers(self, run=None):
        rows = (self.x('elbv2', 'describe-load-balancers') or {}).get('LoadBalancers', [])
        return [r for r in rows if str(r['LoadBalancerName']).startswith(campaign.prefix(run) + '-' if run else 'r20a-')]

    def target_groups(self, run=None):
        rows = (self.x('elbv2', 'describe-target-groups') or {}).get('TargetGroups', [])
        return [r for r in rows if str(r['TargetGroupName']).startswith(campaign.prefix(run) + '-' if run else 'r20a-')]

    def tagged(self, call, key, filters, run):
        extra = [f'Name=tag:run-id,Values={run}'] if run else []
        return (self.x('ec2', call, '--filters', 'Name=tag:roadmap,Values=R20A', *filters, *extra) or {}).get(key, [])

    def inventory(self, run=None):
        return {'instances': self.instances(run), 'load-balancers': self.load_balancers(run),
                'target-groups': self.target_groups(run),
                'volumes': self.tagged('describe-volumes', 'Volumes', [], run),
                'addresses': self.tagged('describe-addresses', 'Addresses', [], run),
                'security-groups': self.tagged('describe-security-groups', 'SecurityGroups', [], run)}

    def down(self, run):
        for lb in self.load_balancers(run):
            self.x('elbv2', 'delete-load-balancer', '--load-balancer-arn', lb['LoadBalancerArn'])
            self.x('elbv2', 'wait', 'load-balancers-deleted', '--load-balancer-arns', lb['LoadBalancerArn'], check=False)
        for tg in self.target_groups(run):
            self.x('elbv2', 'delete-target-group', '--target-group-arn', tg['TargetGroupArn'], check=False)
        ids = [i['InstanceId'] for i in self.instances(run)]
        if ids:
            self.x('ec2', 'terminate-instances', '--instance-ids', *ids)
            self.x('ec2', 'wait', 'instance-terminated', '--instance-ids', *ids, check=False)
        for a in self.tagged('describe-addresses', 'Addresses', [], run):
            self.x('ec2', 'release-address', '--allocation-id', a['AllocationId'], check=False)
        for v in self.tagged('describe-volumes', 'Volumes', [], run):
            self.x('ec2', 'delete-volume', '--volume-id', v['VolumeId'], check=False)
        for sg in self.tagged('describe-security-groups', 'SecurityGroups', [], run):
            self.x('ec2', 'delete-security-group', '--group-id', sg['GroupId'], check=False)

    def budget(self, action, amount=campaign.CAP_USD):
        account = self.r(['aws', 'sts', 'get-caller-identity', '--query', 'Account', '--output', 'text'])
        if action == 'check':
            rows = self.r(['aws', 'budgets', 'describe-budgets', '--account-id', str(account), '--output', 'json'], check=False)
            return [b for b in (rows or {}).get('Budgets', []) if b.get('BudgetName') == 'r20a-budget-aws']
        email = private('alert-email', 'R20A_ALERT_EMAIL')
        budget = {'BudgetName': 'r20a-budget-aws', 'BudgetLimit': {'Amount': f'{amount:.0f}', 'Unit': 'USD'},
                  'TimeUnit': 'MONTHLY', 'BudgetType': 'COST'}
        notes = [{'Notification': {'NotificationType': 'ACTUAL', 'ComparisonOperator': 'GREATER_THAN',
                                   'Threshold': pct, 'ThresholdType': 'PERCENTAGE'},
                  'Subscribers': [{'SubscriptionType': 'EMAIL', 'Address': email}]} for pct in (50, 80)]
        return self.r(['aws', 'budgets', 'create-budget', '--account-id', str(account), '--budget', json.dumps(budget),
                       '--notifications-with-subscribers', json.dumps(notes)])


def driver(cloud, runner, run=None, region=None):
    if cloud == 'gcp':
        return GCP(runner, run=run)
    if cloud == 'azure':
        return Azure(runner)
    return AWS(runner, region)


def counts(inventory):
    return {kind: len(rows) for kind, rows in inventory.items()}


def main(argv=None, runner=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('cloud', choices=campaign.CLOUDS)
    ap.add_argument('verb', choices=('up', 'lb', 'lb-down', 'down', 'inventory', 'budget'))
    ap.add_argument('action', nargs='?', choices=('check', 'create'))
    ap.add_argument('--run')
    ap.add_argument('--name')
    ap.add_argument('--cell')
    ap.add_argument('--region')
    ap.add_argument('--zone')
    ap.add_argument('--ssh-key')
    ap.add_argument('--member', action='append', default=[])
    ap.add_argument('--allow', action='append', default=[], help='CIDR allowed to 443 (owner /32, Keycloak /32)')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    runner = runner or Runner(dry=a.dry_run)
    try:
        if a.run:
            campaign.check_run(a.run)
        d = driver(a.cloud, runner, a.run, a.region)
        if a.verb == 'up':
            print(json.dumps(d.up(a.run, a.name, a.region, a.zone, a.ssh_key)))
        elif a.verb == 'lb':
            if not a.allow or not a.member:
                raise CloudError('lb needs --member and --allow')
            print(json.dumps(d.lb(a.run, a.cell, a.region, a.zone, a.member, a.allow)))
        elif a.verb == 'lb-down':
            d.lb_down(a.run, a.cell, a.region, a.zone)
        elif a.verb == 'down':
            if not a.run:
                raise CloudError('down needs --run')
            d.down(a.run)
            print(json.dumps(counts(d.inventory(a.run))))
        elif a.verb == 'inventory':
            print(json.dumps(counts(d.inventory(a.run))))
        else:
            # Budgets are writes: allowed only inside an authorized window.
            if a.action == 'create' and os.environ.get('R20A_GO') not in ('W1', 'W2'):
                raise campaign.GateError('refused: budget create needs R20A_GO=W1 or W2')
            # The create must reach the cloud: an earlier version printed {'created': True} without calling it.
            result = d.budget(a.action or 'check')
            print(json.dumps({'budgets': len(result or [])} if (a.action or 'check') == 'check' else {'created': True}))
    except (CloudError, campaign.GateError, ValueError, FileNotFoundError) as err:
        print(f'clouds: {err}', file=sys.stderr)
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
