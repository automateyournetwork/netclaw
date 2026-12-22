"""Single protected calls to the assessment window. No scheduler or external messages."""
import json
import sqlite3
import uuid

import pytest

from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import write_private
from test_named_baseline_288 import make_lab, approve


@pytest.fixture
def clocked(tmp_path,monkeypatch):
    now=[1800000000000]
    lab=make_lab(tmp_path,monkeypatch,clock=lambda:now[0])
    lab.time=now
    person=lambda name:lab.owner.session(lab.members[name]['cookie'])['principal']['subject']
    draft=lab.call('author','draft',dict(name='secure',kind='request',reference='test',text='Require SSH version 2'))
    lab.version=approve(lab,draft)['version']
    lab.call('author','activate',dict(previous=None,version=lab.version))
    lab.window=lab.folder/'blue.daily.window.json'
    lab.doc=dict(schema=1,runner=person('author'),recipients=[person('alice')],expires_ms=now[0]+900000,
                 runtime_ms=5000,max_age_ms=180000,max_rules=128,retention_ms=600000,
                 severity=['critical','high','medium'],
                 plan=dict(id='daily',tenant='blue',targets=['edge'],interval_ms=60000,
                           start_ms=now[0],rate_per_minute=1,concurrency=1,notify=['new','changed','resolved','expired']))
    write_private(lab.window,lab.doc)
    lab.ask=lambda op='assess_due',user='author',**kw:lab.call(user,op,dict(window='daily',**kw))
    lab.inbox=lambda:lab.ask('inbox','alice')
    def observed(value):
        path=lab.folder/'blue.json'
        row=json.loads(path.read_bytes())
        obs=row['evidence'][0]
        obs.update(id=uuid.uuid4().hex,observed_ms=now[0]-1)
        obs['facts']['ssh.version']=value
        write_private(path,row)
    lab.observed=observed
    return lab


def test_explicit_windows_send_only_change_metadata_to_authorized_recipient(clocked):
    lab=clocked
    assert not lab.inbox()['notifications']
    for arg in ('reviewer','alice','broad','bob'):
        with pytest.raises(ProtectedError):
            lab.ask(user=arg)
    first=lab.ask()
    assert first['coverage']['non_compliant']==1 and first['notifications']==1
    again=lab.ask()
    assert again['state']=='no_due_window' and not again.get('reports')
    inbox=lab.inbox()['notifications']
    assert [e['type'] for e in inbox]==['new']
    assert not {'observed','expected','evidence','actor','recipient'} & set(inbox[0])
    for name in ('author','reviewer','bob','broad'):
        with pytest.raises(ProtectedError):
            lab.ask('inbox',name)
    for i,value in enumerate([1,0,2,1]):
        lab.time[0]+=60000
        lab.observed(value)
        result=lab.ask()
        assert result['notifications']==(0 if i==0 else 1)
    assert [r['type'] for r in lab.inbox()['notifications']]==['new','changed','resolved','new']
    case=lab.call('author','exception',dict(resource='edge',rule='rule-1',version=lab.version,
                                          reason='replacement',expires_ms=lab.time[0]+100000))
    approve(lab,case)
    lab.time[0]+=60000
    assert lab.ask()['coverage']['approved_exception']==1
    lab.time[0]+=60000
    lab.observed(1)
    assert lab.ask()['coverage']['non_compliant']==1
    assert lab.inbox()['notifications'][-1]['type']=='expired'
    assert len(lab.call('alice','history',dict(resource='edge'))['reports'])==7
    lab.time[0]+=250000
    assert all(item['at_ms']>lab.now for item in lab.inbox()['notifications'])
    assert lab.ask()['coverage']['unknown']==1
    lab.time[0]+=300000
    with pytest.raises(ProtectedError):
        lab.inbox()


def test_plan_selection_limits_and_current_permissions(clocked):
    lab=clocked
    for change in [dict(targets=['another']),dict(evidence_profile='alt'),dict(at_ms=lab.now)]:
        with pytest.raises(ProtectedError):
            lab.ask(**change)
    for change in [dict(tenant='red'),dict(targets=['other']),dict(interval_ms=1),dict(id='wrong')]:
        write_private(lab.window,dict(lab.doc,plan=dict(lab.doc['plan'],**change)))
        with pytest.raises(ProtectedError):
            lab.ask()
    write_private(lab.window,dict(lab.doc,plan=dict(lab.doc['plan'],notify=['resolved'])))
    assert lab.ask()['notifications']==0
    other=lab.folder/'blue.next.window.json'
    write_private(other,dict(lab.doc,plan=dict(lab.doc['plan'],id='next')))
    with pytest.raises(ProtectedError):
        lab.call('author','assess_due',dict(window='next'))
    assert not lab.inbox()['notifications']
    lab.observed(2)
    lab.time[0]+=60000
    lab.ask()
    assert [n['type'] for n in lab.inbox()['notifications']]==['resolved']
    lab.replace([r for r in lab.grants if r['subject']['account'] not in lab.doc['recipients']])
    with pytest.raises(ProtectedError):
        lab.inbox()
    lab.replace(lab.grants)
    write_private(lab.window,dict(lab.doc,recipients=[str(uuid.uuid4())]))
    with pytest.raises(ProtectedError):
        lab.inbox()


def test_changed_window_is_fenced_and_cannot_publish(clocked,monkeypatch):
    lab=clocked
    lab.ask('inbox','alice')
    from _netclaw_baselines import workspace
    original=workspace.assess_group
    def change(*args,**kwargs):
        out=original(*args,**kwargs)
        write_private(lab.window,dict(lab.doc,max_rules=1))
        return out
    monkeypatch.setattr(workspace,'assess_group',change)
    with pytest.raises(ProtectedError):
        lab.ask()
    write_private(lab.window,lab.doc)
    assert lab.ask()['state']=='no_due_window' and not lab.inbox()['notifications']
    assert not lab.call('alice','history',dict(resource='edge'))['reports']
    with sqlite3.connect(lab.folder/'window-journal.db') as db:
        assert db.execute('SELECT state FROM baseline_runs').fetchall()==[('unknown',)]


def test_window_journal_and_scope_are_private_even_before_first_assessment(clocked):
    lab=clocked
    original=lab.window.read_bytes()
    lab.window.chmod(0o644)
    with pytest.raises(ProtectedError):
        lab.ask()
    lab.window.chmod(0o600)
    write_private(lab.window,dict(lab.doc,severity=['critical']))
    journal=lab.folder/'window-journal.db'
    journal.symlink_to(lab.window)
    with pytest.raises(ProtectedError):
        lab.ask()
    journal.unlink()
    assert lab.ask()['notifications']==0 and not lab.inbox()['notifications']
    assert not journal.stat().st_mode & 0o077
    assert lab.window.read_bytes()!=original
