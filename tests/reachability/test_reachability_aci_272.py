"""Spec 272 (issue #481: AC29): Cisco ACI tenants, VRFs, bridge domains, EPGs, L3Out external EPGs and contracts.
The fixture is synthetic APIC class-query answers in the shapes the DevNet always-on APIC (6.1(4h)) returned; the
live run is recorded in specs/272-reachability-aci/verification.md."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402

from reachability import aci, collect  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_core import NOW, req  # noqa: E402

T = 'uni/tn-Shop'


def mo(cls, dn, **kw):
    return {cls: {'attributes': dict(dn=dn, **kw)}}


def classes(vrf_enf='enforced', rev='yes', iso='unenforced', pref=('exclude', 'exclude'), any_pref='disabled', deny_subject=False,
            scope='context', taboo=False):
    c = {k: [] for k in aci.CLASSES}
    c['fvTenant'] = [mo('fvTenant', T), mo('fvTenant', 'uni/tn-common')]
    c['fvCtx'] = [mo('fvCtx', f'{T}/ctx-prod', pcEnfPref=vrf_enf)]
    c['vzAny'] = [mo('vzAny', f'{T}/ctx-prod/any', prefGrMemb=any_pref)]
    for bd, net in (('web', '10.20.1.1/24'), ('db', '10.20.2.1/24'), ('app', '10.20.3.1/24')):
        c['fvBD'].append(mo('fvBD', f'{T}/BD-{bd}'))
        c['fvRsCtx'].append(mo('fvRsCtx', f'{T}/BD-{bd}/rsctx', tnFvCtxName='prod', tDn=f'{T}/ctx-prod'))
        c['fvSubnet'].append(mo('fvSubnet', f'{T}/BD-{bd}/subnet-[{net}]', ip=net, scope='private'))
    for epg, bd, p in (('web', 'web', pref[0]), ('db', 'db', pref[1]), ('app', 'app', 'exclude'), ('app2', 'app', 'exclude')):
        c['fvAEPg'].append(mo('fvAEPg', f'{T}/ap-store/epg-{epg}', pcEnfPref=iso if epg == 'web' else 'unenforced', prefGrMemb=p))
        c['fvRsBd'].append(mo('fvRsBd', f'{T}/ap-store/epg-{epg}/rsbd', tnFvBDName=bd, tDn=f'{T}/BD-{bd}'))
    # web consumes sql (common), db provides it; external consumes https, web provides it
    c['fvRsCons'] += [mo('fvRsCons', f'{T}/ap-store/epg-web/rscons-sql', tnVzBrCPName='sql'),
                      mo('fvRsCons', f'{T}/out-inet/instP-any/rscons-https', tnVzBrCPName='https')]
    c['fvRsProv'] += [mo('fvRsProv', f'{T}/ap-store/epg-db/rsprov-sql', tnVzBrCPName='sql'),
                      mo('fvRsProv', f'{T}/ap-store/epg-web/rsprov-https', tnVzBrCPName='https')]
    c['fvRsIntraEpg'] = [mo('fvRsIntraEpg', f'{T}/ap-store/epg-web/rsintraEpg-icmp-only', tnVzBrCPName='icmp-only')]
    c['vzBrCP'] = [mo('vzBrCP', 'uni/tn-common/brc-sql', scope=scope), mo('vzBrCP', f'{T}/brc-https', scope='context'),
                   mo('vzBrCP', f'{T}/brc-icmp-only', scope='context')]
    c['vzSubj'] = [mo('vzSubj', 'uni/tn-common/brc-sql/subj-tds', revFltPorts=rev), mo('vzSubj', f'{T}/brc-https/subj-web', revFltPorts='yes'),
                   mo('vzSubj', f'{T}/brc-icmp-only/subj-icmp', revFltPorts='yes')]
    c['vzRsSubjFiltAtt'] = [mo('vzRsSubjFiltAtt', 'uni/tn-common/brc-sql/subj-tds/rssubjFiltAtt-tds', tDn='uni/tn-common/flt-tds', action='permit'),
                            mo('vzRsSubjFiltAtt', f'{T}/brc-https/subj-web/rssubjFiltAtt-https', tDn=f'{T}/flt-https', action='permit'),
                            mo('vzRsSubjFiltAtt', f'{T}/brc-icmp-only/subj-icmp/rssubjFiltAtt-icmp', tDn='uni/tn-common/flt-icmp', action='permit')]
    if deny_subject:
        c['vzRsSubjFiltAtt'].append(mo('vzRsSubjFiltAtt', 'uni/tn-common/brc-sql/subj-tds/rssubjFiltAtt-block', tDn='uni/tn-common/flt-tds',
                                       action='deny'))
    c['vzFilter'] = [mo('vzFilter', 'uni/tn-common/flt-tds'), mo('vzFilter', f'{T}/flt-https'), mo('vzFilter', 'uni/tn-common/flt-icmp')]
    c['vzEntry'] = [mo('vzEntry', 'uni/tn-common/flt-tds/e-1433', etherT='ip', prot='tcp', dFromPort='1433', dToPort='1433',
                       sFromPort='unspecified', sToPort='unspecified', tcpRules=''),
                    mo('vzEntry', f'{T}/flt-https/e-443', etherT='ip', prot='tcp', dFromPort='https', dToPort='https',
                       sFromPort='unspecified', sToPort='unspecified', tcpRules=''),
                    mo('vzEntry', 'uni/tn-common/flt-icmp/e-icmp', etherT='ip', prot='icmp', dFromPort='unspecified', dToPort='unspecified',
                       sFromPort='unspecified', sToPort='unspecified', tcpRules='')]
    c['l3extOut'] = [mo('l3extOut', f'{T}/out-inet')]
    c['l3extRsEctx'] = [mo('l3extRsEctx', f'{T}/out-inet/rsectx', tDn=f'{T}/ctx-prod')]
    c['l3extInstP'] = [mo('l3extInstP', f'{T}/out-inet/instP-any', prefGrMemb='exclude')]
    c['l3extSubnet'] = [mo('l3extSubnet', f'{T}/out-inet/instP-any/extsubnet-[0.0.0.0/0]', ip='0.0.0.0/0', scope='import-security')]
    for epg, mac, ip, path in (('web', 'AA:00:00:00:00:01', '10.20.1.10', 'paths-101/pathep-[eth1/1]'),
                               ('web', 'AA:00:00:00:00:02', '10.20.1.11', 'paths-101/pathep-[eth1/2]'),
                               ('db', 'AA:00:00:00:00:03', '10.20.2.10', 'protpaths-101-102/pathep-[db-vpc]')):
        cep = f'{T}/ap-store/epg-{epg}/cep-{mac}'
        c['fvCEp'].append(mo('fvCEp', cep, mac=mac, ip='0.0.0.0', fabricPathDn=f'topology/pod-1/{path}', encap='vlan-10'))
        c['fvIp'].append(mo('fvIp', f'{cep}/ip-[{ip}]', addr=ip))
    if taboo:
        c['vzTaboo'] = [mo('vzTaboo', f'{T}/taboo-no-sql')]
        c['vzTSubj'] = [mo('vzTSubj', f'{T}/taboo-no-sql/tsubj-s')]
        c['vzRsDenyRule'] = [mo('vzRsDenyRule', f'{T}/taboo-no-sql/tsubj-s/rsdenyRule-tds', tDn='uni/tn-common/flt-tds')]
        c['fvRsProtBy'] = [mo('fvRsProtBy', f'{T}/ap-store/epg-db/rsprotBy-no-sql', tnVzTabooName='no-sql')]
    return c


def snap(**kw):
    return {'collected_ms': NOW, 'devices': {}, 'bigip': {}, 'aci': {'name': 'APIC', 'source': 'apic-rest', 'collected_ms': NOW,
                                                                      'version': '6.1(4h)', 'classes': classes(**kw)}}


def fab(r):
    return r.fabric[0]


def test_a_contract_from_tenant_common_permits_consumer_to_provider():
    r = analyze(req(source='10.20.1.10', destination='10.20.2.10', port=1433), snap(), now_ms=NOW)
    p = fab(r)['pairs'][0]
    assert r.verdict.value == 'ALLOWED', r.explanation
    assert p['contract'] == 'uni/tn-common/brc-sql' and p['entry'].endswith('e-1433') and p['reply']['decision'] == 'permit'
    assert [h.device for h in r.paths[0].hops] == ['leaf 101', 'leaf 101-102']
    assert fab(r)['source']['classified_by'] == 'endpoint'


def test_no_matching_filter_and_no_contract_are_implicit_denies_with_advice():
    r = analyze(req(source='10.20.1.10', destination='10.20.2.10', port=22), snap(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'no filter entry' in fab(r)['basis']
    r2 = analyze(req(source='10.20.2.10', destination='10.20.3.5', port=443), snap(), now_ms=NOW)
    assert r2.verdict.value == 'BLOCKED' and 'no contract' in fab(r2)['pairs'][0]['basis']
    assert r2.root_causes[0]['device'] == 'ACI fabric' and any('provide' in x['action'] for x in r2.remediation)


def test_the_provider_cannot_open_a_connection_to_the_consumer():
    r = analyze(req(source='10.20.2.10', destination='10.20.1.10', port=1433), snap(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'        # the reversed filter needs source port 1433; a client port is dynamic
    assert fab(r)['client_port_assumed'] == '32768-65535'
    w = analyze(req(source='10.20.1.10', destination='198.51.100.7', port=443), snap(), now_ms=NOW)
    assert w.verdict.value == 'BLOCKED' and fab(w)['destination']['classified_by'] == 'external'
    exact = analyze(req(source='10.20.2.10', destination='10.20.1.10', port=1433, source_port=1433), snap(), now_ms=NOW)
    assert exact.verdict.value == 'ALLOWED'    # the same packet with source port 1433 matches the reversed filter


def test_without_reverse_filter_ports_the_reply_is_dropped():
    r = analyze(req(source='10.20.1.10', destination='10.20.2.10', port=1433), snap(rev='no'), now_ms=NOW)
    f = fab(r)
    assert f['pairs'][0]['decision'] == 'permit' and f['pairs'][0]['reply']['decision'] == 'deny'
    assert r.verdict.value == 'BLOCKED' and f['reply_blocked'] and any('reverse filter ports' in x['action'] for x in r.remediation)


def test_unenforced_vrf_and_preferred_group_allow_without_contracts():
    assert analyze(req(source='10.20.2.10', destination='10.20.1.10', port=22), snap(vrf_enf='unenforced'), now_ms=NOW).verdict.value == 'ALLOWED'
    r = analyze(req(source='10.20.2.10', destination='10.20.1.10', port=22), snap(pref=('include', 'include'), any_pref='enabled'), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED' and 'preferred group' in fab(r)['basis']
    assert analyze(req(source='10.20.2.10', destination='10.20.1.10', port=22), snap(pref=('include', 'include')), now_ms=NOW).verdict.value == 'BLOCKED'


def test_intra_epg_isolation_needs_an_intra_epg_contract():
    assert analyze(req(source='10.20.1.10', destination='10.20.1.11', port=22), snap(), now_ms=NOW).verdict.value == 'ALLOWED'
    iso = analyze(req(source='10.20.1.10', destination='10.20.1.11', port=22), snap(iso='enforced'), now_ms=NOW)
    assert iso.verdict.value == 'BLOCKED' and 'isolation' in fab(iso)['basis']
    ping = analyze(req(source='10.20.1.10', destination='10.20.1.11', protocol='icmp', port=None), snap(iso='enforced'), now_ms=NOW)
    assert ping.verdict.value == 'ALLOWED' and 'intra-EPG contract' in fab(ping)['basis']


def test_deny_subjects_taboos_and_scope_take_effect():
    d = analyze(req(source='10.20.1.10', destination='10.20.2.10', port=1433), snap(deny_subject=True), now_ms=NOW)
    assert d.verdict.value == 'BLOCKED' and 'denies' in fab(d)['basis']
    t = analyze(req(source='10.20.1.10', destination='10.20.2.10', port=1433), snap(taboo=True), now_ms=NOW)
    assert t.verdict.value == 'BLOCKED' and 'taboo' in fab(t)['basis']
    s = analyze(req(source='10.20.1.10', destination='10.20.2.10', port=1433), snap(scope='application-profile'), now_ms=NOW)
    assert s.verdict.value == 'ALLOWED'                                 # both EPGs are in application profile store


def test_external_epg_by_l3out_subnet_and_subnet_candidates():
    r = analyze(req(source='198.51.100.7', destination='10.20.1.10', port=443), snap(), now_ms=NOW)
    f = fab(r)
    assert f['source']['classified_by'] == 'external' and f['source']['epgs'] == [f'{T}/out-inet/instP-any']
    assert r.verdict.value == 'ALLOWED' and f['pairs'][0]['contract'] == f'{T}/brc-https'
    amb = analyze(req(source='10.20.1.10', destination='10.20.3.9', port=443), snap(vrf_enf='unenforced'), now_ms=NOW)
    assert fab(amb)['destination']['classified_by'] == 'bd-subnet' and len(fab(amb)['destination']['epgs']) == 2
    assert amb.verdict.value == 'CONDITIONAL'           # both candidates allow, but the EPG is inferred from a subnet


def test_unclassified_addresses_and_missing_classes_are_reported():
    assert analyze(req(source='192.0.2.1', destination='192.0.2.2', port=443),
                   {'collected_ms': NOW, 'devices': {}, 'bigip': {}, 'aci': {'classes': {'fvAEPg': []}}}, now_ms=NOW).verdict.value == 'INDETERMINATE'
    c = classes()
    c['vzEntry'] = {'error': 403}
    r = analyze(req(source='10.20.1.10', destination='10.20.2.10', port=1433),
                {'collected_ms': NOW, 'devices': {}, 'bigip': {}, 'aci': {'classes': c, 'collected_ms': NOW}}, now_ms=NOW)
    assert any('vzEntry' in l for l in r.limitations) and r.verdict.value != 'ALLOWED'


class FakeApic:
    version = '6.1(4h)'

    def __init__(self):
        self.calls = []

    def get(self, path):
        assert aci.allowed(path), path
        self.calls.append(path)
        return {'imdata': classes().get(path.split('/')[1].split('.')[0], [])}


def test_collection_runs_only_class_queries_and_charges_the_budget():
    api = FakeApic()
    b = Budget(max_commands=60)
    d = collect.collect_aci('APIC', api, budget=b)
    assert len(api.calls) == len(aci.CLASSES) == b.commands and d['version'] == '6.1(4h)'
    assert not aci.allowed('mo/uni/tn-Shop.json') and not aci.allowed('class/aaaUser.json') and not aci.allowed('class/fvAEPg.json?x=1')
    with pytest.raises(collect.CollectionRefused):
        collect.ApicApi.get(type('A', (), {'_token': 't', 'host': 'h', 'timeout': 1, 'ctx': None})(), 'mo/uni.json')
