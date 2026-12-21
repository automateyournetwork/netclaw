import json
import pytest

from baselines.discovery import discover
from baselines.policy import definition
from baselines.schema import Error
from samples import EDGE, NOW, observation


def population():
    targets=[dict(EDGE, id=f'edge-{i}',role=('branch' if i<5 else 'hub'),
                  attributes={'service':'vpn'}) for i in range(7)]
    evidence=[observation({'ssh.version':1 if i in (0,1,2) else 2,'vpn.peer':f'192.0.2.{i+1}'},
                          id=f'item-{i}',source=('backup' if i%2 else 'memory'),resource=f'edge-{i}',
                          complete=i!=4) for i in range(7)]
    return targets, evidence


def test_comparable_scopes_preserve_outliers_partial_and_variable_fields():
    targets, evidence=population()
    result=discover('standards',targets,evidence,NOW,threshold=75)
    assert result['state']=='draft' and len(result['groups'])==2
    first,second=result['groups']
    assert first['scope']=={'role':'branch','service':'vpn','platform':'iosxe'}
    assert first['resources']==5 and second['resources']==2
    stats=first['patterns']['ssh.version']
    assert (stats['matched'],stats['deviations'],stats['unknown'],stats['covered'])==(3,1,1,4)
    assert stats['examples']['deviations']==['edge-3'] and stats['prevalence_percent']==75
    assert set(stats['sources'])=={'memory','backup'} and stats['oldest_ms']==NOW-10
    assert stats['classification']=='recurring'
    assert first['patterns']['vpn.peer']['classification']=='variable'
    draft=definition(first['candidate'])
    rule,=draft['rules']
    assert rule['fact']=='ssh.version' and rule['value']==1 and rule['mode']=='advisory'
    service,=draft['services']
    param,=service['parameters']
    # One branch member is incomplete. A variable does not become a required
    # parameter for all members until the entire comparable group is covered.
    assert param['type']=='ipv4' and not param['required'] and 'default' not in param
    assert second['candidate']['services'][0]['parameters'][0]['required']
    assert '192.0.2.' not in json.dumps(service)
    assert result==discover('standards',list(reversed(targets)),list(reversed(evidence)),NOW,threshold=75)


def test_multiple_alternatives_and_incremental_proposals_never_activate():
    targets,rows=population()
    rows[2]['facts']['ssh.version']=2
    result=discover('candidate',targets,rows,NOW,threshold=50)
    first=result['groups'][0]
    assert first['patterns']['ssh.version']['classification']=='alternatives'
    assert len(first['alternatives'])==2
    assert all(d['rules'][0]['mode']=='advisory' for d in first['alternatives'])
    assert 'active' not in result and 'approved' not in result


def test_rejects_cross_tenant_duplicates_small_samples_and_expired_evidence():
    targets,rows=population()
    for items in ([EDGE,dict(EDGE,tenant='red',id='edge-1')],[EDGE,EDGE],[]):
        with pytest.raises(Error):
            discover('candidate',items,rows,NOW)
    groups=discover('candidate',targets,rows,NOW+900000)['groups']
    assert all(group['candidate'] is None for group in groups)
    assert discover('candidate',targets[:1],rows,NOW)['groups'][0]['candidate'] is None
