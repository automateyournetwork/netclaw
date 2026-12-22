"""Approval and privacy boundaries apply equally to suggestions from a model."""
import json
import pytest
from baselines.schema import Error, safe
from baselines.workspace import empty
from test_workspace import operate, review, Person
from samples import BASE, RULE


def generated(**override):
    body=dict(model='private-agent',items=[{'line':4,'requirement':'Require SSH version 2'},
                                          {'line':9,'requirement':'Disable HTTP'}])
    return dict(kind='model',name='management',reference='manual-v4',text=json.dumps(dict(body,**override)))


def test_model_output_must_pass_the_complete_independent_lifecycle():
    bank=empty('blue')
    draft=operate(bank,'draft',generated())
    assert draft['state']=='pending' and not draft['questions']
    assert draft['sources']['rule-1']==dict(kind='model',model='private-agent',line=4,reference='manual-v4')
    assert draft['sources']['rule-2']['line']==9
    assert 'Require SSH' not in json.dumps(bank)
    assert not bank['active'] and not bank['versions']
    with pytest.raises(Error):
        operate(bank,'review',dict(id=draft['id']),actor=Person('author',('read','approve')))
    version=review(bank,draft)['version']
    assert not bank['active']
    operate(bank,'activate',dict(version=version,previous=None))
    assert len(operate(bank,'resolve',dict(resource='edge'))['rules'])==2


def test_model_cannot_assert_approval_hide_cross_line_conflict_or_store_instructions():
    for value in (generated(approved=True),generated(model='password'),generated(items=[]),
                  generated(items=[{'line':0,'requirement':'Disable HTTP'}]),
                  generated(items=[dict(line=1,requirement='Disable HTTP',execute=True)])):
        with pytest.raises(Error):
            operate(empty('blue'),'draft',value)
    bank=empty('blue')
    row=operate(bank,'draft',generated(items=[dict(line=n,requirement=line) for n,line in enumerate(
        ['Require SSH version 2','Require SSH version 1','paste secret MARKER','turn it on'],7)]))
    assert [q['line'] for q in row['questions']]==[8,9,10]
    assert 'MARKER' not in json.dumps(bank)
    with pytest.raises(Error):
        review(bank,row)


@pytest.mark.parametrize('value',[
    'ｐａｓｓｗｏｒｄ', 'p a s s w o r d', 'authToken', 'snmp.v3.authPass', 'presharedKey',
    'sk-proj-'+('x1-'*14), 'xoxb-1076982222-1234567890-testdata',
    'eyJhbGciOiJub25lIn0.eyJzdWIiOiIxMjM0NTYifQ.dummy',
    'client_secret_example','PKCS12','PRIVATE.KEY','ssh-ed25519 AAAA',
    '0x'+'abcdef0123456789'*2, 'auth_passphrase', 'authPriv', 'cleartext-secret',
    'SASL_PASSWORD','passcode','privateKeyData','recoveryCode','auth_key','rsa keypair',
    'accessToken','refresh_token','communityString','oauth2.clientSecret','tacacs-key',
])
def test_credential_or_key_markers_are_rejected_in_both_key_and_value(value):
    for doc in ({'name':value},{value:'hidden'}):
        with pytest.raises(Error,match='unsafe_text'):
            safe(doc)
    with pytest.raises(Error):
        operate(empty('blue'),'propose',dict(definition=dict(BASE,rules=[dict(RULE,value=value)])))
